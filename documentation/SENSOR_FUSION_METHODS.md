# SKYQUAKE X — Sensor Fusion Methods

> Transparent multimodal evidence aggregation for event classification.

## 1. Overview

The fusion engine (scientific_engine/fusion.py) is intentionally explainable:
- Combines modality-level features with explicit rules.
- Reports contradictions explicitly.
- Does not use ground-truth labels.
- Does not treat correlation as causation.

## 2. Labels

CORE_LABELS = ['Meteor Airburst-like', 'Earthquake-like', 'Atmospheric Disturbance', 'Other', 'Unknown']
REVIEW_LABELS = {'Inconclusive', 'Needs Human Review'}

## 3. Modality Weights

MODE_WEIGHT = {
    'infrasound': 1.0,
    'seismic': 1.0,
    'optical': 1.15,
    'satellite': 0.8,
    'environmental': 0.25,
    'magnetic': 0.2,
    'gnss': 0.35,
    'radar': 0.65
}

## 4. Fusion Algorithm

### 4.1 Modality Summarization
For each modality present in the event:
- Count observations
- Median SNR, max SNR
- Median quality score
- Median dominant frequency
- Transient fraction
- Synthetic flag

### 4.2 Evidence for Each Modality
- infrasound: support if 0.05-8 Hz dominant, low SNR penalty
- seismic: support if 0.1-30 Hz dominant, low quality penalty
- optical: support if peakiness high, quality penalty
- magnetic: note as weak evidence (NOT direct meteor proof)

### 4.3 Classification
- Compute hypothesis scores for each label.
- Apply softmax normalization.
- Compute uncertainty from entropy.
- Compute evidence completeness from number and quality of observations.

### 4.4 Review Policy
- No observations -> Inconclusive
- One core modality only -> Needs Human Review
- Two or more high-severity conflicts -> Needs Human Review
- Entropy/completeness above threshold -> Needs Human Review

## 5. Ablation Study

For all modality subsets:
- seismic_only
- infrasound_only
- optical_only
- seismic_infrasound
- optical_infrasound
- seismic_optical
- multimodal

Measures the incremental contribution of each modality.

## 6. Counterfactual Analysis

Recalculate fusion under perturbations:
- Remove modalities
- Remove unavailable stations
- Apply clock offset
- Increase noise (reduces SNR)

Note: Decision-level counterfactual only. Does not re-propagate raw waveforms.

## 7. Uncertainty Estimation

Uncertainty = entropy of hypothesis probabilities (normalized).
- High entropy -> high uncertainty -> Needs Human Review.

## 8. Explainability

Every classification output includes:
- Label
- Confidence
- Uncertainty
- Evidence completeness
- Supporting evidence
- Contradicting evidence
- Review reasons (if any)
- Assumptions and limitations

## 9. Scientific Limitations

- Not a calibrated posterior.
- Not a validated operational classifier.
- Not trained on real curated events.
- Ablation is a decision-level sensitivity analysis.
