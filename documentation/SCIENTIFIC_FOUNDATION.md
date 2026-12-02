# SKYQUAKE X — Scientific Foundation

> The scientific mission, principles, and methods underlying the SKYQUAKE X platform.

## 1. Core Concept

SKYQUAKE X is an integrated scientific monitoring and research platform that combines multiple observation modalities to investigate physical events including meteor airbursts, earthquakes, atmospheric disturbances, infrasound-generating events, and other unusual geophysical signals.

## 2. Observation Modalities

| Modality | Signals | Scientific Value | Limitations |
| Infrasound | Pressure <20Hz | Long-range, shock waves | Non-unique source, environmental noise | 
| Seismic | Ground motion | Direct mechanical coupling | Not every airburst is seismic |
| Optical | Imaging, photometry | Direct detection | Daylight/cloud constraints |
| Satellite | Imagery, GLM | Geostationary coverage | Metadata only |
| Environmental | Wind, temp, pressure | Propagation path | Background noise source |
| Experimental | Magnetic, GNSS | Complementary physics | Not direct meteor proof |

### Key Principle

> Infrasound is not unique to meteors. Storms, volcanoes, explosions, and rockets also generate infrasound.
> Seismicity of airbursts is not guaranteed.
> Multimodal association requires temporal alignment and physical consistency checks.

## 3. Scientific Pipeline

Sensor Stations -> Data Acquisition -> Raw Data Storage -> Data Validation -> Signal Preprocessing -> Signal Analysis -> Feature Extraction -> Event Detection -> Temporal Alignment -> Propagation Analysis -> Sensor Fusion -> Event Classification -> Uncertainty Estimation -> Evidence Graph -> Scientific Review -> Final Event Report.

Every stage has real backend functionality. The frontend visualizes actual outputs from these stages.

## 4. Transparency and Reproducibility

- Every classification includes supporting/opposing evidence, uncertainty, and assumptions.
- All synthetic scenarios use fixed seeds, config hashes, and deterministic pipelines.
- Machine learning uses event-level train/test separation.
- Contradictory evidence is explicitly reported, not suppressed.
- The system is allowed to say the evidence is insufficient.

## 5. Physical Models (Simplified)

| Model | Key Assumptions |
| Meteor Entry | Isothermal atmosphere, constant drag/ablation coefficients, illustrative efficiencies |
| Earthquake | Homogeneous elastic half-space, Gaussian pulse, no 3D structure |
| Infrasound | Approximate celerity, simplified absorption, approximate timing |

## 6. External Data Sources (Documented) |

| Source | URL |
| NASA CNEOS Fireball | https://ssd-api.jpl.nasa.gov/fireball.api |
| USGS FDSN Event | https://earthquake.usgs.gov/fdsnws/event/1/query |
| EarthScope FDSN | https://service.earthscope.org/fdsnws/ |
| NOAA NWS | https://api.weather.gov |
| Zenodo 15868512 | https://doi.org/10.5281/zenodo.15868512 |

## 7. Distinction: Established vs. Experimental |

| Category | Examples |
| Established science | Infrasound physics, seismic theory, atmospheric science |
| Simplified simulation | Meteor entry model, infrasound propagation approximation |
| Experimental hypothesis | Multimodal association, fusion improvement |
| ML predictions | Classifier labels on synthetic data |
| Real observations | Curated Zenodo event |
| Synthetic observations | Lab-generated waveforms |

## 8. Do Not Claim |

- SKYQUAKE is not an operational early-warning service.
- SKYQUAKE is not a replacement for NASA, USGS, or CTBTO.
- SKYQUAKE does not detect every meteor airburst.
- SKYQUAKE does not use frequency alone for classification.
- SKYQUAKE does not treat magnetic anomalies as direct meteor evidence.
