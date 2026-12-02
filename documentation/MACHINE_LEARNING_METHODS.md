# SKYQUAKE X — Machine Learning Methods

> Transparent baseline machine-learning methods for multimodal event classification.

## 1. Overview

The ML framework provides transparent baseline classifiers for multimodal event classification.

### Key Principles
- Event-level train/test separation (no data leakage).
- Fixed seeds for reproducibility.
- No deep learning (insufficient data, transparent methods preferred).
- All metrics reported on synthetic benchmark data only.

## 2. Models Implemented

| Model | Type | Description |
| logistic_regression | Linear | Scaled logistic regression |
| random_forest | Ensemble | Random Forest with max_depth=6 |
| gradient_boosting | Ensemble | Histogram gradient boosting |
| majority_baseline | Baseline | Majority-class classifier |

## 3. Feature Engineering

Features are extracted per event from observed modalities:

| Modality | Features |
| seismic | seismic_frequency, seismic_snr, seismic_quality, seismic_crest |
| infrasound | infrasound_frequency, infrasound_snr, infrasound_quality, infrasound_crest |
| optical | optical_snr, optical_duration, optical_quality, optical_peakiness |

Binary indicators for missing modalities are also included.

## 4. Benchmark Dataset

### Generation
- 
_events synthetic events (default 240).
- Class labels: Atmospheric Disturbance, Earthquake-like, Meteor Airburst-like, Other.
- Modalities generated with class-dependent availability probabilities.
- Missing modality rate and label noise are configurable.

### Split Policy
- Event-level split: each event appears in only one split.
- No time windows from the same event cross train/test.
- Fixed random seed for reproducibility.

## 5. Evaluation Metrics

- Precision, Recall, F1 Score (macro and weighted)
- Specificity
- False Positive Rate
- Confusion Matrix
- Brier Score (multiclass)
- Expected Calibration Error (ECE)
- Detection latency (not meaningful for feature-based benchmark)
- Robustness analysis
- Data quality metrics

## 6. Calibrated vs. Uncalibrated Metrics

- Uncalibrated: raw classifier outputs.
- Calibrated: temperature-scaled outputs with ECE, Brier score, confidence-accuracy gap.

## 7. Feature Importance and Explainability

- Permutation importance on the trained model.
- Local occlusion analysis for individual event explanations.
- Feature importance reported with uncertainty.

## 8. Leakage Audit

- Every benchmark run includes a leakage audit.
- Checks: no same-event windows in train/test, no duplicate event IDs across splits.

## 9. Drift Detection

- Compare benchmark populations (different seeds, missing modality rates, label noise rates).
- Monitor model drift using z-scores on macro-F1 and ECE.

## 10. Scientific Limitations

- All metrics measured on synthetic data; must not be cited as real-world accuracy.
- Class distributions are illustrative, not calibrated to operational sensors.
- Metrics validate code paths and experimental design, not SKYQUAKE's real-world skill.
- Probability calibration is on synthetic data; not operational probabilities.
