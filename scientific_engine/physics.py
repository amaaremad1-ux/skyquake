"""Simplified physical models used for hypothesis generation and experiments.

IMPORTANT: These are deliberately reduced-order models. They are not validated
operational forecast models and must not be presented as deterministic truth.
They are useful for exploring consistency, sensitivity, and observation design.
All outputs carry assumptions and model-version labels.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp

MODEL_VERSION = "reduced-physics-0.9"
EARTH_RADIUS_KM = 6371.0088

ASSUMPTIONS_METEOR = [
    "Single non-fragmenting body until a simplified peak-energy-deposition criterion is reached.",
    "Exponential isothermal atmosphere with scale height 8.0 km; no real-time weather profile.",
    "Drag coefficient and ablation coefficient are held constant.",
    "Luminous efficiency and infrasound conversion efficiency are illustrative parameters, not calibrated values.",
    "The model does not predict meteorite fall location or exact shock overpressure.",
]

ASSUMPTIONS_QUAKE = [
    "Homogeneous elastic half-space with fixed P and S velocities; no 3-D Earth structure.",
    "Amplitude attenuation uses a simplified geometric spreading and quality-factor term.",
    "Source-time function is a short Gaussian pulse; no finite-fault rupture mechanics.",
    "Site effects and local soil amplification are excluded.",
]

ASSUMPTIONS_INFRASOUND = [
    "Effective celerity combines an approximate sound speed with a constant horizontal wind projection.",
    "Atmospheric refraction, ducting, shadow zones, and terrain are not resolved.",
    "Absorption is represented by a simple frequency-dependent exponential term.",
    "Arrival times are approximate and are not suitable for operational warning.",
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return float(2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a))))


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return float((math.degrees(math.atan2(y, x)) + 360.0) % 360.0)


def destination_point(lat: float, lon: float, bearing_deg: float, distance_km: float) -> tuple[float, float]:
    p1, l1 = math.radians(lat), math.radians(lon)
    theta = math.radians(bearing_deg)
    delta = distance_km / EARTH_RADIUS_KM
    p2 = math.asin(math.sin(p1) * math.cos(delta) + math.cos(p1) * math.sin(delta) * math.cos(theta))
    l2 = l1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(p1),
        math.cos(delta) - math.sin(p1) * math.sin(p2),
    )
    return float(math.degrees(p2)), float((math.degrees(l2) + 540.0) % 360.0 - 180.0)


def standard_atmosphere(altitude_km: float) -> dict[str, float]:
    """Piecewise US-standard-like approximation (0-86 km), for engineering use."""
    h = max(0.0, min(float(altitude_km), 86.0))
    if h <= 11:
        t = 288.15 - 6.5 * h
        p = 101325.0 * (t / 288.15) ** 5.25588
        rho = p / (287.05 * t)
        c = math.sqrt(1.4 * 287.05 * t)
    elif h <= 20:
        t = 216.65
        p = 22632.1 * math.exp(-9.80665 * (h - 11) * 1000 / (287.05 * t))
        rho = p / (287.05 * t)
        c = math.sqrt(1.4 * 287.05 * t)
    else:
        # Loose stratosphere/mesosphere extension; adequate only for visualisation.
        t = max(150.0, 216.65 + 1.0 * (h - 20))
        rho = 0.08803 * math.exp(-(h - 20) / 6.5)
        p = rho * 287.05 * t
        c = math.sqrt(1.4 * 287.05 * t)
    return {"altitude_km": h, "temperature_k": t, "pressure_pa": p, "density_kg_m3": rho, "sound_speed_m_s": c}


def meteor_entry(
    initial_velocity_km_s: float = 18.0,
    entry_angle_deg: float = 45.0,
    initial_mass_kg: float = 1200.0,
    diameter_m: float = 1.2,
    bulk_density_kg_m3: float = 3300.0,
    drag_coefficient: float = 0.9,
    ablation_coefficient: float = 0.02,
    luminous_efficiency: float = 0.04,
) -> dict[str, Any]:
    """Reduced-order 1-D atmospheric entry and energy-deposition model.

    The returned airburst altitude is the altitude of maximum kinetic-energy loss
    rate, not a fragmentation simulation. Values depend strongly on unconstrained
    strength and ablation parameters.
    """
    if initial_velocity_km_s <= 1 or initial_velocity_km_s > 72:
        raise ValueError("Entry velocity must be between 1 and 72 km/s")
    if not 5 <= entry_angle_deg <= 90:
        raise ValueError("Entry angle must be between 5 and 90 degrees")
    if initial_mass_kg <= 0 or diameter_m <= 0 or bulk_density_kg_m3 <= 0:
        raise ValueError("Mass, size and density must be positive")
    gamma = math.radians(entry_angle_deg)
    scale_height_m = 8000.0
    rho0 = 1.225
    cd = float(drag_coefficient)
    sigma = float(ablation_coefficient)
    # Use an equivalent spherical radius consistent with requested diameter.
    radius = diameter_m / 2.0
    area = math.pi * radius**2
    v0 = initial_velocity_km_s * 1000.0
    mass0 = initial_mass_kg
    # Start at 100 km. State: altitude (m), speed (m/s), mass (kg).
    y0 = [100_000.0, v0, mass0]
    energy_density: list[tuple[float, float]] = []
    time_points: list[float] = []

    def rhs(_t: float, y: np.ndarray) -> list[float]:
        h, v, m = max(0.0, y[0]), max(1e-6, y[1]), max(1e-9, y[2])
        rho = rho0 * math.exp(-h / scale_height_m)
        a = area * (max(m, 1e-9) / mass0) ** (2.0 / 3.0)
        drag = 0.5 * cd * rho * v * v * a
        dm_dt = -0.5 * sigma * cd * rho * v * v * a / max(v, 1e-6) * v
        # dm/dt from Jones (1995) style ablation relation.
        dm_dt = -sigma * cd * rho * v * v * a
        dv_dt = -drag / m - 9.80665 * math.sin(gamma) * (m > 0)
        dh_dt = -v * math.sin(gamma)
        return [dh_dt, dv_dt, dm_dt]

    # Record energy deposition using a separate fine integration.
    t_eval = np.linspace(0, 120, 2401)
    sol = solve_ivp(rhs, (0, 120), y0, t_eval=t_eval, rtol=1e-7, atol=1e-6, max_step=0.1)
    if not sol.success or sol.y.shape[1] == 0:
        raise RuntimeError("Meteor entry integration failed")
    h = sol.y[0]
    v = sol.y[1]
    m = sol.y[2]
    valid = (h > 0) & (v > 0) & (m > 0.001 * mass0)
    if not np.any(valid):
        raise RuntimeError("No valid atmospheric trajectory")
    ke = 0.5 * m * v**2
    deposition = np.gradient(ke, sol.t)  # watts, negative is loss
    loss = np.maximum(0.0, -deposition)
    # Ignore the first instant where the object is outside the atmosphere.
    loss[~valid] = 0.0
    idx = int(np.argmax(loss))
    peak = float(loss[idx])
    if peak <= 0:
        peak = 1.0
    light = luminous_efficiency * loss
    burst_alt = float(h[idx] / 1000.0)
    # Simplified integrated deposited energy and kinetic energy budget.
    initial_ke = 0.5 * mass0 * v0**2
    final_ke = float(0.5 * m[np.where(valid)[0][-1]] * v[np.where(valid)[0][-1]] ** 2)
    deposited = max(1.0, initial_ke - final_ke)
    # Shock/infrasound energy conversion is intentionally uncertain.
    infrasound_energy_fraction = 0.001
    return {
        "model_version": MODEL_VERSION,
        "scenario_type": "synthetic simplified meteor entry",
        "initial_velocity_km_s": initial_velocity_km_s,
        "entry_angle_deg": entry_angle_deg,
        "initial_mass_kg": initial_mass_kg,
        "diameter_m": diameter_m,
        "initial_kinetic_energy_j": float(initial_ke),
        "deposited_energy_j": float(deposited),
        "peak_deposition_power_w": peak,
        "airburst_altitude_km": burst_alt,
        "airburst_time_s": float(sol.t[idx]),
        "terminal_speed_km_s": float(v[np.where(valid)[0][-1]] / 1000.0),
        "terminal_mass_kg": float(m[np.where(valid)[0][-1]]),
        "estimated_light_power_w": float(light[idx]),
        "estimated_infrasound_energy_j": float(deposited * infrasound_energy_fraction),
        "light_curve": {
            "time_s": sol.t[::12].round(3).tolist(),
            "altitude_km": (h[::12] / 1000).round(3).tolist(),
            "velocity_km_s": (v[::12] / 1000).round(3).tolist(),
            "power_w": loss[::12].round(1).tolist(),
        },
        "assumptions": ASSUMPTIONS_METEOR,
        "limitations": [
            "No fragmentation, strength, shape or spin model; airburst altitude is scenario-dependent.",
            "No ray tracing or atmospheric weather; infrasound energy is an order-of-magnitude proxy.",
            "Not suitable for hazard, impact, or meteorite-search predictions.",
        ],
        "units": {
            "altitude": "km", "velocity": "km/s", "power": "W", "energy": "J", "mass": "kg"
        },
    }


def earthquake_scenario(
    magnitude: float = 4.8,
    depth_km: float = 12.0,
    latitude: float = 36.2,
    longitude: float = 140.1,
    station_distances_km: list[float] | None = None,
    vp_km_s: float = 6.0,
    vs_km_s: float = 3.5,
    noise_level: float = 0.08,
    seed: int = 42,
) -> dict[str, Any]:
    """Simplified point-source earthquake and arrival-time model."""
    if not 0 <= magnitude <= 9.5:
        raise ValueError("Magnitude must be between 0 and 9.5")
    if depth_km <= 0:
        raise ValueError("Depth must be positive")
    if vp_km_s <= vs_km_s:
        raise ValueError("P velocity must exceed S velocity")
    rng = np.random.default_rng(seed)
    distances = station_distances_km or [80.0, 150.0, 260.0, 420.0, 700.0]
    stations = []
    energy_j = 10 ** (1.5 * magnitude + 4.8)
    for i, dist in enumerate(distances):
        hyp = math.sqrt(dist**2 + depth_km**2)
        tp = hyp / vp_km_s
        ts = hyp / vs_km_s
        # Crude amplitude scaling, normalized to an arbitrary instrument response.
        amp = 10 ** (0.8 * magnitude - 1.7 * math.log10(max(dist, 1))) / 1000.0
        stations.append(
            {
                "index": i,
                "distance_km": round(float(dist), 3),
                "p_arrival_s": round(tp, 4),
                "s_arrival_s": round(ts, 4),
                "s_minus_p_s": round(ts - tp, 4),
                "estimated_amplitude": float(max(amp, 1e-8)),
                "noise_level": noise_level,
            }
        )
    return {
        "model_version": MODEL_VERSION,
        "scenario_type": "synthetic simplified point-source earthquake",
        "magnitude": magnitude,
        "depth_km": depth_km,
        "latitude": latitude,
        "longitude": longitude,
        "energy_j": energy_j,
        "stations": stations,
        "assumptions": ASSUMPTIONS_QUAKE,
        "limitations": [
            "Uniform half-space travel times differ from real Earth structure by seconds to tens of seconds at regional distances.",
            "No finite fault, radiation pattern, site response, or magnitude saturation is modeled.",
        ],
        "units": {"distance": "km", "arrival_time": "s", "amplitude": "instrument-specific"},
        "noise_level": noise_level,
        "seed": seed,
        "rng_check": float(rng.normal()),
    }


def synthetic_seismic_waveform(
    fs: float = 100.0,
    duration_s: float = 30.0,
    stations: list[dict[str, Any]] | None = None,
    seed: int = 42,
    noise_level: float = 0.08,
) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * duration_s)) / fs
    outputs = []
    for st in (stations or []):
        trace = rng.normal(0, noise_level, t.size)
        for arrival_key, freq in (("p_arrival_s", 8.0), ("s_arrival_s", 3.5)):
            arr = float(st[arrival_key])
            if arr < duration_s:
                amp = st.get("estimated_amplitude", 0.1) * (1.0 if arrival_key[0] == "p" else 2.1)
                width = 0.9 if arrival_key[0] == "p" else 1.4
                pulse = amp * np.exp(-0.5 * ((t - arr) / width) ** 2) * np.sin(2 * math.pi * freq * (t - arr))
                trace += pulse
        outputs.append({"index": st["index"], "samples": trace.tolist(), "fs": fs, "unit": "normalized counts"})
    return outputs


def infrasound_propagation(
    source_lat: float,
    source_lon: float,
    source_altitude_km: float,
    stations: list[dict[str, Any]],
    temperature_c: float = 12.0,
    wind_speed_m_s: float = 20.0,
    wind_direction_deg: float = 270.0,
    dominant_frequency_hz: float = 1.0,
    seed: int = 42,
) -> dict[str, Any]:
    """Approximate infrasound travel time, bearing and relative amplitude."""
    if not stations:
        return {"stations": [], "assumptions": ASSUMPTIONS_INFRASOUND, "model_version": MODEL_VERSION}
    rng = np.random.default_rng(seed)
    sound_speed = 331.3 + 0.606 * temperature_c
    results = []
    for station in stations:
        lat, lon = float(station["latitude"]), float(station["longitude"])
        distance = haversine_km(source_lat, source_lon, lat, lon)
        bearing = initial_bearing_deg(source_lat, source_lon, lat, lon)
        station_to_source = (bearing + 180.0) % 360.0
        wind_projection = wind_speed_m_s * math.cos(
            math.radians(station_to_source - wind_direction_deg)
        )
        effective = max(220.0, sound_speed + 0.55 * wind_projection)
        travel_time = distance * 1000.0 / effective
        # Absorption increases with frequency; use a deliberately broad empirical scale.
        absorption_db = 0.00008 * (dominant_frequency_hz**1.45) * distance
        geometric_ratio = 1.0 / max(1.0, distance)
        rel_amp = geometric_ratio * 10 ** (-absorption_db / 20.0)
        results.append(
            {
                "station_code": station.get("station_code", f"S{len(results)+1:02d}"),
                "latitude": lat,
                "longitude": lon,
                "distance_km": round(distance, 3),
                "azimuth_from_source_deg": round(bearing, 2),
                "effective_celerity_m_s": round(effective, 3),
                "travel_time_s": round(travel_time, 3),
                "relative_amplitude": float(rel_amp),
                "absorption_db": round(absorption_db, 4),
                "jitter_s": round(float(rng.normal(0, 1.4)), 3),
                "wind_projection_m_s": round(wind_projection, 3),
            }
        )
    return {
        "model_version": MODEL_VERSION,
        "scenario_type": "synthetic simplified infrasound propagation",
        "sound_speed_m_s": round(sound_speed, 3),
        "temperature_c": temperature_c,
        "wind_speed_m_s": wind_speed_m_s,
        "wind_direction_deg": wind_direction_deg,
        "source_altitude_km": source_altitude_km,
        "stations": results,
        "assumptions": ASSUMPTIONS_INFRASOUND,
        "limitations": [
            "Effective celerity and absorption are not derived from a validated atmospheric specification.",
            "Shadow zones, stratospheric returns, and terrain diffraction may dominate real arrivals.",
        ],
        "units": {"distance": "km", "celerity": "m/s", "travel_time": "s"},
    }


def check_physical_consistency(
    event: dict[str, Any],
    observations: list[dict[str, Any]],
    propagation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate basic consistency constraints without proving a source type."""
    checks: list[dict[str, Any]] = []
    obs_with_station = [o for o in observations if o.get("station_latitude") is not None]
    event_lat, event_lon = event.get("latitude"), event.get("longitude")
    if event_lat is not None and event_lon is not None:
        for obs in obs_with_station:
            dist = haversine_km(event_lat, event_lon, obs["station_latitude"], obs["station_longitude"])
            observed_delay = float(obs.get("time_delay_s", 0.0))
            if obs.get("modality") == "infrasound":
                expected = dist * 1000.0 / 310.0
                tolerance = max(20.0, expected * 0.12)
                residual = observed_delay - expected
                checks.append(
                    {
                        "rule": "infrasound_arrival_distance",
                        "status": "pass" if abs(residual) <= tolerance else "conflict",
                        "observation": obs.get("observation_uid"),
                        "observed_delay_s": round(observed_delay, 3),
                        "expected_delay_s": round(expected, 3),
                        "residual_s": round(residual, 3),
                        "tolerance_s": round(tolerance, 3),
                        "assumptions": ["constant effective celerity 310 m/s", "no wind or terrain effects"],
                        "model": "reduced propagation timing",
                    }
                )
            elif obs.get("modality") == "seismic":
                expected = dist / 6.0
                tolerance = max(2.0, expected * 0.2)
                residual = observed_delay - expected
                checks.append(
                    {
                        "rule": "seismic_arrival_distance",
                        "status": "pass" if abs(residual) <= tolerance else "conflict",
                        "observation": obs.get("observation_uid"),
                        "observed_delay_s": round(observed_delay, 3),
                        "expected_delay_s": round(expected, 3),
                        "residual_s": round(residual, 3),
                        "tolerance_s": round(tolerance, 3),
                        "assumptions": ["homogeneous crust Vp=6 km/s"],
                        "model": "homogeneous crust timing",
                    }
                )
            if obs.get("dominant_frequency_hz") is not None:
                f = float(obs["dominant_frequency_hz"])
                if obs.get("modality") == "infrasound" and (f < 0.05 or f > 8.0):
                    checks.append(
                        {
                            "rule": "infrasound_frequency_plausibility",
                            "status": "warn",
                            "observation": obs.get("observation_uid"),
                            "detail": f"Dominant frequency {f:.3f} Hz lies outside the broad 0.05-8 Hz band used in this experiment.",
                            "assumptions": ["broad screening band only; not a source classifier"],
                        }
                    )
                if obs.get("modality") == "seismic" and f > 30:
                    checks.append(
                        {
                            "rule": "seismic_frequency_plausibility",
                            "status": "warn",
                            "observation": obs.get("observation_uid"),
                            "detail": f"Dominant frequency {f:.3f} Hz is high for the simplified regional seismic model.",
                            "assumptions": ["screening heuristic only"],
                        }
                    )
    time_uncertainty = max([float(o.get("time_uncertainty_ms", 0)) for o in observations] or [0.0])
    checks.append(
        {
            "rule": "timestamp_plausibility",
            "status": "conflict" if time_uncertainty > 2000 else "pass",
            "max_time_uncertainty_ms": time_uncertainty,
            "assumptions": ["station timing uncertainty must be small relative to modeled delays"],
        }
    )
    low_quality = [o for o in observations if float(o.get("quality_score", 0)) < 35]
    checks.append(
        {
            "rule": "signal_quality_sufficiency",
            "status": "warn" if low_quality else "pass",
            "low_quality_observations": [o.get("observation_uid") for o in low_quality],
            "assumptions": ["quality threshold 35/100 is a heuristic, not a validated detection limit"],
        }
    )
    conflicts = sum(1 for c in checks if c["status"] == "conflict")
    warnings = sum(1 for c in checks if c["status"] == "warn")
    return {
        "model_version": MODEL_VERSION,
        "overall": "conflict" if conflicts else ("caution" if warnings else "no_major_conflict"),
        "conflict_count": conflicts,
        "warning_count": warnings,
        "checks": checks,
        "interpretation": (
            "Passing these simplified checks does not confirm a meteor airburst or earthquake. "
            "It only indicates that selected observations are not obviously inconsistent with a proposed geometry."
        ),
        "propagation": propagation,
    }


def event_hypothesis_projection(
    event_type: str,
    lat: float,
    lon: float,
    origin_time_iso: str,
    stations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Small utility used by the digital twin and scenario composer."""
    if event_type == "earthquake":
        return earthquake_scenario(latitude=lat, longitude=lon)
    meteor = meteor_entry()
    propagation = infrasound_propagation(lat, lon, meteor["airburst_altitude_km"], stations)
    return {
        "origin_time": origin_time_iso,
        "meteor": meteor,
        "propagation": propagation,
        "lat": lat,
        "lon": lon,
        "disclaimer": "Reduced-order scenario projection, not a validated inversion.",
    }
