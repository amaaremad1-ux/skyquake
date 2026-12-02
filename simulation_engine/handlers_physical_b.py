"""Physical-event laboratories 5-8 (atmosphere, optical, magnetic, satellite)."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from scientific_engine import physics

from . import common as c


def lab_atmospheric_conditions(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    temperature = c.as_float(params, "temperature_c", 12.0)
    wind = c.as_float(params, "wind_speed_m_s", 25.0)
    wind_from = c.as_float(params, "wind_direction_deg", 270.0)
    frequency = c.as_float(params, "frequency_hz", 1.0)
    distance = c.as_float(params, "distance_km", 600.0)
    sound_speed = 331.3 + 0.606 * temperature
    altitudes = np.linspace(0, 86, 87)
    layers = [physics.standard_atmosphere(float(h)) for h in altitudes]
    layer_speed = np.array([layer["sound_speed_m_s"] for layer in layers])
    layer_temp = np.array([layer["temperature_k"] for layer in layers])
    layer_pressure = np.array([layer["pressure_pa"] for layer in layers])

    azimuths = np.arange(0, 360, 5.0)
    # Wind direction follows meteorological convention: direction the wind comes from.
    projection = wind * np.cos(np.radians(azimuths - (wind_from + 180.0) % 360.0))
    celerity = np.maximum(220.0, sound_speed + 0.55 * projection)
    travel_time = distance * 1000.0 / celerity
    downwind_idx = int(np.argmax(celerity))
    upwind_idx = int(np.argmin(celerity))
    absorption = 0.00008 * (frequency**1.45) * distance
    metrics = [
        c.metric("Surface sound speed", round(sound_speed, 2), "m/s", "Adiabatic approximation"),
        c.metric("Downwind celerity", round(celerity[downwind_idx], 2), "m/s", f"Azimuth {azimuths[downwind_idx]:.0f} deg"),
        c.metric("Upwind celerity", round(celerity[upwind_idx], 2), "m/s", f"Azimuth {azimuths[upwind_idx]:.0f} deg"),
        c.metric("Celerity contrast", round(celerity[downwind_idx] - celerity[upwind_idx], 2), "m/s", "Anisotropy proxy"),
        c.metric("Downwind travel time", round(distance * 1000.0 / celerity[downwind_idx], 1), "s", f"{distance:.0f} km"),
        c.metric("Upwind travel time", round(distance * 1000.0 / celerity[upwind_idx], 1), "s", f"{distance:.0f} km"),
        c.metric("Absorption", round(absorption, 4), "dB", "Broad empirical proxy"),
        c.metric("Stratopause temperature", round(float(layer_temp[50]), 2), "K", "US-standard-like profile"),
    ]
    charts = [
        c.chart(
            "line",
            "Approximate atmospheric profile",
            x_label="Altitude (km)",
            y_label="Temperature (K)",
            series_data=[c.series("Temperature", altitudes, layer_temp, color="#fb7185")],
            note="Piecewise standard-atmosphere-like approximation, 0-86 km.",
        ),
        c.chart(
            "line",
            "Sound speed versus altitude",
            x_label="Altitude (km)",
            y_label="Sound speed (m/s)",
            series_data=[c.series("Sound speed", altitudes, layer_speed, color="#38bdf8")],
            note="Derived from the same approximate temperature profile.",
        ),
        c.chart(
            "line",
            "Effective celerity versus propagation azimuth",
            x_label="Azimuth (deg)",
            y_label="Celerity (m/s)",
            series_data=[c.series("Celerity", azimuths, celerity, color="#f59e0b")],
            note=f"Meteorological wind from {wind_from:.0f} deg at {wind:.1f} m/s.",
        ),
        c.chart(
            "line",
            "Travel time versus azimuth",
            x_label="Azimuth (deg)",
            y_label="Travel time (s)",
            series_data=[c.series("Travel time", azimuths, travel_time, color="#a78bfa")],
            note=f"Constant horizontal path of {distance:.0f} km; no refraction.",
        ),
    ]
    sample_alt = [0, 5, 11, 20, 30, 40, 50, 60, 70, 80, 86]
    rows = []
    for h in sample_alt:
        layer = physics.standard_atmosphere(h)
        rows.append([
            h,
            round(layer["temperature_k"], 2),
            f"{layer['pressure_pa']:.3e}",
            round(layer["density_kg_m3"], 5),
            round(layer["sound_speed_m_s"], 2),
        ])
    return c.result(
        "atmospheric-conditions",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Atmospheric layer samples",
                ["Altitude (km)", "Temperature (K)", "Pressure (Pa)", "Density (kg/m3)", "Sound speed (m/s)"],
                rows,
                note="Engineering approximation; not a weather analysis or forecast.",
            )
        ],
        payload={
            "profile": {
                "altitude_km": c.round_list(altitudes, 3),
                "temperature_k": c.round_list(layer_temp, 3),
                "pressure_pa": c.round_list(layer_pressure, 3),
                "sound_speed_m_s": c.round_list(layer_speed, 3),
            },
            "azimuth_deg": c.round_list(azimuths, 3),
            "celerity_m_s": c.round_list(celerity, 3),
            "travel_time_s": c.round_list(travel_time, 3),
        },
        interpretation=[
            f"The downwind-upwind celerity contrast is {celerity[downwind_idx] - celerity[upwind_idx]:.1f} m/s for this wind.",
            f"For a {distance:.0f} km path, that changes the modeled travel time by {abs(travel_time[downwind_idx] - travel_time[upwind_idx]):.0f} s.",
            "The sound-speed minimum near the tropopause is visible but refraction is not solved in this lab.",
        ],
        limitations=[
            "The atmospheric profile is a coarse standard-atmosphere-like approximation, not a radiosonde or reanalysis.",
            "Wind is reduced to a single constant horizontal vector; vertical shear and gravity-wave ducting are absent.",
            "Travel times ignore refraction, shadow zones and terrain.",
        ],
        started=started,
    )


def lab_optical_observation(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    peak = c.as_float(params, "peak_brightness", 400.0)
    duration = c.as_float(params, "duration_s", 4.0)
    fps = c.as_float(params, "camera_fps", 30.0)
    background = c.as_float(params, "background", 12.0)
    saturation = c.as_float(params, "saturation_level", 2000.0)
    n = max(8, int(round(duration * fps)))
    t = np.arange(n) / fps
    rise = max(0.03, duration * 0.12)
    decay = max(0.08, duration * 0.38)
    center = duration * 0.3
    curve = np.where(
        t <= center,
        np.exp(-0.5 * ((t - center) / rise) ** 2),
        np.exp(-0.5 * ((t - center) / decay) ** 2),
    )
    curve = curve / max(float(curve.max()), 1e-9)
    rng = np.random.default_rng(seed)
    signal = peak * curve
    observed = signal + background + rng.normal(0, max(0.4, background * 0.08), n)
    observed = np.maximum(0.0, observed)
    saturated = observed >= saturation
    clipped = np.minimum(observed, saturation)
    threshold = background + max(3.0, background * 0.25)
    detected = clipped > threshold
    if detected.any():
        idx = np.flatnonzero(detected)
        start_s, end_s = float(t[idx[0]]), float(t[idx[-1]])
    else:
        start_s = end_s = 0.0
    peak_index = int(np.argmax(clipped))
    above_half = clipped >= (background + 0.5 * (clipped[peak_index] - background))
    fwhm_s = float(above_half.sum() / fps) if above_half.any() else 0.0
    snr = (float(clipped[peak_index]) - background) / max(float(np.std(clipped - signal)), 1e-6)
    metrics = [
        c.metric("Frames captured", n, "frames", f"{fps:.0f} fps over {duration:.2f} s"),
        c.metric("Peak observed brightness", round(float(clipped[peak_index]), 2), "relative"),
        c.metric("Saturation level", round(saturation, 1), "relative"),
        c.metric("Saturated frames", int(saturated.sum()), "frames", f"{100.0 * saturated.mean():.1f}%"),
        c.metric("Detected duration", round(end_s - start_s, 3), "s", "Frames above background threshold"),
        c.metric("FWHM", round(fwhm_s, 3), "s"),
        c.metric("Photometric SNR", round(snr, 2), "ratio", "Peak above background over residual noise"),
        c.metric("Peak frame", peak_index, "index"),
    ]
    charts = [
        c.chart(
            "line",
            "Synthetic optical light curve",
            x_label="Time (s)",
            y_label="Relative brightness",
            series_data=[
                c.series("Observed", t, clipped, color="#38bdf8"),
                c.series("Noise-free model", t, signal + background, color="#f59e0b"),
                c.series("Saturation", t, np.full_like(t, saturation), color="#fb7185", kind="line"),
            ],
            note="Asymmetric fast-rise/slow-decay synthetic flash. Saturation clips the observed curve.",
        ),
        c.chart(
            "bar",
            "Frame brightness histogram",
            x_label="Brightness bin",
            y_label="Frame count",
            series_data=[
                c.series(
                    "Frames",
                    np.histogram(clipped, bins=18)[1][:-1],
                    np.histogram(clipped, bins=18)[0],
                    color="#a78bfa",
                    kind="bar",
                )
            ],
            note="Bins are right-open; saturation creates a spike at the clip level.",
        ),
    ]
    frame_rows = [
        [int(i), round(float(t[i]), 3), round(float(observed[i]), 2), round(float(clipped[i]), 2), bool(saturated[i]), bool(detected[i])]
        for i in np.linspace(0, n - 1, min(20, n)).astype(int)
    ]
    return c.result(
        "optical-observation",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Sampled frames",
                ["Frame", "Time (s)", "Raw", "Clipped", "Saturated", "Above threshold"],
                frame_rows,
            )
        ],
        payload={
            "frames": int(n),
            "fps": fps,
            "saturation_fraction": round(float(saturated.mean()), 4),
            "detection_fraction": round(float(detected.mean()), 4),
            "threshold": round(threshold, 3),
            "light_curve": {
                "time_s": c.round_list(t, 4),
                "signal": c.round_list(signal, 4),
                "observed": c.round_list(clipped, 4),
                "noise_free": c.round_list(signal + background, 4),
            },
        },
        interpretation=[
            f"{int(saturated.sum())} of {n} frames reach the simulated saturation level, hiding the true peak.",
            f"The event remains above the detection threshold for {end_s - start_s:.2f} s at {fps:.0f} fps.",
            "A longer duration or lower frame rate reduces the number of samples across the flash.",
        ],
        limitations=[
            "The light curve is an asymmetric Gaussian synthetic, not a radiative-transfer or ablation luminosity model.",
            "Camera response, lens vignetting, atmospheric extinction and color information are not modeled.",
            "Brightness units are relative and cannot be converted to absolute magnitude without calibration.",
        ],
        started=started,
    )


def lab_magnetic_observation(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    anomaly = c.as_float(params, "anomaly_nt", 0.4)
    duration = c.as_float(params, "duration_s", 8.0)
    noise = c.as_float(params, "noise_nt", 0.05)
    fs = c.as_float(params, "sample_rate_hz", 1.0)
    n = max(16, int(round(duration * fs)))
    t = np.arange(n) / fs
    center = duration * 0.5
    width = max(0.15, duration * 0.12)
    pulse = anomaly * np.exp(-0.5 * ((t - center) / width) ** 2)
    # Add a slow instrument-like drift so the lab can show why baselines matter.
    drift = 0.08 * anomaly * (t / max(duration, 1e-6))
    rng = np.random.default_rng(seed)
    observed = pulse + drift + rng.normal(0, noise, n)
    baseline = np.polyval(np.polyfit(t, observed, 1), t)
    corrected = observed - baseline
    metrics = [
        c.metric("Samples", n, "samples", f"{fs:.2f} Hz"),
        c.metric("Peak anomaly", round(float(np.max(np.abs(corrected))), 4), "nT", "After linear baseline removal"),
        c.metric("RMS noise", round(float(np.std(observed - pulse - drift)), 4), "nT"),
        c.metric("Anomaly/noise", round(anomaly / max(noise, 1e-9), 2), "ratio"),
        c.metric("Pulse width", round(width, 3), "s", "Gaussian sigma"),
        c.metric("Drift over record", round(float(drift[-1] - drift[0]), 4), "nT", "Instrument-like linear trend"),
        c.metric("Detected peak time", round(float(t[int(np.argmax(np.abs(corrected)))]), 3), "s"),
        c.metric("Zero crossings", int(np.sum(np.diff(np.signbit(corrected)) != 0)), "count"),
    ]
    charts = [
        c.chart(
            "line",
            "Synthetic magnetometer record",
            x_label="Time (s)",
            y_label="Field change (nT)",
            series_data=[
                c.series("Observed", t, observed, color="#38bdf8"),
                c.series("Baseline fit", t, baseline, color="#f59e0b"),
                c.series("Noise-free pulse", t, pulse + drift, color="#a78bfa"),
            ],
            note="A slow linear drift is included to demonstrate baseline sensitivity.",
        ),
        c.chart(
            "line",
            "Baseline-corrected residual",
            x_label="Time (s)",
            y_label="Residual (nT)",
            series_data=[c.series("Corrected", t, corrected, color="#fb7185")],
            note="Linear detrend only; no instrument response or external-field model.",
        ),
    ]
    return c.result(
        "magnetic-observation",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Selected samples",
                ["Time (s)", "Observed (nT)", "Baseline (nT)", "Corrected (nT)"],
                [
                    [round(float(t[i]), 3), round(float(observed[i]), 4), round(float(baseline[i]), 4), round(float(corrected[i]), 4)]
                    for i in np.linspace(0, n - 1, min(16, n)).astype(int)
                ],
            )
        ],
        payload={
            "sampling_rate_hz": fs,
            "duration_s": duration,
            "noise_nt": noise,
            "anomaly_nt": anomaly,
            "drift_nt": round(float(drift[-1] - drift[0]), 6),
        },
        interpretation=[
            f"The injected anomaly is {anomaly:.3f} nT against {noise:.3f} nT noise.",
            f"A linear drift of {float(drift[-1] - drift[0]):.3f} nT would bias a simple peak measurement if uncorrected.",
            "Magnetic transients are non-specific; this lab does not claim that a meteor produces a detectable magnetic signal.",
        ],
        limitations=[
            "No magnetometer transfer function, orientation, temperature response or external field model.",
            "Space-weather, infrastructure and geological signals can dominate at these amplitudes.",
            "The anomaly shape is an assumed Gaussian pulse, not a physical airburst signature.",
        ],
        started=started,
    )


def lab_satellite_observation(params: dict[str, Any], seed: int) -> dict[str, Any]:
    started = time.perf_counter()
    energy = c.as_float(params, "source_energy_j", 1e12)
    transient = c.as_float(params, "transient_duration_s", 2.0)
    revisit = c.as_float(params, "revisit_s", 300.0)
    pixel = c.as_float(params, "pixel_km", 10.0)
    cloud = c.as_float(params, "cloud_cover_pct", 25.0)
    altitude_km = 500.0 if revisit < 3600 else 35786.0
    # Illustrative top-of-atmosphere irradiance proxy at the sensor aperture.
    irradiance = energy / (4.0 * math.pi * (altitude_km * 1000.0) ** 2 * max(transient, 0.05))
    sensor_threshold = 2.0e-6  # W/m2, an illustrative notional threshold
    cloud_factor = math.exp(-cloud / 38.0)
    pixel_factor = c.clamp(12.0 / max(pixel, 0.1), 0.15, 4.0)
    effective = irradiance * cloud_factor * pixel_factor
    ratio = effective / sensor_threshold
    detection_probability = 1.0 / (1.0 + math.exp(-(math.log10(max(ratio, 1e-12)) + 0.2) * 2.4))
    # How many frames could sample the transient in one overpass?
    frames = max(0.0, transient / max(revisit, 1e-6))
    rng = np.random.default_rng(seed)
    detected = bool(rng.random() < detection_probability)

    revisit_grid = np.logspace(1, 5, 120)
    altitude_grid = np.where(revisit_grid < 3600, 500.0, 35786.0)
    irr_grid = energy / (4.0 * math.pi * (altitude_grid * 1000.0) ** 2 * max(transient, 0.05))
    prob_grid = 1.0 / (1.0 + np.exp(-(np.log10(np.maximum(irr_grid * cloud_factor * pixel_factor / sensor_threshold, 1e-12)) + 0.2) * 2.4))
    cloud_grid = np.linspace(0, 100, 60)
    prob_cloud = 1.0 / (1.0 + np.exp(-(np.log10(np.maximum(irradiance * np.exp(-cloud_grid / 38.0) * pixel_factor / sensor_threshold, 1e-12)) + 0.2) * 2.4))
    metrics = [
        c.metric("Assumed sensor altitude", altitude_km, "km", "LEO if revisit < 1 h, else GEO"),
        c.metric("Irradiance proxy", f"{irradiance:.3e}", "W/m2"),
        c.metric("Cloud transmission", round(cloud_factor, 4), "fraction"),
        c.metric("Effective signal", f"{effective:.3e}", "W/m2"),
        c.metric("Signal/threshold", round(ratio, 3), "ratio", "Notional threshold"),
        c.metric("Modeled detection probability", round(detection_probability, 3), "probability"),
        c.metric("Sampling duty cycle", round(frames, 6), "fraction", "Transient duration / revisit interval"),
        c.metric("Draw outcome", "detected" if detected else "not detected", "", "Seeded Bernoulli draw, not a real observation"),
    ]
    charts = [
        c.chart(
            "line",
            "Detection probability versus revisit interval",
            x_label="Revisit interval (s)",
            y_label="Modeled probability",
            series_data=[c.series("Probability", revisit_grid, prob_grid, color="#38bdf8")],
            note="The vertical jump reflects the assumed LEO/GEO altitude switch at one hour.",
        ),
        c.chart(
            "line",
            "Cloud sensitivity",
            x_label="Cloud cover (%)",
            y_label="Modeled probability",
            series_data=[c.series("Probability", cloud_grid, prob_cloud, color="#f59e0b")],
            note="Exponential cloud attenuation with an illustrative scale of 38%.",
        ),
        c.chart(
            "bar",
            "Detection budget",
            x_label="Term",
            y_label="Value",
            series_data=[
                c.series(
                    "Budget",
                    ["Irradiance", "Cloud", "Pixel", "Effective", "Threshold"],
                    [irradiance, cloud_factor, pixel_factor, effective, sensor_threshold],
                    color="#a78bfa",
                    kind="bar",
                )
            ],
            note="Terms have different units; this is a diagnostic display, not a dimensionless budget.",
        ),
    ]
    return c.result(
        "satellite-observation",
        params,
        seed,
        metrics=metrics,
        charts=charts,
        tables=[
            c.table(
                "Observation geometry",
                ["Parameter", "Value", "Unit"],
                [
                    ["Source energy", f"{energy:.3e}", "J"],
                    ["Transient duration", transient, "s"],
                    ["Revisit interval", revisit, "s"],
                    ["Pixel footprint", pixel, "km"],
                    ["Cloud cover", cloud, "%"],
                    ["Assumed altitude", altitude_km, "km"],
                ],
            )
        ],
        payload={
            "detected_draw": detected,
            "detection_probability": round(float(detection_probability), 5),
            "irradiance_proxy_w_m2": irradiance,
            "cloud_transmission": round(float(cloud_factor), 5),
            "pixel_factor": round(float(pixel_factor), 5),
            "sensor_threshold_w_m2": sensor_threshold,
            "assumed_altitude_km": altitude_km,
        },
        interpretation=[
            f"This scenario gives a notional signal-to-threshold ratio of {ratio:.2f} and a modeled detection probability of {detection_probability:.2f}.",
            f"At {cloud:.0f}% cloud cover the illustrative transmission factor is {cloud_factor:.2f}.",
            f"A {revisit:.0f} s revisit samples only {100.0 * frames:.4f}% of the transient duration on average.",
        ],
        limitations=[
            "The sensor threshold, cloud scale and pixel factor are illustrative, not specifications of any real instrument.",
            "No point-spread function, background radiance, solar exclusion, parallax or detector saturation is modeled.",
            "The Bernoulli draw is a teaching device and must never be interpreted as a real satellite detection.",
        ],
        started=started,
    )
