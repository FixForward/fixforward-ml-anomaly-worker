import argparse
import json
from pathlib import Path

import pandas as pd

from .detector import AnomalyDetector, evaluate_predictions
from .schemas import AnomalyRecord


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FixForward anomaly detection on a CSV file")
    parser.add_argument("csv", help="CSV with record_id, entity_type and feature columns")
    parser.add_argument("--contamination", type=float, default=0.08)
    parser.add_argument("--label-column", default="is_anomaly",
                        help="Optional ground-truth column (1=anomaly, 0=normal) for evaluation")
    args = parser.parse_args()
    frame = pd.read_csv(Path(args.csv))
    labels = None
    if args.label_column in frame.columns:
        labels = frame.pop(args.label_column).astype(int).tolist()
    records = [AnomalyRecord(**row) for row in frame.to_dict(orient="records")]
    results = AnomalyDetector().detect(records, args.contamination)
    output = {"results": [result.model_dump(mode="json") for result in results]}
    if labels is not None:
        predictions = [int(result.is_anomaly) for result in results]
        output["evaluation"] = evaluate_predictions(labels, predictions)
        output["evaluation"]["labelled_records"] = len(labels)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
