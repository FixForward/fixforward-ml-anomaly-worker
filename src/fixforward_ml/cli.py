import argparse
import json
from pathlib import Path

import pandas as pd

from .detector import AnomalyDetector
from .schemas import AnomalyRecord


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FixForward anomaly detection on a CSV file")
    parser.add_argument("csv", help="CSV containing record_id, entity_type and feature columns")
    parser.add_argument("--contamination", type=float, default=0.08)
    args = parser.parse_args()
    frame = pd.read_csv(Path(args.csv))
    records = [AnomalyRecord(**row) for row in frame.to_dict(orient="records")]
    results = AnomalyDetector().detect(records, args.contamination)
    print(json.dumps([r.model_dump(mode="json") for r in results], indent=2))


if __name__ == "__main__":
    main()
