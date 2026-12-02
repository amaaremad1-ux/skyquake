"""Signal & sensor laboratories 13-16."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from scientific_engine import physics, signal_processing as sp

from . import common as c


def lab_sensor_calibration(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    true_amp = c.as_float(params, "true_amplitude_pa", 0.5)
    gain_error = c.as_float(params, "gain_error_pct", 5.0)
    offset = c.as_float(params, "offset_pa", 0.002)
    noise = c.as_float(params, "noise_pa", 0.005)
    clock_ms = c.as_float(params, "clock_offset_ms", 0.0)
    fs = 50.0
    duration = 24.0
    t = np.arange(int(fs * duration)) / fs
    reference = c.synthetic_transient(fs, duration, 0.8, true_amp, center_s=10.0, width_s=1.1)[1]
    rng = np.random.default_rng(seed)
    shift_samples = int(round(clock_ms / 1000.0 * fs))
    shifted_reference = np.roll(reference, shift_samples)
    observed = (1.0 + gain_error / 100.0) * shifted_reference + offset + rng.normal(0, noise, t.size)
    # Least-squares gain and offset against the known reference (a calibration test).
    denom = float(np.dot(reference, reference))
    estimated_gain = float(np.dot(reference, observed) / denom) if denom > 0 else 1.0
    estimated_offset = float(np.mean(observed - estimated_gain * reference))
    corrected = (observed - estimated_offset) / max(estimated_gain, 1e-9)
    corr = sp.cross_correlation(reference, observed, fs, max_lag_s=max(2.0, abs(clock_ms) / 1000.0 + 0.5))
    measured_shift_s = -float(corr["best_lag_s"])  # observed is delayed when lag is negative in this convention
    measured_shift_samples = int(round(measured_shift_s * fs))
    aligned = np.roll(observed, -measured_shift_samples)
    aligned_corrected = (aligned - estimated_offset) / max(estimated_gain, 1e-9)
    rmse_raw = float(np.sqrt(np.mean((observed - reference) ** 2)))
    rmse_corrected = float(np.sqrt(np.mean((corrected - reference) ** 2)))
    rmse_aligned = float(np.sqrt(np.mean((aligned_corrected - reference) ** 2)))
    metrics = [
        c.metric("True peak amplitude", round(true_amp, 5), "Pa"),
        c.metric("Injected gain error", round(gain_error, 2), "%"),
        c.metric("Estimated gain deviation", round(100.0 * (estimated_gain - 1.0), 3), "%", "Least-squares against reference"),
        c.metric("Injected offset", round(offset, 5), "Pa"),
        c.metric("Estimated offset", round(estimated_offset, 5), "Pa"),
        c.metric("Injected clock offset", round(clock_ms, 1), "ms"),
        c.metric("Measured clock offset", round(measured_shift_s * 1000.0, 1), "ms", "Cross-correlation peak"),
        c.metric("RMSE raw", round(rmse_raw, 5), "Pa"),
        c.metric("RMSE after gain/offset correction", round(rmse_corrected, 5), "Pa"),
        c.metric("RMSE after alignment", round(rmse_aligned, 5), "Pa"),
    ]
    charts = [
        c.chart(
            "line",
            "Synthetic calibration record",
            x_label="Time (s)",
            y_label="Pressure (Pa)",
            series_data=[
                c.series("Reference", t, reference, color="#64748b"),
                c.series("Observed", t, observed, color="#fb7185"),
                c.series("Corrected", t, corrected, color="#38bdf8"),
            ],
            note="Observed includes gain, offset, noise and optional clock shift.",
        ),
        c.chart(
            "line",
            "Correction residual",
            x_label="Time (s)",
            y_label="Residual (Pa)",
            series_data=[
                c.series("Raw residual", t, observed - reference, color="#fb7185"),
                c.series("Aligned residual", t, aligned_corrected - reference, color="#38bdf8"),
            ],
            note="Aligned residual uses the measured cross-correlation shift.",
        ),
        c.chart(
            "line",
            "Cross-correlation lag scan",
            x_label="Lag (s)",
            y_label="Normalized correlation",
            series_data=[c.series("Correlation", corr["lags_s"], corr["correlation"], color="#a78bfa")],
            note="Sign convention is reported in the payload; inspect before applying to real data.",
        ),
        c.chart(
            "bar",
            "Error budget",
            x_label="Term",
            y_label="Magnitude",
            series_data=[c.series("Error", ["Gain deviation (%)", "Offset (uPa)", "Clock offset (ms)", "Raw RMSE (uPa)"], [abs(100.0 * (estimated_gain - 1.0)), abs(estimated_offset) * 1e6, abs(measured_shift_s * 1000.0), rmse_raw * 1e6], color="#f59e0b", kind="bar")],
            note="Mixed units; diagnostic only.",
        ),
    ]
    return c.result(
        "sensor-calibration",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Calibration estimates",
                ["Quantity", "Injected", "Estimated", "Unit"],
                [
                    ["Gain deviation", round(gain_error, 3), round(100.0 * (estimated_gain - 1.0), 3), "%"],
                    ["DC offset", round(offset, 5), round(estimated_offset, 5), "Pa"],
                    ["Clock offset", round(clock_ms, 2), round(measured_shift_s * 1000.0, 2), "ms"],
                    ["Reference RMSE", 0.0, round(rmse_corrected, 5), "Pa"],
                ],
            )
        ],
        payload={
            "estimated_gain": estimated_gain,
            "estimated_offset_pa": estimated_offset,
            "measured_shift_s": measured_shift_s,
            "shift_samples": shift_samples,
            "cross_correlation": corr,
            "rmse_pa": {"raw": rmse_raw, "corrected": rmse_corrected, "aligned": rmse_aligned},
        },
        interpretation=[
            f"The least-squares gain estimate differs from unity by {100.0 * (estimated_gain - 1.0):.2f}% (injected {gain_error:.2f}%).",
            f"The measured clock shift is {measured_shift_s * 1000.0:.1f} ms (injected {clock_ms:.1f} ms).",
            f"Gain/offset correction lowers RMSE from {rmse_raw:.5f} Pa to {rmse_corrected:.5f} Pa; alignment gives {rmse_aligned:.5f} Pa.",
        ],
        limitations=[
            "The reference is a known synthetic waveform; real calibrations require a traceable reference sensor.",
            "A single sine-like packet cannot identify frequency-dependent gain, phase response or axis misalignment.",
            "Cross-correlation sign conventions must be validated against instrument timestamps before real use.",
        ],
        started=started,
    )


def lab_multi_event(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    freq_a = c.as_float(params, "frequency_a_hz", 0.8)
    freq_b = c.as_float(params, "frequency_b_hz", 5.5)
    overlap = c.as_float(params, "overlap_s", 0.2)
    amp_a = c.as_float(params, "amplitude_a", 0.8)
    amp_b = c.as_float(params, "amplitude_b", 0.5)
    fs = 100.0
    duration = 16.0
    t = np.arange(int(fs * duration)) / fs
    center_a = 5.0
    separation = max(0.45, 4.0 - max(0.0, overlap))
    center_b = center_a + separation
    comp_a = c.synthetic_transient(fs, duration, freq_a, amp_a, center_s=center_a, width_s=0.55)[1]
    comp_b = c.synthetic_transient(fs, duration, freq_b, amp_b, center_s=center_b, width_s=0.5)[1]
    rng = np.random.default_rng(seed)
    combined = comp_a + comp_b + rng.normal(0, 0.02, t.size)
    summarized = c.summarize_signal(combined, fs, low_cut=0.2, high_cut=25.0)
    features = summarized["features"]
    # Idealised band separation around each event frequency.
    try:
        band_a = sp.butter_filter(combined, fs, "bandpass", low_hz=max(0.1, freq_a * 0.55), high_hz=min(fs * 0.45, freq_a * 1.6))
        band_b = sp.butter_filter(combined, fs, "bandpass", low_hz=max(0.1, freq_b * 0.55), high_hz=min(fs * 0.45, freq_b * 1.6))
    except ValueError:
        band_a = combined.copy()
        band_b = combined.copy()
    component_corr = float(np.corrcoef(comp_a, comp_b)[0, 1]) if np.std(comp_a) > 0 and np.std(comp_b) > 0 else 0.0
    freq_sep = abs(freq_b - freq_a)
    relative_sep = freq_sep / max(min(freq_a, freq_b), 1e-9)
    peaks = features.get("peak_times_s") or []
    metrics = [
        c.metric("Event A frequency", round(freq_a, 3), "Hz"),
        c.metric("Event B frequency", round(freq_b, 3), "Hz"),
        c.metric("Frequency separation", round(freq_sep, 3), "Hz"),
        c.metric("Relative separation", round(relative_sep, 3), "ratio", "Separation / lower frequency"),
        c.metric("Temporal centre separation", round(separation, 3), "s"),
        c.metric("Component correlation", round(component_corr, 4), "coefficient", "Zero unless bursts overlap"),
        c.metric("Detected envelope peaks", len(peaks), "count"),
        c.metric("Combined SNR", round(float(features["snr_db"]), 2), "dB"),
    ]
    charts = [
        c.chart(
            "line",
            "Composite two-event waveform",
            x_label="Time (s)",
            y_label="Normalized pressure",
            series_data=[
                c.series("Combined", t, combined, color="#38bdf8"),
                c.series("Event A", t, comp_a, color="#f59e0b"),
                c.series("Event B", t, comp_b, color="#a78bfa"),
            ],
            note="Synthetic bursts with adjustable frequency, amplitude, and overlap.",
        ),
        c.chart(
            "line",
            "Idealised band-separated traces",
            x_label="Time (s)",
            y_label="Filtered amplitude",
            series_data=[
                c.series("Band around A", t, band_a, color="#f59e0b"),
                c.series("Band around B", t, band_b, color="#a78bfa"),
            ],
            note="Band separation works only when the two spectra are sufficiently distinct.",
        ),
    ]
    charts += c.signal_charts(summarized, title_prefix="Composite", max_spectrogram_bins=70)[1:]
    return c.result(
        "multi-event",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Event configuration",
                ["Event", "Frequency (Hz)", "Amplitude", "Centre (s)", "Width (s)"],
                [["A", freq_a, amp_a, center_a, 0.55], ["B", freq_b, amp_b, round(center_b, 3), 0.5]],
            )
        ],
        payload={
            "centers_s": [center_a, center_b],
            "separation_s": separation,
            "component_correlation": component_corr,
            "detected_peaks_s": peaks,
            "features": features,
        },
        interpretation=[
            f"The two bursts are separated by {freq_sep:.2f} Hz ({relative_sep:.2f} times the lower frequency).",
            f"Temporal overlap reduces the component correlation to {component_corr:.2f}; close frequencies make band separation unreliable.",
            f"The heuristic detector reports {len(peaks)} envelope peak(s) on the composite trace.",
        ],
        limitations=[
            "The sources are simple Gaussian-envelope sinusoids, not dispersed or multipath arrivals.",
            "Band separation is not source separation; overlapping spectra remain mixed.",
            "Peak detection counts depend on heuristic thresholds and may merge or split events.",
        ],
        started=started,
    )


def lab_signal_quality(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    signal_amp = c.as_float(params, "signal_amplitude", 0.6)
    noise_amp = c.as_float(params, "noise_amplitude", 0.03)
    missing_pct = c.as_float(params, "missing_pct", 0.0)
    saturation_pct = c.as_float(params, "saturation_pct", 0.0)
    outlier_pct = c.as_float(params, "outlier_pct", 0.0)
    fs = 50.0
    duration = 24.0
    t = np.arange(int(fs * duration)) / fs
    clean = c.synthetic_transient(fs, duration, 1.2, signal_amp, center_s=12.0, width_s=0.8)[1]
    rng = np.random.default_rng(seed)
    noisy = clean + c.colored_noise(rng, t.size, exponent=0.6) * noise_amp
    gapped, gap_info = c.apply_gaps(noisy, missing_pct, rng)
    saturated, saturated_count = c.clip_saturation(gapped, saturation_pct, rng)
    with_outliers, outlier_count = c.add_outliers(saturated, outlier_pct, rng)
    degraded = with_outliers
    clean_processed = c.summarize_signal(clean + rng.normal(0, noise_amp, t.size), fs, low_cut=0.3, high_cut=15.0)
    degraded_processed = c.summarize_signal(degraded, fs, low_cut=0.3, high_cut=15.0)
    cf = clean_processed["features"]
    df = degraded_processed["features"]
    peak_error = abs(float(df["amplitude_peak"]) - float(cf["amplitude_peak"]))
    metrics = [
        c.metric("Clean SNR", round(float(cf["snr_db"]), 2), "dB"),
        c.metric("Degraded SNR", round(float(df["snr_db"]), 2), "dB"),
        c.metric("SNR loss", round(float(cf["snr_db"] - df["snr_db"]), 2), "dB"),
        c.metric("Missing samples", gap_info["missing_samples"], "samples", f"{gap_info['missing_pct']:.1f}%"),
        c.metric("Saturated samples", saturated_count, "samples", f"{100.0 * saturated_count / t.size:.1f}%"),
        c.metric("Outlier samples", outlier_count, "samples", f"{100.0 * outlier_count / t.size:.1f}%"),
        c.metric("Quality score", round(float(df["quality_score"]), 2), "0-100", "Heuristic composite"),
        c.metric("Peak amplitude error", round(peak_error, 5), "normalized"),
        c.metric("Detection score", round(float(df["detection_score"]), 3), "0-1"),
    ]
    charts = [
        c.chart(
            "line",
            "Clean versus degraded synthetic trace",
            x_label="Time (s)",
            y_label="Normalized pressure",
            series_data=[
                c.series("Clean", t, clean + rng.normal(0, noise_amp, t.size), color="#64748b"),
                c.series("Degraded", t, degraded, color="#fb7185"),
            ],
            note="Gaps are linearly interpolated before display and analysis; they are not real samples.",
        ),
        c.chart(
            "bar",
            "Quality component penalties",
            x_label="Component",
            y_label="Value",
            series_data=[c.series("Penalty", ["Missing %", "Saturation %", "Outlier %", "Quality score"], [missing_pct, saturation_pct, outlier_pct, float(df["quality_score"])], color="#f59e0b", kind="bar")],
            note="The first three are percentages; quality is a 0-100 score.",
        ),
        c.chart(
            "bar",
            "Feature change",
            x_label="Feature",
            y_label="Relative change",
            series_data=[c.series("Delta", ["Peak", "RMS", "SNR", "Dominant freq"], [float(df["amplitude_peak"]) - float(cf["amplitude_peak"]), float(df["amplitude_rms"]) - float(cf["amplitude_rms"]), float(df["snr_db"]) - float(cf["snr_db"]), float(df["dominant_frequency_hz"]) - float(cf["dominant_frequency_hz"])], color="#a78bfa", kind="bar")],
            note="Mixed units; relative comparison only.",
        ),
    ]
    return c.result(
        "signal-quality",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Data-quality diagnostics",
                ["Metric", "Clean", "Degraded"],
                [
                    ["SNR (dB)", round(float(cf["snr_db"]), 2), round(float(df["snr_db"]), 2)],
                    ["Peak amplitude", round(float(cf["amplitude_peak"]), 5), round(float(df["amplitude_peak"]), 5)],
                    ["RMS", round(float(cf["amplitude_rms"]), 5), round(float(df["amplitude_rms"]), 5)],
                    ["Quality score", round(float(cf["quality_score"]), 2), round(float(df["quality_score"]), 2)],
                    ["Detection score", round(float(cf["detection_score"]), 3), round(float(df["detection_score"]), 3)],
                ],
            )
        ],
        payload={
            "gap_info": gap_info,
            "saturation_count": saturated_count,
            "outlier_count": outlier_count,
            "clean_features": cf,
            "degraded_features": df,
        },
        interpretation=[
            f"The induced degradations consume {missing_pct:.0f}% missing, {saturation_pct:.0f}% saturated and {outlier_pct:.0f}% outlier samples.",
            f"Heuristic quality falls from {cf['quality_score']:.1f} to {df['quality_score']:.1f} and SNR changes by {df['snr_db'] - cf['snr_db']:+.1f} dB.",
            "Linear gap interpolation can preserve timing but fabricates samples; saturation irreversibly loses peak amplitude.",
        ],
        limitations=[
            "Quality metrics are heuristics, not validated data-acceptance criteria.",
            "Gap filling is linear interpolation and must not be treated as recovered measurement.",
            "Saturation and outlier injection are idealized and may not match real instrument failure modes.",
        ],
        started=started,
    )


def lab_propagation_analysis(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    distance = c.as_float(params, "distance_km", 500.0)
    wind = c.as_float(params, "wind_speed_m_s", 25.0)
    wind_from = c.as_float(params, "wind_direction_deg", 270.0)
    temperature = c.as_float(params, "temperature_c", 12.0)
    frequency = c.as_float(params, "frequency_hz", 1.0)
    sound_speed = 331.3 + 0.606 * temperature
    wind_to = (wind_from + 180.0) % 360.0
    propagation_azimuth = 90.0
    projection = wind * math.cos(math.radians(propagation_azimuth - wind_to))
    celerity = max(220.0, sound_speed + 0.55 * projection)
    travel_time = distance * 1000.0 / celerity
    absorption = 0.00008 * (frequency**1.45) * distance
    # Synthetic received trace, illustrative focusing.
    focusing = 6.0
    received = c.clamp(6.0 * 10 ** (-absorption / 20.0) / max(distance, 1.0) * focusing, 1e-7, 20.0)
    fs = 50.0
    duration = max(10.0, min(300.0, travel_time * 1.05))
    t, transient = c.synthetic_transient(fs, duration, frequency, received, center_s=travel_time, width_s=max(0.4, 2.5 / max(frequency, 0.2)))
    rng = np.random.default_rng(seed)
    trace = transient + c.colored_noise(rng, t.size, exponent=1.0) * 0.01
    summarized = c.summarize_signal(trace, fs, low_cut=max(0.03, frequency * 0.25), high_cut=min(fs * 0.4, frequency * 5 + 2))
    features = summarized["features"]

    azimuths = np.arange(0, 360, 5.0)
    proj_grid = wind * np.cos(np.radians(azimuths - wind_to))
    celerity_grid = np.maximum(220.0, sound_speed + 0.55 * proj_grid)
    distances = np.linspace(10, 4000, 80)
    abs_grid = 0.00008 * (frequency**1.45) * distances
    travel_grid = distances * 1000.0 / celerity
    freqs = np.linspace(0.1, 8, 80)
    abs_freq = 0.00008 * (freqs**1.45) * distance
    metrics = [
        c.metric("Surface sound speed", round(sound_speed, 2), "m/s"),
        c.metric("Wind-to direction", round(wind_to, 1), "deg", "Opposite the meteorological from-direction"),
        c.metric("Along-path wind", round(projection, 2), "m/s", "Positive is tailwind"),
        c.metric("Effective celerity", round(celerity, 2), "m/s"),
        c.metric("Travel time", round(travel_time, 2), "s", f"{distance:.0f} km"),
        c.metric("Absorption", round(absorption, 4), "dB", "Broad empirical proxy"),
        c.metric("Modeled received amplitude", round(received, 6), "Pa", "Illustrative focusing"),
        c.metric("Synthetic SNR", round(float(features["snr_db"]), 2), "dB", "Against 0.01 Pa noise"),
    ]
    charts = [
        c.chart(
            "line",
            "Celerity versus source azimuth",
            x_label="Azimuth (deg)",
            y_label="Effective celerity (m/s)",
            series_data=[c.series("Celerity", azimuths, celerity_grid, color="#38bdf8")],
            note="Constant wind vector; no vertical structure.",
        ),
        c.chart(
            "line",
            "Travel time and absorption with distance",
            x_label="Distance (km)",
            y_label="Travel time (s) / absorption (dB)",
            series_data=[
                c.series("Travel time", distances, travel_grid, color="#f59e0b"),
                c.series("Absorption", distances, abs_grid, color="#fb7185"),
            ],
            note="Absorption is frequency-dependent; travel time uses the along-path celerity.",
        ),
        c.chart(
            "line",
            "Frequency-dependent absorption",
            x_label="Frequency (Hz)",
            y_label="Absorption (dB)",
            series_data=[c.series(f"{distance:.0f} km", freqs, abs_freq, color="#a78bfa")],
            note="Empirical power-law proxy, not a full atmospheric absorption model.",
        ),
    ]
    charts += c.signal_charts(summarized, title_prefix="Synthetic received transient", max_spectrogram_bins=60)
    bands = []
    for f in (0.2, 0.5, 1.0, 2.0, 5.0, 8.0):
        a = 0.00008 * (f**1.45) * distance
        bands.append([f, round(a, 4), round(10 ** (-a / 20.0), 6)])
    return c.result(
        "propagation-analysis",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Band attenuation at this distance",
                ["Frequency (Hz)", "Absorption (dB)", "Relative amplitude"],
                bands,
                note="Illustrative empirical absorption; not a validated transmission-loss table.",
            )
        ],
        payload={
            "projection_m_s": projection,
            "celerity_m_s": celerity,
            "travel_time_s": travel_time,
            "absorption_db": absorption,
            "received_amplitude_pa": received,
            "waveform_snr_db": features["snr_db"],
        },
        interpretation=[
            f"The wind is {abs(projection):.1f} m/s {'tailwind' if projection >= 0 else 'headwind'} along the 90-degree path.",
            f"That yields a {celerity:.1f} m/s effective celerity and a {travel_time:.1f} s travel time over {distance:.0f} km.",
            f"At {frequency:.1f} Hz the empirical absorption is {absorption:.2f} dB; higher frequencies attenuate faster.",
        ],
        limitations=[
            "The path is a single constant-vector approximation with no refraction or ducting.",
            "The amplitude and focusing factor are illustrative, not calibrated transmission loss.",
            "Real infrasound propagation depends strongly on season, stratospheric winds and source directivity.",
        ],
        started=started,
    )
