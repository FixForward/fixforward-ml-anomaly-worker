# FixForward ML Anomaly Worker — Model Card

## Purpose

Detect unusual patterns in repair-job and operational records to help authorised staff prioritise investigation. The output is a triage signal only. It is not a fraud determination, misconduct finding, quality verdict, or basis for automatic adverse action.

## Model

The current prototype combines:
1. Robust univariate deviation checks using the median and median absolute deviation, with an interquartile-range fallback for sparse/discrete fields.
2. Scikit-learn Isolation Forest (150 estimators, deterministic random seed 42) for unusual multivariate combinations.

A record is flagged when a robust feature deviation crosses the configured threshold or the Isolation Forest score is in the extreme tail. The numeric anomaly score is a within-batch relative score, not a calibrated probability.

## Features

- `repair_cost`: non-negative repair cost in the source system's currency units.
- `job_duration_hours`: non-negative repair duration in hours.
- `repeated_repairs_30d`: repeat repair count over 30 days.
- `daily_job_count`: operational daily job volume.

Missing values are imputed with the submitted cohort median; an entirely missing feature is filled with zero. Inputs with no feature values are rejected. Detection batches must contain one entity type. Production callers should further segment cohorts by comparable product/service category, region, currency and time window where those fields are available.

## Evaluation

The repository includes a small synthetic labelled fixture. Its test is a regression check for implementation behavior, not a claim of production accuracy. The CLI reports precision, recall and F1 when an `is_anomaly` label column is supplied.

Before operational use, evaluate against a representative, independently labelled historical dataset, review false positives and false negatives with domain experts, and choose thresholds based on the investigation capacity and impact of missed cases.

## Limitations and risks

- Unsupervised detection quality depends on cohort quality and feature distributions.
- Batch-relative scores change when the batch composition changes.
- Currency, region, provider mix, seasonality and product/service type can create confounding effects if not segmented.
- Missing-value imputation can hide data-quality problems; monitor missingness upstream.
- The model is not calibrated, causal, or designed to infer intent.
- Synthetic test data is not representative of real customers or providers.
- The service must not make automated decisions affecting access, pricing, eligibility, payment, or provider/customer standing.

## Human review and monitoring

Review every flagged record in its operational context. Record investigation outcomes so a properly governed labelled evaluation set can be built. Monitor input drift, missingness, flag rates, false-positive rates and subgroup disparities before any threshold change.

## Version

Prototype model version: `0.1.0`.
