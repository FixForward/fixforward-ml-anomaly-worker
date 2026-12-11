import sqlite3
from pathlib import Path
from threading import Lock

from .schemas import AnomalyResult


class ResultStore:
    """Small SQLite persistence adapter for the standalone worker prototype."""
    def __init__(self, database_path: str = "data/anomalies.db"):
        self.database_path = database_path
        self._lock = Lock()
        if database_path != ":memory:":
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            if database_path != ":memory:":
                connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA busy_timeout=10000")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS anomaly_results (
                    anomaly_id TEXT PRIMARY KEY,
                    record_id TEXT NOT NULL,
                    is_anomaly INTEGER NOT NULL,
                    occurred_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_anomaly_results_time ON anomaly_results(occurred_at)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_anomaly_results_flag_time ON anomaly_results(is_anomaly, occurred_at)")

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def save_many(self, results: list[AnomalyResult]) -> None:
        if not results:
            return
        with self._lock, self._connect() as connection:
            connection.executemany(
                "INSERT OR REPLACE INTO anomaly_results VALUES (?, ?, ?, ?, ?)",
                [(r.anomaly_id, r.record_id, int(r.is_anomaly), r.occurred_at.isoformat(), r.model_dump_json()) for r in results],
            )

    def get(self, anomaly_id: str) -> AnomalyResult | None:
        with self._connect() as connection:
            row = connection.execute("SELECT payload FROM anomaly_results WHERE anomaly_id=?", (anomaly_id,)).fetchone()
        return AnomalyResult.model_validate_json(row[0]) if row else None

    def list_recent(self, limit: int = 100, anomalies_only: bool = False) -> list[AnomalyResult]:
        query = "SELECT payload FROM anomaly_results"
        if anomalies_only:
            query += " WHERE is_anomaly=1"
        query += " ORDER BY occurred_at DESC LIMIT ?"
        with self._connect() as connection:
            rows = connection.execute(query, (limit,)).fetchall()
        return [AnomalyResult.model_validate_json(row[0]) for row in rows]
