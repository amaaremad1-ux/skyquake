# SKYQUAKE X — Signal Processing Methods

> Documentation for all signal-processing algorithms in the SKYQUAKE scientific engine.

## 1. Overview

The signal-processing engine provides validated single-channel signal-processing primitives.

### Conventions
- Samples are float64 arrays in the sensor's physical unit (Pa for pressure, m/s or m/s^2 for ground motion).
- Time is measured in seconds from the first sample.
- Frequencies are in hertz.
- PSD values use unit^2/Hz; amplitude spectra use unit.
- The original input array is never modified.

## 2. Preprocessing

| Function | Description | Input | Output | Units |
| detrend_signal | Remove linear/polynomial trend | samples, mode | detrended array | same as input |
| demean_signal | Remove mean | samples | zero-mean array | same as input |
| gap_fill | Linearly interpolate missing | samples | filled array + gap report | same as input |
| butter_filter | Zero-phase Butterworth filter | samples, fs, kind, cutoff, order | filtered array | same as input |
| resample_signal | Resample to new rate | samples, fs_old, fs_new | resampled array | same as input |

## 3. Spectral Analysis

| Function | Description | Input | Output | Units |
| fft_spectrum | Compute amplitude spectrum | samples, fs | frequencies, amplitude | Hz, input unit |
| psd_welch | Compute Welch PSD | samples, fs | frequencies, psd | Hz, unit^2/Hz |
| spectrogram | Compute STFT | samples, fs, nperseg | time, freqs, magnitude | s, Hz, magnitude |
| cwt_ricker | Continuous wavelet transform | samples, fs | time, freqs, power | s, Hz, normalized |

## 4. Feature Extraction

| Function | Description | Output |
| feature_vector | Extract 12 key features | list of 12 feature values |
| compute_detection_score | Baseline detection score | float in [0,1] |
| extract_features | Convenience wrapper | features dict |

## 5. Time-Domain Features

- RMS: sqrt(mean(samples^2))
- Signal Envelope: Hilbert transform magnitude
- Peak Detection: Find local maxima
- Dominant Frequency: Frequency of maximum spectral component
- Spectral Centroid: Weighted mean frequency
- Spectral Bandwidth: Spread around centroid
- Spectral Flatness: Geometric mean / arithmetic mean
- Spectral Entropy: Entropy of normalized PSD

## 6. Signal-to-Noise Ratio

SNR = P_signal / P_noise, where noise = median of spectrum above high cutoff.
Returned in dB: 10 * log10(SNR).

## 7. Crest Factor

Crest factor = max(abs(samples)) / RMS

## 8. Statistical Moments

- Kurtosis: 4th standardized moment (peakedness)
- Skewness: 3rd standardized moment (asymmetry)

## 9. Quality Score

Heuristic combination of:
- Low gap fraction
- Low outlier fraction
- Minimum signal variance
- Detrended signal variance (unexplained variance)

Range: 0-100.

## 10. Key Algorithms

### 10.1 Band-Pass Filtering
- Zero-phase Butterworth (filtfilt) SOS implementation.
- Order configurable (default 4).
- Nyquist validated (cutoffs must be < fs/2).

### 10.2 PSD Estimation
- Welch's method with median averaging.
- Window: Hann.
- Output: power spectral density in unit^2/Hz.

### 10.3 Spectrogram
- Short-time Fourier transform with Hann window.
- Output: (time, freqs, magnitude_db).

### 10.4 Ricker Wavelet Transform
- Continuous wavelet transform with Ricker (Mexican hat) wavelet.
- Output: power in normalized units.
- Note: Not calibrated physical amplitudes.

### 10.5 Cross-Correlation
- Computes normalized cross-correlation between two equal-rate signals.
- Caveat: Correlation peak is not proof of shared source.

## 11. Validation

### 11.1 Numerical Methods
- All functions use SciPy/NumPy implementations.
- Tests verify correctness against known reference signals (impulse, pure tone, transient, DC offset).

### 11.2 Unit Verification
- PSD units: unit^2/Hz
- Amplitude units: unit
- Frequency units: Hz
- Time units: seconds

### 11.3 Assumptions
- Uniform sampling required (after gap interpolation).
- Zero-phase filtering is non-causal and must NOT be used for real-time onset timing.
- SNR is relative to the selected analysis band, not an absolute standard.

## 12. Processing History

Every processing operation is recorded in the database (processing_records) with:
- observation_id
- operation name
- parameters
- result_summary
- config_hash (deterministic)
- status (completed, failed, skipped)
