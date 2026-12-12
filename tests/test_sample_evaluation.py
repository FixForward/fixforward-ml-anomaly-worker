from pathlib import Path

import pandas as pd

from fixforward_ml.detector import AnomalyDetector, evaluate_predictions
from fixforward_ml.schemas import AnomalyRecord


def test_synthetic_labelled_dataset_evaluation():
    dataset = pd.read_csv(Path(__file__).parents[1] / "data" / "sample_repair_operations.csv")
    labels = dataset.pop("is_anomaly").astype(int).tolist()
    records = [AnomalyRecord(**row) for row in dataset.to_dict(orient="records")]
    results = AnomalyDetector().detect(records, contamination=0.08)
    predictions = [int(result.is_anomaly) for result in results]
    metrics = evaluate_predictions(labels, predictions)
    # This synthetic fixture is deliberately separable and serves as a regression test,
    # not as a claim about real-world model performance.
    assert metrics["precision"] >= 0.95
    assert metrics["recall"] >= 0.95
    assert metrics["f1"] >= 0.95
