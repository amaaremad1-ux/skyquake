"""Validated single-channel signal-processing primitives.

Conventions
-----------
* Samples are represented as float64 arrays in the sensor's physical unit
  (Pa for pressure, m/s or m/s^2 for ground motion depending on the channel).
* Time is measured in seconds from the first sample.
* Frequencies are in hertz.
* PSD values use ``unit^2 / Hz``; amplitude spectra use ``unit``.
* Spectral density conversion assumes a uniformly sampled, gap-filled series.
* The original input array is never modified.

These functions are numerical tools, not a source of event labels. Detections
must be confirmed by the wider multimodal workflow.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import ndimage, signal, stats


def _finite_1d(samples: list[float] | np.ndarray, fs: float) -> np.ndarray:
    arr = np.asarray(samples, dtype=np.float64).ravel()
    if arr.size < 32:
        raise ValueError("At least 32 samples are required")
    if not math.isfinite(fs) or fs <= 0:
        raise ValueError("Sampling rate must be a positive finite number")
    if np.all(~np.isfinite(arr)):
        raise ValueError("Signal contains no finite samples")
    return arr


def gap_fill(samples: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    """Linearly interpolate non-finite samples without modifying the original."""
    arr = np.asarray(samples, dtype=np.float64).copy()
    mask = ~np.isfinite(arr)
    missing = int(mask.sum())
    if missing == arr.size:
        raise ValueError("Signal contains no finite samples")
    if missing:
        idx = np.arange(arr.size)
        arr[mask] = np.interp(idx[mask], idx[~mask], arr[~mask])
    gap_runs: list[dict[str, int]] = []
    if missing:
        starts = np.where(mask & ~np.r_[False, mask[:-1]])[0]
        ends = np.where(mask & ~np.r_[mask[1:], False])[0]
        gap_runs = [{"start": int(a), "end": int(b)} for a, b in zip(starts, ends)]
    return arr, {
        "missing_samples": missing,
        "missing_pct": round(100.0 * missing / arr.size, 4),
        "gap_runs": gap_runs[:50],
    }


def detrend_signal(samples: np.ndarray, mode: str = "linear") -> np.ndarray:
    if mode == "none":
        return samples.copy()
    return signal.detrend(samples, type=mode, overwrite_data=False)


def demean_signal(samples: np.ndarray) -> np.ndarray:
    return samples - float(np.nanmean(samples))


def butter_filter(
    samples: np.ndarray,
    fs: float,
    kind: str = "bandpass",
    low_hz: float | None = None,
    high_hz: float | None = None,
    order: int = 4,
) -> np.ndarray:
    """Zero-phase Butterworth filtering (filtfilt) with Nyquist validation."""
    nyquist = fs / 2.0
    if kind in {"lowpass", "bandpass"} and high_hz is not None and high_hz >= nyquist:
        raise ValueError(f"High cutoff {high_hz} Hz must be below Nyquist {nyquist} Hz")
    if kind in {"highpass", "bandpass"} and low_hz is not None and low_hz <= 0:
        raise ValueError("Low cutoff must be positive")
    if kind == "bandpass":
        if low_hz is None or high_hz is None or low_hz >= high_hz:
            raise ValueError("Band-pass requires 0 < low_hz < high_hz")
        sos = signal.butter(order, [low_hz, high_hz], btype="bandpass", fs=fs, output="sos")
    elif kind == "highpass":
        if low_hz is None:
            raise ValueError("High-pass requires low_hz")
        sos = signal.butter(order, low_hz, btype="highpass", fs=fs, output="sos")
    elif kind == "lowpass":
        if high_hz is None:
            raise ValueError("Low-pass requires high_hz")
        sos = signal.butter(order, high_hz, btype="lowpass", fs=fs, output="sos")
    else:
        raise ValueError(f"Unsupported filter kind: {kind}")
    padlen = min(3 * (2 * order + 1), max(0, samples.size - 1))
    return signal.sosfiltfilt(sos, samples, padlen=padlen)


def notch_filter(samples: np.ndarray, fs: float, frequency_hz: float, quality: float = 30.0) -> np.ndarray:
    if frequency_hz <= 0 or frequency_hz >= fs / 2:
        raise ValueError("Notch frequency must lie between 0 and Nyquist")
    b, a = signal.iirnotch(frequency_hz, quality, fs=fs)
    return signal.filtfilt(b, a, samples)


def amplitude_fft(samples: np.ndarray, fs: float) -> dict[str, Any]:
    n = samples.size
    window = signal.windows.hann(n, sym=False)
    scale = 2.0 / max(np.sum(window), 1e-12)
    fft = np.fft.rfft(samples * window)
    freq = np.fft.rfftfreq(n, d=1.0 / fs)
    amplitude = np.abs(fft) * scale
    return {"frequencies_hz": freq, "amplitude": amplitude, "resolution_hz": fs / n}


def psd_welch(samples: np.ndarray, fs: float, nperseg: int = 512, window: str = "hann") -> dict[str, Any]:
    nperseg = int(min(max(64, nperseg), samples.size))
    freq, psd = signal.welch(samples, fs=fs, window=window, nperseg=nperseg, noverlap=nperseg // 2, detrend="constant")
    psd = np.maximum(psd, np.finfo(float).tiny)
    return {"frequencies_hz": freq, "psd": psd, "units": "unit^2/Hz"}


def stft_spectrogram(
    samples: np.ndarray, fs: float, nperseg: int = 256, overlap: float = 0.75, window: str = "hann"
) -> dict[str, Any]:
    nperseg = int(min(max(32, nperseg), samples.size))
    noverlap = int(min(nperseg - 1, nperseg * overlap))
    freq, time_s, z = signal.stft(
        samples, fs=fs, window=window, nperseg=nperseg, noverlap=noverlap, detrend="constant",
        boundary=None, padded=False,
    )
    magnitude = 20.0 * np.log10(np.maximum(np.abs(z), 1e-12))
    return {
        "frequencies_hz": freq,
        "time_s": time_s,
        "magnitude_db": magnitude,
        "units": "dB relative to 1 sensor unit",
        "nperseg": nperseg,
    }


def cwt_ricker(samples: np.ndarray, fs: float, min_hz: float = 0.2, max_hz: float = 10.0, n_freq: int = 36) -> dict[str, Any]:
    """Continuous wavelet transform using an analytic Ricker (Mexican-hat) wavelet.

    Frequencies are approximate peak-response centre frequencies. Magnitudes are
    normalized, not calibrated physical amplitudes.
    """
    if min_hz <= 0 or max_hz <= min_hz or max_hz >= fs / 2:
        raise ValueError("Wavelet frequencies must satisfy 0 < min < max < Nyquist")
    min_hz = max(min_hz, fs / max(samples.size, 1) * 1.5)
    freqs = np.geomspace(min_hz, min(max_hz, fs * 0.45), int(n_freq))
    t = np.arange(-1.0, 1.001, 1.0 / fs)
    scalogram = np.empty((freqs.size, samples.size), dtype=np.float64)
    sigma = 6.0
    for i, f in enumerate(freqs):
        width = max(2, int(fs / f * 0.8))
        tt = np.arange(-width, width + 1) / fs
        wavelet = (1 - (sigma * 2 * math.pi * f * tt) ** 2) * np.exp(
            -0.5 * (sigma * 2 * math.pi * f * tt) ** 2
        )
        # Normalize each wavelet so visual amplitude is comparable across scales.
        wavelet /= np.sqrt(np.sum(wavelet**2)) or 1.0
        scalogram[i] = np.convolve(samples, wavelet, mode="same")
    return {"frequencies_hz": freqs, "time_s": np.arange(samples.size) / fs, "power": np.abs(scalogram) ** 2}


def envelope(samples: np.ndarray) -> np.ndarray:
    return np.abs(signal.hilbert(samples))


def rms(samples: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(samples))))


def peak_stats(samples: np.ndarray, fs: float, prominence_fraction: float = 0.15) -> dict[str, Any]:
    env = envelope(samples)
    height = float(np.percentile(env, 90) * prominence_fraction)
    peaks, props = signal.find_peaks(env, height=height, distance=max(1, int(fs * 0.04)))
    if peaks.size:
        strongest = peaks[int(np.argmax(env[peaks]))]
        onset = max(0, strongest - int(fs * 0.1))
        peak_value = float(np.max(env[peaks]))
    else:
        strongest, onset, peak_value = None, None, 0.0
    return {
        "peak_count": int(peaks.size),
        "strongest_peak_sample": int(strongest) if strongest is not None else None,
        "strongest_peak_time_s": float(strongest / fs) if strongest is not None else None,
        "onset_estimate_s": float(onset / fs) if onset is not None else None,
        "peak_envelope": peak_value,
        "peak_times_s": [round(float(p / fs), 4) for p in peaks[:30]],
    }


def spectral_features(freq: np.ndarray, power: np.ndarray) -> dict[str, float]:
    total = float(np.sum(power))
    if total <= 0 or freq.size == 0:
        return {
            "dominant_frequency_hz": 0.0,
            "spectral_centroid_hz": 0.0,
            "spectral_bandwidth_hz": 0.0,
            "spectral_rolloff_hz": 0.0,
            "spectral_flatness": 0.0,
            "spectral_entropy": 0.0,
        }
    norm = power / total
    centroid = float(np.sum(freq * norm))
    bandwidth = float(np.sqrt(np.sum(((freq - centroid) ** 2) * norm)))
    cumulative = np.cumsum(norm)
    rolloff = float(freq[min(freq.size - 1, int(np.searchsorted(cumulative, 0.95)))])
    flatness = float(stats.gmean(np.maximum(power, 1e-300)) / np.mean(power))
    entropy = float(-np.sum(norm * np.log(np.maximum(norm, 1e-300))) / np.log(max(norm.size, 2)))
    return {
        "dominant_frequency_hz": float(freq[int(np.argmax(power))]),
        "spectral_centroid_hz": centroid,
        "spectral_bandwidth_hz": bandwidth,
        "spectral_rolloff_hz": rolloff,
        "spectral_flatness": flatness,
        "spectral_entropy": entropy,
    }


def signal_to_noise(samples: np.ndarray, fs: float, low_hz: float, high_hz: float) -> dict[str, Any]:
    nperseg = min(512, samples.size)
    freq, psd = signal.welch(samples, fs=fs, nperseg=nperseg, detrend="constant")
    in_band = (freq >= low_hz) & (freq <= high_hz)
    noise_band = (freq > high_hz) & (freq <= fs / 2)
    if not np.any(noise_band):
        # Use lower decile of the spectrum as a conservative noise floor estimate.
        noise = max(float(np.percentile(psd, 15)), np.finfo(float).tiny)
    else:
        noise = max(float(np.median(psd[noise_band])), np.finfo(float).tiny)
    signal_power = float(np.mean(psd[in_band])) if np.any(in_band) else 0.0
    snr = 10.0 * math.log10(max(signal_power, np.finfo(float).tiny) / noise)
    return {"snr_db": float(snr), "signal_power": signal_power, "noise_floor": noise}


def quality_metrics(samples: np.ndarray, fs: float, unit: str = "unit") -> dict[str, Any]:
    raw = np.asarray(samples, dtype=np.float64)
    finite = raw[np.isfinite(raw)]
    if finite.size == 0:
        raise ValueError("No finite samples")
    if finite.size < raw.size:
        filled, gap_info = gap_fill(raw)
    else:
        filled, gap_info = raw.copy(), {"missing_samples": 0, "missing_pct": 0.0, "gap_runs": []}
    median = float(np.median(filled))
    mad = float(np.median(np.abs(filled - median))) or np.finfo(float).tiny
    robust_z = np.abs(filled - median) / (1.4826 * mad)
    outlier_pct = float(100.0 * np.mean(robust_z > 8.0))
    span = float(np.ptp(filled))
    saturated = 0
    if span > 0:
        at_high = np.isclose(filled, np.max(filled), rtol=1e-9, atol=span * 1e-7)
        at_low = np.isclose(filled, np.min(filled), rtol=1e-9, atol=span * 1e-7)
        # Multiple consecutive extremes at both rails suggest clipping.
        high_runs = np.sum(at_high & np.roll(at_high, 1))
        low_runs = np.sum(at_low & np.roll(at_low, 1))
        saturated = int(high_runs + low_runs)
    saturation_pct = 100.0 * saturated / filled.size
    missing_pct = float(gap_info["missing_pct"])
    score = 100.0
    score -= min(45.0, missing_pct * 1.8)
    score -= min(25.0, saturation_pct * 1.2)
    score -= min(15.0, outlier_pct * 0.8)
    if span == 0:
        score = min(score, 5.0)
    return {
        "quality_score": round(max(0.0, min(100.0, score)), 2),
        "missing_pct": round(missing_pct, 4),
        "missing_samples": gap_info["missing_samples"],
        "gap_runs": gap_info["gap_runs"],
        "outlier_pct": round(outlier_pct, 4),
        "saturation_pct": round(saturation_pct, 4),
        "is_flatline": bool(span == 0),
        "unit": unit,
    }


def cross_correlation(
    a: list[float] | np.ndarray,
    b: list[float] | np.ndarray,
    fs: float,
    max_lag_s: float = 10.0,
    normalize: bool = True,
) -> dict[str, Any]:
    x = np.asarray(a, dtype=np.float64)
    y = np.asarray(b, dtype=np.float64)
    n = min(x.size, y.size)
    if n < 32:
        raise ValueError("At least 32 overlapping samples are required")
    x = x[:n] - np.mean(x[:n])
    y = y[:n] - np.mean(y[:n])
    max_lag = min(int(max_lag_s * fs), n - 1)
    cc = signal.correlate(x, y, mode="full", method="fft")
    lags = signal.correlation_lags(x.size, y.size, mode="full")
    selector = np.abs(lags) <= max_lag
    lags = lags[selector]
    cc = cc[selector]
    if normalize:
        denom = math.sqrt(float(np.sum(x * x) * np.sum(y * y))) or 1.0
        cc = cc / denom
    idx = int(np.argmax(np.abs(cc)))
    return {
        "lags_s": (lags / fs).tolist(),
        "correlation": cc.tolist(),
        "best_lag_s": float(lags[idx] / fs),
        "best_correlation": float(cc[idx]),
        "normalization": "zero-mean normalized" if normalize else "unnormalized",
        "max_lag_s": max_lag_s,
    }


@dataclass
class ProcessedSignal:
    samples: np.ndarray
    fs: float
    metadata: dict[str, Any]


def process_signal(
    samples: list[float] | np.ndarray,
    fs: float,
    *,
    detrend: str = "linear",
    demean: bool = True,
    bandpass: bool = True,
    low_cut_hz: float = 0.2,
    high_cut_hz: float = 8.0,
    notch_hz: float | None = None,
    window: str = "hann",
    nperseg: int = 512,
    unit: str = "unit",
) -> dict[str, Any]:
    raw = _finite_1d(samples, fs)
    original = raw.copy()
    filled, gap_info = gap_fill(raw)
    quality = quality_metrics(original, fs, unit)

    processed = detrend_signal(filled, detrend) if detrend != "none" else filled.copy()
    if demean:
        processed = demean_signal(processed)
    if bandpass:
        processed = butter_filter(processed, fs, "bandpass", low_cut_hz, high_cut_hz)
    if notch_hz is not None:
        processed = notch_filter(processed, fs, notch_hz)

    fft = amplitude_fft(processed, fs)
    psd = psd_welch(processed, fs, nperseg=nperseg, window=window)
    spectrogram = stft_spectrogram(processed, fs, nperseg=max(64, nperseg // 2), window=window)
    spec = spectral_features(psd["frequencies_hz"], psd["psd"])
    snr = signal_to_noise(processed, fs, low_cut_hz if bandpass else fs / 100, high_cut_hz if bandpass else fs / 2 * 0.9)
    envelope_values = envelope(processed)
    peaks = peak_stats(processed, fs)
    rms_value = rms(processed)
    absmax = float(np.max(np.abs(processed))) if processed.size else 0.0
    crest = absmax / rms_value if rms_value > 0 else 0.0
    zcr = float(np.mean(np.abs(np.diff(np.signbit(processed).astype(np.int8))))) * fs / 2
    thresholds = float(np.percentile(envelope_values, 95))
    active = envelope_values >= thresholds
    active_indices = np.where(active)[0]
    duration_active_s = float((active_indices[-1] - active_indices[0]) / fs) if active_indices.size > 1 else 0.0

    features = {
        "duration_s": float(processed.size / fs),
        "n_samples": int(processed.size),
        "sampling_rate_hz": float(fs),
        "amplitude_peak": absmax,
        "amplitude_rms": rms_value,
        "amplitude_peak_to_peak": float(np.ptp(processed)),
        "envelope_peak": float(np.max(envelope_values)),
        "crest_factor": float(crest),
        "kurtosis": float(stats.kurtosis(processed, fisher=True, bias=False)) if processed.size > 3 else 0.0,
        "skewness": float(stats.skew(processed, bias=False)) if processed.size > 2 else 0.0,
        "zero_crossing_rate_hz": zcr,
        "signal_energy": float(np.sum(np.square(processed)) / fs),
        "snr_db": snr["snr_db"],
        "active_duration_s": duration_active_s,
        "active_duty_cycle": float(np.mean(active)),
        **spec,
        **peaks,
        "quality_score": quality["quality_score"],
        "missing_pct": quality["missing_pct"],
        "saturation_pct": quality["saturation_pct"],
        "outlier_pct": quality["outlier_pct"],
        "unit": unit,
    }
    detection_score = compute_detection_score(features)
    features["detection_score"] = detection_score

    def downsample_series(x: np.ndarray, y: np.ndarray, max_points: int = 1200) -> tuple[list[float], list[float]]:
        step = max(1, int(math.ceil(x.size / max_points)))
        return x[::step].round(8).tolist(), y[::step].round(10).tolist()

    time_axis = np.arange(processed.size) / fs
    xs_raw, ys_raw = downsample_series(time_axis, original, 1400)
    _, ys_processed = downsample_series(time_axis, processed, 1400)
    _, ys_envelope = downsample_series(time_axis, envelope_values, 800)
    spec_idx = np.linspace(0, spectrogram["frequencies_hz"].size - 1, min(160, spectrogram["frequencies_hz"].size)).astype(int)
    time_idx = np.linspace(0, spectrogram["time_s"].size - 1, min(260, spectrogram["time_s"].size)).astype(int)
    config_payload = {
        "detrend": detrend, "demean": demean, "bandpass": bandpass, "low_cut_hz": low_cut_hz,
        "high_cut_hz": high_cut_hz, "notch_hz": notch_hz, "window": window, "nperseg": nperseg,
    }
    config_hash = hashlib.sha256(json.dumps(config_payload, sort_keys=True).encode()).hexdigest()[:16]
    return {
        "synthetic_input": None,
        "config": config_payload,
        "config_hash": config_hash,
        "waveform": {
            "time_s": xs_raw,
            "original": ys_raw,
            "processed": ys_processed,
            "envelope": ys_envelope,
            "unit": unit,
        },
        "spectrum": {
            "frequencies_hz": psd["frequencies_hz"][:900].round(6).tolist(),
            "psd": psd["psd"][:900].round(12).tolist(),
            "fft_frequencies_hz": fft["frequencies_hz"][:900].round(6).tolist(),
            "fft_amplitude": fft["amplitude"][:900].round(10).tolist(),
        },
        "spectrogram": {
            "time_s": spectrogram["time_s"][time_idx].round(4).tolist(),
            "frequencies_hz": spectrogram["frequencies_hz"][spec_idx].round(4).tolist(),
            "magnitude_db": np.round(spectrogram["magnitude_db"][np.ix_(spec_idx, time_idx)], 2).tolist(),
        },
        "features": features,
        "quality": quality,
        "gap_info": gap_info,
        "methods": {
            "detrend": "SciPy signal.detrend" if detrend != "none" else "disabled",
            "filter": "zero-phase 4th-order Butterworth (SOS, filtfilt)" if bandpass else "disabled",
            "psd": "Welch median-averaged PSD",
            "spectrogram": "short-time Fourier transform, Hann window",
            "snr": "Welch band-power ratio; noise = median above high cutoff",
        },
        "assumptions": [
            "Uniform sampling after gap interpolation; interpolated intervals are not real measurements.",
            "Zero-phase filtering is non-causal and must not be used for real-time onset timing.",
            "SNR is relative to the selected analysis band and local spectrum, not an absolute noise standard.",
        ],
    }


def compute_detection_score(features: dict[str, Any]) -> float:
    """Transparent baseline score in [0, 1]. This is not a calibrated probability."""
    snr = float(features.get("snr_db", 0.0))
    quality = float(features.get("quality_score", 0.0))
    crest = float(features.get("crest_factor", 0.0))
    snr_component = np.clip((snr - 2.0) / 22.0, 0.0, 1.0)
    quality_component = np.clip(quality / 100.0, 0.0, 1.0)
    transient_component = np.clip((crest - 1.2) / 3.0, 0.0, 1.0)
    score = 0.55 * snr_component + 0.3 * quality_component + 0.15 * transient_component
    return round(float(score), 4)


def extract_features(samples: list[float] | np.ndarray, fs: float, **kwargs: Any) -> dict[str, Any]:
    """Convenience wrapper returning only the feature dictionary."""
    return process_signal(samples, fs, **kwargs)["features"]


def feature_vector(features: dict[str, Any]) -> list[float]:
    keys = [
        "dominant_frequency_hz", "spectral_centroid_hz", "spectral_bandwidth_hz",
        "spectral_flatness", "spectral_entropy", "snr_db", "crest_factor",
        "kurtosis", "skewness", "active_duty_cycle", "quality_score",
    ]
    return [float(features.get(key, 0.0)) for key in keys]
