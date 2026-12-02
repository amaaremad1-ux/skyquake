# SKYQUAKE X — Scientific Limitations

> Clear statement of what SKYQUAKE does and does not claim.

## 1. Core Scientific Limitations

### 1.1. Detection Limitations
- **Not every meteor airburst produces detectable seismic signals.** Seismic detection depends on source strength, station geometry, and propagation conditions.
- **Infrasound is not unique to meteors.** Storms, volcanoes, explosions, rockets, and industrial sources all generate infrasound.
- **Optical observations have limitations.** Daylight, cloud cover, and range constraints limit detection.

### 1.2. Fusion Limitations
- **Correlation is not causation.** Multistatic and cross-correlation analyses may find associations that are not shared-source.
- **Multimodal fusion is rule-based**, not a validated production classifier. It is a decision-support tool, not an oracle.
- **Magnetic anomalies are NOT direct proof of meteor origin.** They may be caused by many other sources.

### 1.3. Physical Model Limitations
- **Meteor entry model** is a simplified single-body reduced-order model. No fragmentation, no exact shock overpressure, no meteorite fall location.
- **Infrasound propagation model** is approximate. No atmospheric ducting, shadow zones, or terrain resolution.
- **Earthquake source model** is a homogeneous half-space approximation. No 3D Earth structure, no finite-fault rupture, no site effects.

### 1.4. Inference Limitations
- **Frequencies alone are insufficient for classification.** Classification requires multimodal evidence.
- **Timing uncertainty is always present.** The system does not assume perfect sensor synchronization.
- **The system may conclude the evidence is insufficient.** It is allowed to be uncertain.

## 2. What SKYQUAKE Does NOT Claim

- SKYQUAKE is NOT an operational early-warning service.
- SKYQUAKE is NOT a replacement for NASA, USGS, or CTBTO.
- SKYQUAKE does NOT claim superior performance to established systems without comparative evidence.
- SKYQUAKE does NOT use frequency alone for classification.
- SKYQUAKE does NOT treat magnetic anomalies as direct meteor evidence.
- SKYQUAKE does NOT fabricate synthetic data as real observations.
- SKYQUAKE does NOT hide failed tests or present untested features as complete.

## 3. What SKYQUAKE IS

- A research platform for multimodal geophysical event analysis.
- A transparent system for hypothesis testing and uncertainty quantification.
- A tool for understanding sensor coverage and scientific exploration.
- A platform for reproducible scientific workflows.

## 4. Validation Standards

| Claim Type | Standard |
| Established science | Must cite peer-reviewed sources |
| Simplified simulation | Must state assumptions and model version |
| Experimental hypothesis | Must present as hypothesis, not fact |
| ML predictions | Must report on synthetic benchmark data only |
| Real observations | Must preserve provenance, never fabricate |
| Synthetic observations | Must be labeled SYNTHETIC |

## 5. Scientific Status of Models

| Model Category | Status |
| Meteor entry (reduced-order) | Experimental/illustrative |
| Earthquake source (simplified) | Experimental/illustrative |
| Infrasound propagation (approximate) | Experimental/illustrative |
| Sensor fusion (rule-based) | Experimental/illustrative |
| ML classifier (benchmark-trained) | Experimental/illustrative |
| All systems compared to | Established, published research |

All SKYQUAKE models are labeled as experimental, illustrative, or baseline — none are presented as production or validated.
