"""Numerical atmospheric entry, ablation, fragmentation and energy deposition.

Equations (documented, reduced-order):

* gravity           g(h) = g0 (R / (R+h))^2
* drag              D = 0.5 Cd rho(h) v^2 A(m)
* velocity          dv/dt = -D/m - g sin(gamma) + v^2 cos(gamma)/(R+h)
* altitude          dh/dt = -v sin(gamma)
* downrange         ds/dt = v cos(gamma) R/(R+h)
* mass loss         dm/dt = -0.5 sigma rho v^3 A(m)
* drag power        P(t) = 0.5 Cd rho v^3 A(m)
* thermal power     Q(t) = 0.5 Ch rho v^3 A(m)

The airburst location and time are the state at maximum drag power, computed
from the numerical solution. Nothing is hardcoded.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from .atmosphere import (
    ASSUMPTIONS as ATMOSPHERE_ASSUMPTIONS,
    EARTH_RADIUS_KM,
    EARTH_RADIUS_M,
    G0,
    atmosphere_at,
)

ASSUMPTIONS = [
    "Spherical Earth; no Earth rotation, oblateness, or terrain.",
    "Single body with a spherical cross-section that shrinks as m^(2/3) until fragmentation.",
    "Fragmentation is a discrete cross-section increase at a dynamic-pressure threshold; it is not a debris-cloud simulation.",
    "Constant drag, heat-transfer and ablation coefficients; no shape change, spin, or tumbling.",
    "Energy deposition is approximated by aerodynamic drag power; radiative and shock-radiation partitioning is not resolved.",
    "The initial mass, radius and density are treated as independent inputs; an inconsistency is reported, not silently corrected.",
]

LIMITATIONS = [
    "Not a validated impact-risk, meteorite-fall, or operational warning model.",
    "The atmosphere is a climatological profile; real winds and density can shift the airburst by kilometres.",
    "Fragmentation and material strength are poorly constrained for real bodies.",
    "Energy partitioning between light, shock and heat is not calibrated.",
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


def _derivatives(
    h: float,
    v: float,
    m: float,
    s: float,
    gamma: float,
    area0: float,
    mass0: float,
    area_factor: float,
    params: dict[str, Any],
) -> tuple[float, float, float, float, dict[str, float]]:
    at = atmosphere_at(
        h,
        params["atmosphere_model"],
        params["surface_pressure_pa"],
        params["atmospheric_temperature_k"],
    )
    rho = at["density_kg_m3"]
    radius_factor = max(0.02, (max(m, 1e-9) / mass0)) ** (2.0 / 3.0)
    area = area0 * radius_factor * area_factor
    drag = 0.5 * params["drag_coefficient"] * rho * v * v * area
    gravity = G0 * (EARTH_RADIUS_M / (EARTH_RADIUS_M + max(h, 0.0))) ** 2
    dv = -drag / max(m, 1e-9) - gravity * math.sin(gamma) + (v * v / (EARTH_RADIUS_M + max(h, 0.0))) * math.cos(gamma)
    dh = -v * math.sin(gamma)
    dm = -0.5 * params["ablation_coefficient_s2_m2"] * rho * v**3 * area
    ds = v * math.cos(gamma) * EARTH_RADIUS_M / (EARTH_RADIUS_M + max(h, 0.0)) / 1000.0
    dynamic_pressure = 0.5 * rho * v * v
    return dh, dv, dm, ds, {
        "rho": rho,
        "drag_force": drag,
        "drag_power": 0.5 * params["drag_coefficient"] * rho * v**3 * area,
        "thermal_power": 0.5 * params["heat_transfer_coefficient"] * rho * v**3 * area,
        "dynamic_pressure": dynamic_pressure,
        "area": area,
        "temperature": at["temperature_k"],
        "sound_speed": at["sound_speed_m_s"],
    }


def simulate_entry(params: dict[str, Any], advanced: dict[str, float], seed: int = 42) -> dict[str, Any]:
    """Integrate the entry trajectory and return ground truth plus sampled series."""
    gamma = math.radians(float(params["entry_angle_deg"]))
    mass0 = float(params["mass_kg"])
    radius0 = float(params["radius_m"])
    area0 = math.pi * radius0**2
    h = float(params["initial_altitude_km"]) * 1000.0
    v = float(params["initial_velocity_km_s"]) * 1000.0
    m = mass0
    s = 0.0
    t = 0.0

    if mass0 <= 0 or radius0 <= 0:
        raise ValueError("Mass and radius must be positive")
    volume = (4.0 / 3.0) * math.pi * radius0**3
    bulk_density = mass0 / volume
    density_consistency = {
        "entered_density_kg_m3": float(params["density_kg_m3"]),
        "implied_bulk_density_kg_m3": round(bulk_density, 3),
        "relative_difference": round(abs(bulk_density - float(params["density_kg_m3"])) / max(1.0, float(params["density_kg_m3"])), 4),
        "note": "Mass, radius and density are independent scenario inputs; the implied bulk density is reported for consistency.",
    }

    requested_dt = float(params["time_step_s"])
    dt = min(max(requested_dt, 0.002), 0.05)
    area_factor = 1.0
    fragmentation_events: list[dict[str, Any]] = []
    max_time = 900.0
    min_mass = max(1e-6, mass0 * 1e-5)

    samples: list[dict[str, Any]] = []
    sample_every = max(1, int(round(0.05 / dt)))
    step = 0
    unstable = False

    def record(state: dict[str, Any]) -> None:
        samples.append(state)

    initial_utc = datetime.fromisoformat(str(params["initial_utc"]).replace("Z", "+00:00"))
    if initial_utc.tzinfo is None:
        initial_utc = initial_utc.replace(tzinfo=timezone.utc)

    last_state = None
    while h > 0.0 and v > 40.0 and m > min_mass and t < max_time:
        dh, dv_dt, dm_dt, ds, diagnostics = _derivatives(
            h, v, m, s, gamma, area0, mass0, area_factor, params
        )
        # Fragmentation criterion: dynamic pressure exceeds the threshold.
        threshold = float(params["fragmentation_threshold_pa"])
        if diagnostics["dynamic_pressure"] > threshold and t > 0.15:
            if not fragmentation_events or diagnostics["dynamic_pressure"] > threshold * 4.0:
                if len(fragmentation_events) < 3 and (not fragmentation_events or diagnostics["dynamic_pressure"] > fragmentation_events[-1]["dynamic_pressure_pa"] * 4.0):
                    fragmentation_events.append(
                        {
                            "time_s": round(t, 3),
                            "altitude_km": round(h / 1000.0, 3),
                            "dynamic_pressure_pa": round(diagnostics["dynamic_pressure"], 2),
                            "velocity_km_s": round(v / 1000.0, 3),
                            "mass_kg": round(m, 3),
                            "area_factor": round(area_factor * advanced["fragmentation_area_factor"], 3),
                        }
                    )
                    area_factor *= advanced["fragmentation_area_factor"]

        # Classical RK4 step.
        def f(hh: float, vv: float, mm: float, ss: float) -> tuple[float, float, float, float]:
            a, b, c, d, _ = _derivatives(hh, vv, mm, ss, gamma, area0, mass0, area_factor, params)
            return a, b, c, d

        k1 = f(h, v, m, s)
        k2 = f(h + 0.5 * dt * k1[0], v + 0.5 * dt * k1[1], m + 0.5 * dt * k1[2], s + 0.5 * dt * k1[3])
        k3 = f(h + 0.5 * dt * k2[0], v + 0.5 * dt * k2[1], m + 0.5 * dt * k2[2], s + 0.5 * dt * k2[3])
        k4 = f(h + dt * k3[0], v + dt * k3[1], m + dt * k3[2], s + dt * k3[3])
        h_next = h + (dt / 6.0) * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
        v_next = v + (dt / 6.0) * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        m_next = m + (dt / 6.0) * (k1[2] + 2 * k2[2] + 2 * k3[2] + k4[2])
        s_next = s + (dt / 6.0) * (k1[3] + 2 * k2[3] + 2 * k3[3] + k4[3])

        if not all(math.isfinite(value) for value in (h_next, v_next, m_next, s_next)):
            unstable = True
            break
        h, v, m, s = max(0.0, h_next), max(0.0, v_next), max(0.0, m_next), max(0.0, s_next)
        t += dt
        step += 1
        last_state = {
            "rho": diagnostics["rho"],
            "drag_power": diagnostics["drag_power"],
            "thermal_power": diagnostics["thermal_power"],
            "dynamic_pressure": diagnostics["dynamic_pressure"],
            "area": diagnostics["area"],
            "temperature": diagnostics["temperature"],
            "sound_speed": diagnostics["sound_speed"],
        }
        if step % sample_every == 0 or h <= 0.0 or v <= 40.0:
            lat, lon = destination_point(
                float(params["initial_latitude_deg"]), float(params["initial_longitude_deg"]), float(params["entry_azimuth_deg"]), s
            )
            record(
                {
                    "time_s": round(t, 3),
                    "altitude_km": round(h / 1000.0, 4),
                    "velocity_km_s": round(v / 1000.0, 4),
                    "mass_kg": round(m, 4),
                    "downrange_km": round(s, 3),
                    "latitude": round(lat, 6),
                    "longitude": round(lon, 6),
                    "density_kg_m3": _round(diagnostics["rho"], 10),
                    "drag_power_w": _round(diagnostics["drag_power"], 3),
                    "thermal_power_w": _round(diagnostics["thermal_power"], 3),
                    "dynamic_pressure_pa": _round(diagnostics["dynamic_pressure"], 3),
                    "kinetic_energy_j": _round(0.5 * m * v * v, 3),
                }
            )

    if not samples:
        raise RuntimeError("Entry integration produced no samples")

    # Energy deposition series and ground truth peak.
    times = [sample["time_s"] for sample in samples]
    powers = [sample["drag_power_w"] for sample in samples]
    cumulative = [0.0]
    for index in range(1, len(samples)):
        cumulative.append(
            cumulative[-1] + 0.5 * (powers[index] + powers[index - 1]) * max(0.0, times[index] - times[index - 1])
        )
    peak_index = max(range(len(powers)), key=lambda index: powers[index])
    peak_sample = samples[peak_index]
    peak_power = powers[peak_index]
    deposited_to_peak = cumulative[peak_index]
    total_deposited = cumulative[-1]
    initial_ke = 0.5 * mass0 * (float(params["initial_velocity_km_s"]) * 1000.0) ** 2
    final_sample = samples[-1]

    half = peak_power / 2.0
    left = peak_index
    while left > 0 and powers[left] > half:
        left -= 1
    right = peak_index
    while right < len(powers) - 1 and powers[right] > half:
        right += 1
    duration = max(0.0, times[right] - times[left])

    ground_impact = peak_sample["altitude_km"] <= 1.0 and final_sample["altitude_km"] <= 1.0
    airburst = (not ground_impact) and peak_sample["altitude_km"] > 1.0 and peak_power > 1.0e5
    event_type = "airburst" if airburst else ("ground_impact" if ground_impact else "high_altitude_ablation")
    event_time = initial_utc + timedelta(seconds=float(peak_sample["time_s"]))

    ground_truth = {
        "event_type": event_type,
        "latitude": float(peak_sample["latitude"]),
        "longitude": float(peak_sample["longitude"]),
        "altitude_km": float(peak_sample["altitude_km"]),
        "time_s": float(peak_sample["time_s"]),
        "utc": event_time.isoformat(),
        "velocity_km_s": float(peak_sample["velocity_km_s"]),
        "remaining_mass_kg": float(peak_sample["mass_kg"]),
        "kinetic_energy_before_j": float(peak_sample["kinetic_energy_j"]),
        "deposited_energy_to_peak_j": float(deposited_to_peak),
        "total_deposited_energy_j": float(total_deposited),
        "initial_kinetic_energy_j": float(initial_ke),
        "peak_deposition_power_w": float(peak_power),
        "duration_s": float(duration),
        "fragmentation_state": "fragmented" if fragmentation_events else "intact",
        "fragmentation_events": fragmentation_events,
        "dynamic_pressure_at_peak_pa": float(peak_sample["dynamic_pressure_pa"]),
        "final_altitude_km": float(final_sample["altitude_km"]),
        "final_velocity_km_s": float(final_sample["velocity_km_s"]),
        "final_mass_kg": float(final_sample["mass_kg"]),
    }

    # Downsample the trajectory for transport while keeping all chart structure.
    stride = max(1, math.ceil(len(samples) / 320))
    trajectory = samples[::stride]
    if trajectory[-1] is not samples[-1]:
        trajectory.append(samples[-1])
    for index, sample in enumerate(trajectory):
        source_index = min(len(samples) - 1, index * stride)
        sample["cumulative_energy_j"] = _round(cumulative[source_index], 3)

    return {
        "model_version": "meteor-entry-1.0",
        "status": "completed" if not unstable else "completed_with_numerical_warning",
        "numerical_warning": unstable,
        "requested_time_step_s": requested_dt,
        "effective_time_step_s": dt,
        "initial_kinetic_energy_j": float(initial_ke),
        "ground_truth": ground_truth,
        "trajectory": trajectory,
        "energy_deposition_series": {
            "time_s": [round(times[index], 3) for index in range(0, len(times), stride)],
            "power_w": [round(powers[index], 3) for index in range(0, len(powers), stride)],
            "cumulative_energy_j": [round(cumulative[index], 3) for index in range(0, len(cumulative), stride)],
        },
        "density_consistency": density_consistency,
        "assumptions": ATMOSPHERE_ASSUMPTIONS + ASSUMPTIONS,
        "limitations": LIMITATIONS,
        "units": {
            "altitude_km": "km",
            "velocity_km_s": "km/s",
            "mass_kg": "kg",
            "power_w": "W",
            "energy_j": "J",
            "time_s": "s (since scenario start)",
        },
    }


def _round(value: float, digits: int) -> float:
    return float(round(float(value), digits))
