"""Independent source localization and origin-time estimation.

The estimator receives only virtual station coordinates, picked arrival times
and per-pick uncertainties. It never receives the simulation ground truth.
Ground truth is used afterwards, exclusively to compute error metrics.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import numpy as np
from scipy.optimize import least_squares

from .trajectory import haversine_km

EARTH_RADIUS_KM = 6371.0088
MODALITY_CONFIG = {
    "infrasound": {
        "min_celerity": 270.0,
        "max_celerity": 380.0,
        "min_stations": 4,
        "label": "infrasound",
        "wind_terms": True,
    },
    "seismic": {
        "min_celerity": 4500.0,
        "max_celerity": 8600.0,
        "min_stations": 4,
        "label": "P-wave seismic",
        "wind_terms": False,
    },
}


def _unit_vectors(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    lat_r = np.radians(lat)
    lon_r = np.radians(lon)
    return np.stack(
        [np.cos(lat_r) * np.cos(lon_r), np.cos(lat_r) * np.sin(lon_r), np.sin(lat_r)], axis=-1
    )


def _distances_from_point(lat: float, lon: float, station_lat: np.ndarray, station_lon: np.ndarray) -> np.ndarray:
    point = _unit_vectors(np.array([lat]), np.array([lon]))[0]
    stations = _unit_vectors(station_lat, station_lon)
    dot = np.clip(stations @ point, -1.0, 1.0)
    return EARTH_RADIUS_KM * np.arccos(dot)


def _distances_from_grid(grid_lat: np.ndarray, grid_lon: np.ndarray, station_lat: np.ndarray, station_lon: np.ndarray) -> np.ndarray:
    grid = _unit_vectors(grid_lat, grid_lon)
    stations = _unit_vectors(station_lat, station_lon)
    dot = np.clip(grid @ stations.T, -1.0, 1.0)
    return EARTH_RADIUS_KM * np.arccos(dot)


def _azimuths_from_point(lat: float, lon: float, station_lat: np.ndarray, station_lon: np.ndarray) -> np.ndarray:
    """Initial bearing from a candidate source to each station, in degrees."""
    phi1 = math.radians(lat)
    lambda1 = math.radians(lon)
    phi2 = np.radians(station_lat)
    lambda2 = np.radians(station_lon)
    delta_lambda = lambda2 - lambda1
    y = np.sin(delta_lambda) * np.cos(phi2)
    x = np.cos(phi1) * np.sin(phi2) - np.sin(phi1) * np.cos(phi2) * np.cos(delta_lambda)
    return (np.degrees(np.arctan2(y, x)) + 360.0) % 360.0


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights)
    if cumulative[-1] <= 0:
        return float(np.median(values))
    return float(values[np.searchsorted(cumulative, 0.5 * cumulative[-1])])


def _weighted_median_axis(values: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Weighted median along axis 1 for a (candidates, stations) matrix."""
    order = np.argsort(values, axis=1)
    sorted_values = np.take_along_axis(values, order, axis=1)
    sorted_weights = weights[order]
    cumulative = np.cumsum(sorted_weights, axis=1)
    total = cumulative[:, -1]
    targets = 0.5 * total
    indices = np.argmax(cumulative >= targets[:, None], axis=1)
    return sorted_values[np.arange(sorted_values.shape[0]), indices]


def _collect_observations(infrasound: dict[str, Any], seismic: dict[str, Any], stations: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    station_map = {station["station_code"]: station for station in stations}
    output: dict[str, list[dict[str, Any]]] = {"infrasound": [], "seismic": []}
    for entry in infrasound.get("stations", []):
        if not entry.get("detected"):
            continue
        station = station_map.get(entry["station_code"])
        if not station:
            continue
        output["infrasound"].append(
            {
                "station_code": entry["station_code"],
                "latitude": float(station["latitude"]),
                "longitude": float(station["longitude"]),
                "timestamp_s": datetime.fromisoformat(entry["picked_arrival_utc"]).timestamp(),
                "sigma_s": float(entry.get("arrival_uncertainty_s") or 1.0),
                "snr_db": float(entry.get("snr_db") or 0.0),
                "modality": "infrasound",
            }
        )
    for entry in seismic.get("stations", []):
        if not entry.get("detected"):
            continue
        station = station_map.get(entry["station_code"])
        if not station:
            continue
        output["seismic"].append(
            {
                "station_code": entry["station_code"],
                "latitude": float(station["latitude"]),
                "longitude": float(station["longitude"]),
                "timestamp_s": datetime.fromisoformat(entry["picked_p_arrival_utc"]).timestamp(),
                "sigma_s": float(entry.get("arrival_uncertainty_s") or 0.5),
                "snr_db": float(entry.get("snr_db") or 0.0),
                "modality": "seismic",
            }
        )
    return output


def _fit(
    observations: list[dict[str, Any]],
    config: dict[str, float],
    seed: int,
    with_diagnostics: bool = True,
) -> dict[str, Any] | None:
    if len(observations) < int(config["min_stations"]):
        return None
    station_lat = np.array([item["latitude"] for item in observations])
    station_lon = np.array([item["longitude"] for item in observations])
    timestamps = np.array([item["timestamp_s"] for item in observations])
    sigma = np.maximum(0.15, np.array([item["sigma_s"] for item in observations]))
    weights = 1.0 / sigma**2
    t_ref = float(np.mean(timestamps))
    times = timestamps - t_ref
    cel_min = float(config["min_celerity"])
    cel_max = float(config["max_celerity"])
    wind_terms = bool(config.get("wind_terms"))

    # Coarse global grid. 3 degrees keeps this cheap while giving a usable
    # starting point for both regional and local networks.
    grid_lat = np.arange(-84.0, 84.1, 3.0)
    grid_lon = np.arange(-180.0, 180.0, 3.0)
    mesh_lat, mesh_lon = np.meshgrid(grid_lat, grid_lon)
    flat_lat = mesh_lat.ravel()
    flat_lon = mesh_lon.ravel()
    distances = _distances_from_grid(flat_lat, flat_lon, station_lat, station_lon)

    celerities = np.linspace(cel_min, cel_max, 9)
    best_scores = np.full(flat_lat.size, np.inf)
    best_t0 = np.zeros(flat_lat.size)
    best_celerity = np.zeros(flat_lat.size)
    for celerity in celerities:
        predicted = distances * 1000.0 / celerity
        candidate_t0 = _weighted_median_axis(times[None, :] - predicted, weights)
        residuals = times[None, :] - (candidate_t0[:, None] + predicted)
        normalized = residuals / sigma[None, :]
        # Huber-like robust weighted RMS.
        robust = np.where(np.abs(normalized) <= 2.0, normalized**2, 4.0 * np.abs(normalized) - 4.0)
        score = np.sqrt(np.average(robust, axis=1, weights=weights))
        better = score < best_scores
        best_scores[better] = score[better]
        best_t0[better] = candidate_t0[better]
        best_celerity[better] = celerity

    # Non-maximum suppression: keep well-separated coarse candidates.
    order = np.argsort(best_scores)
    candidates: list[dict[str, Any]] = []
    for index in order:
        if not np.isfinite(best_scores[index]):
            continue
        lat, lon = float(flat_lat[index]), float(flat_lon[index])
        if any(haversine_km(lat, lon, item["latitude"], item["longitude"]) < 600.0 for item in candidates):
            continue
        candidates.append(
            {
                "latitude": lat,
                "longitude": lon,
                "t0_relative_s": float(best_t0[index]),
                "celerity_m_s": float(best_celerity[index]),
                "score": float(best_scores[index]),
            }
        )
        if len(candidates) >= 6:
            break

    # Add deterministic seeds for compact networks where the global grid is
    # coarser than the network aperture: the station centroid and the earliest
    # arrivals. This is observation-driven, not ground-truth-driven.
    seed_locations: list[tuple[float, float, str]] = []
    centroid_weights = weights / weights.sum()
    seed_locations.append(
        (
            float(np.sum(station_lat * centroid_weights)),
            float(np.sum(station_lon * centroid_weights)),
            "station centroid",
        )
    )
    earliest = np.argsort(times)[:3]
    for index in earliest:
        seed_locations.append((float(station_lat[index]), float(station_lon[index]), "earliest arrival"))

    def evaluate_seed(lat: float, lon: float) -> dict[str, Any]:
        distance = _distances_from_point(lat, lon, station_lat, station_lon)
        best_local: dict[str, Any] | None = None
        for celerity in np.linspace(cel_min, cel_max, 13):
            predicted = distance * 1000.0 / celerity
            t0 = _weighted_median(times - predicted, weights)
            normalized = (times - (t0 + predicted)) / sigma
            robust = np.where(np.abs(normalized) <= 2.0, normalized**2, 4.0 * np.abs(normalized) - 4.0)
            score = float(np.sqrt(np.average(robust, weights=weights)))
            if best_local is None or score < best_local["score"]:
                best_local = {"t0_relative_s": t0, "celerity_m_s": float(celerity), "score": score}
        return {
            "latitude": lat,
            "longitude": lon,
            "t0_relative_s": float(best_local["t0_relative_s"]),
            "celerity_m_s": float(best_local["celerity_m_s"]),
            "score": float(best_local["score"]),
            "seed": True,
        }

    for lat, lon, _label in seed_locations:
        if any(haversine_km(lat, lon, item["latitude"], item["longitude"]) < 400.0 for item in candidates):
            continue
        candidates.append(evaluate_seed(lat, lon))
        if len(candidates) >= 10:
            break

    def effective_celerity(theta: np.ndarray, distance: np.ndarray) -> np.ndarray:
        base = theta[3]
        if not wind_terms:
            return np.full(distance.shape, base)
        azimuth = np.radians(_azimuths_from_point(theta[0], theta[1], station_lat, station_lon))
        projected = theta[4] * np.cos(azimuth) + theta[5] * np.sin(azimuth)
        return np.clip(base + projected, cel_min, cel_max)

    def residual_vector(theta: np.ndarray) -> np.ndarray:
        distance = _distances_from_point(theta[0], theta[1], station_lat, station_lon)
        celerity = effective_celerity(theta, distance)
        residual = (times - (theta[2] + distance * 1000.0 / celerity)) / sigma
        if wind_terms:
            # Weak prior: large wind projections must be supported by the data,
            # so a small network cannot absorb every pick discrepancy.
            residual = np.concatenate([residual, [theta[4] / 15.0, theta[5] / 15.0]])
        return residual

    lower = np.array([-89.5, -180.0, -4000.0, cel_min])
    upper = np.array([89.5, 180.0, 4000.0, cel_max])
    if wind_terms:
        lower = np.concatenate([lower, [-45.0, -45.0]])
        upper = np.concatenate([upper, [45.0, 45.0]])

    fits = []
    for candidate in candidates:
        theta0 = np.array(
            [candidate["latitude"], candidate["longitude"], candidate["t0_relative_s"], candidate["celerity_m_s"]]
        )
        if wind_terms:
            theta0 = np.concatenate([theta0, [0.0, 0.0]])
        try:
            result = least_squares(
                residual_vector,
                theta0,
                bounds=(lower, upper),
                loss="soft_l1",
                f_scale=1.0,
                max_nfev=240,
            )
        except Exception:  # noqa: BLE001 - optimization failure is reported, not hidden
            continue
        if not result.success and not np.isfinite(result.cost):
            continue
        residuals = residual_vector(result.x)
        rms = float(np.sqrt(np.mean(residuals[: len(times)] ** 2)))
        fits.append(
            {
                "latitude": float(result.x[0]),
                "longitude": float(result.x[1]),
                "t0_relative_s": float(result.x[2]),
                "celerity_m_s": float(result.x[3]),
                "wind_east_m_s": float(result.x[4]) if wind_terms else 0.0,
                "wind_north_m_s": float(result.x[5]) if wind_terms else 0.0,
                "rms_sigma": rms,
                "cost": float(result.cost),
                "nfev": int(result.nfev),
            }
        )
    if not fits:
        return None
    fits.sort(key=lambda item: (item["rms_sigma"], item["cost"]))
    best = fits[0]

    # Bootstrap uncertainty and station contributions.
    rng = np.random.default_rng(seed + 3301)
    bootstrap = []
    for _ in range(48 if with_diagnostics else 0):
        perturbed = timestamps + rng.normal(0.0, sigma)
        local_times = perturbed - t_ref

        def boot_residual(theta: np.ndarray) -> np.ndarray:
            distance = _distances_from_point(theta[0], theta[1], station_lat, station_lon)
            celerity = effective_celerity(theta, distance)
            residual = (local_times - (theta[2] + distance * 1000.0 / celerity)) / sigma
            if wind_terms:
                residual = np.concatenate([residual, [theta[4] / 15.0, theta[5] / 15.0]])
            return residual

        theta0 = np.array(
            [best["latitude"], best["longitude"], best["t0_relative_s"], best["celerity_m_s"]]
        )
        if wind_terms:
            theta0 = np.concatenate([theta0, [best["wind_east_m_s"], best["wind_north_m_s"]]])
        boot_lower = np.array([-89.5, -180.0, best["t0_relative_s"] - 400.0, cel_min])
        boot_upper = np.array([89.5, 180.0, best["t0_relative_s"] + 400.0, cel_max])
        if wind_terms:
            boot_lower = np.concatenate([boot_lower, [-45.0, -45.0]])
            boot_upper = np.concatenate([boot_upper, [45.0, 45.0]])
        try:
            result = least_squares(
                boot_residual,
                theta0,
                bounds=(boot_lower, boot_upper),
                loss="soft_l1",
                f_scale=1.0,
                max_nfev=70,
            )
            bootstrap.append(tuple(float(value) for value in result.x))
        except Exception:  # noqa: BLE001
            continue

    if len(bootstrap) >= 8:
        boot = np.array(bootstrap)
        lat_std = float(np.std(boot[:, 0], ddof=1))
        lon_std = float(np.std(boot[:, 1], ddof=1))
        t0_std = float(np.std(boot[:, 2], ddof=1))
        celerity_std = float(np.std(boot[:, 3], ddof=1))
        wind_east_std = float(np.std(boot[:, 4], ddof=1)) if wind_terms else 0.0
        wind_north_std = float(np.std(boot[:, 5], ddof=1)) if wind_terms else 0.0
    else:
        lat_std = lon_std = t0_std = celerity_std = float("nan")
        wind_east_std = wind_north_std = float("nan")

    lat_scale = 111.32
    lon_scale = max(1.0, 111.32 * math.cos(math.radians(best["latitude"])))
    horizontal_sigma_km = (
        math.sqrt((lat_std * lat_scale) ** 2 + (lon_std * lon_scale) ** 2)
        if np.isfinite(lat_std) and np.isfinite(lon_std)
        else 0.0
    )
    # Bootstrap spreads condition on the estimator's own model. Add an explicit
    # floor for unresolved systematic effects (burst altitude, atmospheric
    # structure) so the reported uncertainty is not overconfident.
    floor_km = 15.0 if config.get("label") == "infrasound" else 2.0
    horizontal_sigma_km = max(horizontal_sigma_km, floor_km)
    if np.isfinite(t0_std):
        t0_std = max(t0_std, 60.0 if config.get("label") == "infrasound" else 0.5)

    # Geometry: maximum azimuthal gap around the source.
    azimuths = np.array(
        [
            math.degrees(
                math.atan2(
                    math.sin(math.radians(lon - best["longitude"])) * math.cos(math.radians(lat)),
                    math.cos(math.radians(best["latitude"])) * math.sin(math.radians(lat))
                    - math.sin(math.radians(best["latitude"]))
                    * math.cos(math.radians(lat))
                    * math.cos(math.radians(lon - best["longitude"])),
                )
            )
            % 360.0
            for lat, lon in zip(station_lat, station_lon, strict=True)
        ]
    )
    if azimuths.size >= 2:
        sorted_az = np.sort(azimuths)
        gaps = np.diff(np.concatenate([sorted_az, [sorted_az[0] + 360.0]]))
        max_gap = float(np.max(gaps))
    else:
        max_gap = 360.0
    geometry_score = float(np.clip(1.0 - max_gap / 360.0, 0.0, 1.0))
    median_snr = float(np.median([item["snr_db"] for item in observations]))
    snr_score = float(np.clip(median_snr / 35.0, 0.0, 1.0))
    rms_score = float(np.clip(1.0 - best["rms_sigma"] / 4.0, 0.0, 1.0))
    confidence = float(
        np.clip(
            0.30 * min(1.0, len(observations) / 6.0)
            + 0.28 * geometry_score
            + 0.24 * rms_score
            + 0.18 * snr_score,
            0.0,
            1.0,
        )
    )

    # Residuals and leave-one-out contributions.
    residual_values = []
    for item, sigma_value in zip(observations, sigma, strict=True):
        distance = float(_distances_from_point(best["latitude"], best["longitude"], np.array([item["latitude"]]), np.array([item["longitude"]]))[0])
        if wind_terms:
            azimuth = math.radians(
                float(_azimuths_from_point(best["latitude"], best["longitude"], np.array([item["latitude"]]), np.array([item["longitude"]]))[0])
            )
            celerity_here = float(
                np.clip(
                    best["celerity_m_s"]
                    + best["wind_east_m_s"] * math.cos(azimuth)
                    + best["wind_north_m_s"] * math.sin(azimuth),
                    cel_min,
                    cel_max,
                )
            )
        else:
            celerity_here = best["celerity_m_s"]
        predicted = best["t0_relative_s"] + distance * 1000.0 / celerity_here
        residual_values.append(
            {
                "station_code": item["station_code"],
                "modality": item["modality"],
                "observed_arrival_s": round(float(item["timestamp_s"] - t_ref), 3),
                "predicted_arrival_s": round(float(predicted), 3),
                "residual_s": round(float((item["timestamp_s"] - t_ref) - predicted), 3),
                "normalized_residual": round(float(((item["timestamp_s"] - t_ref) - predicted) / sigma_value), 3),
                "sigma_s": round(float(sigma_value), 3),
                "snr_db": round(float(item["snr_db"]), 2),
            }
        )
    contributions = []
    for index, item in enumerate(observations if with_diagnostics else []):
        subset = [entry for position, entry in enumerate(observations) if position != index]
        if len(subset) < int(config["min_stations"]):
            influence = 1.0 / max(1, len(observations))
        else:
            leave_out = _fit(subset, config, seed, with_diagnostics=False)
            if leave_out is None:
                influence = 1.0 / max(1, len(observations))
            else:
                shift = haversine_km(best["latitude"], best["longitude"], leave_out["latitude"], leave_out["longitude"])
                influence = float(np.clip(shift / 250.0, 0.0, 1.0))
        contributions.append(
            {"station_code": item["station_code"], "modality": item["modality"], "influence": round(influence, 3)}
        )

    return {
        "latitude": best["latitude"],
        "longitude": best["longitude"],
        "t0_absolute_s": t_ref + best["t0_relative_s"],
        "celerity_m_s": best["celerity_m_s"],
        "wind_east_m_s": best["wind_east_m_s"],
        "wind_north_m_s": best["wind_north_m_s"],
        "rms_sigma": best["rms_sigma"],
        "confidence": confidence,
        "station_count": len(observations),
        "azimuthal_gap_deg": round(max_gap, 2),
        "geometry_score": round(geometry_score, 4),
        "median_snr_db": round(median_snr, 2),
        "uncertainty": {
            "latitude_std_deg": lat_std,
            "longitude_std_deg": lon_std,
            "origin_time_std_s": t0_std,
            "celerity_std_m_s": celerity_std,
            "wind_east_std_m_s": wind_east_std,
            "wind_north_std_m_s": wind_north_std,
            "horizontal_sigma_km": horizontal_sigma_km,
            "horizontal_95pct_km": 1.96 * horizontal_sigma_km,
            "bootstrap_samples": len(bootstrap),
        },
        "residuals": residual_values,
        "station_contributions": contributions,
        "candidates": candidates[:5],
    }


def localize(
    infrasound: dict[str, Any],
    seismic: dict[str, Any],
    stations: list[dict[str, Any]],
    seed: int = 42,
) -> dict[str, Any]:
    """Estimate a source from station coordinates and picked arrivals only.

    Ground truth is deliberately absent from this signature. Error metrics are
    computed afterwards by :func:`evaluate_localization`.
    """
    observations = _collect_observations(infrasound, seismic, stations)
    # Prefer infrasound for airburst localization; use seismic when infrasound
    # is insufficient. Do not blend two poorly constrained solutions blindly.
    modality = None
    fit = None
    if len(observations["infrasound"]) >= MODALITY_CONFIG["infrasound"]["min_stations"]:
        modality = "infrasound"
        fit = _fit(observations["infrasound"], MODALITY_CONFIG["infrasound"], seed)
    if fit is None and len(observations["seismic"]) >= MODALITY_CONFIG["seismic"]["min_stations"]:
        modality = "seismic"
        fit = _fit(observations["seismic"], MODALITY_CONFIG["seismic"], seed)
    if fit is None or fit["rms_sigma"] > 5.0 or fit["confidence"] < 0.25:
        used = observations.get(modality or "infrasound", [])
        return {
            "status": "inconclusive",
            "modality": modality,
            "method": "joint grid search + robust least squares",
            "reason": (
                "Insufficient or geometrically poor station coverage, or the arrival-time residuals "
                "are inconsistent with a single point source."
            ),
            "estimate": None,
            "observation_count": len(used),
            "uncertainty": None,
            "errors": None,
            "observations": used,
            "station_contributions": [],
            "residuals": [],
            "confidence": 0.0,
            "assumptions": [
                "Constant effective celerity along each source-station path.",
                "Surface or stratospheric arrival is treated as a direct branch.",
                "No ground-truth information is used by the estimator.",
            ],
        }

    estimate_time = datetime.fromtimestamp(fit["t0_absolute_s"], tz=timezone.utc)
    detections = observations.get(modality, [])
    return {
        "status": "estimated",
        "modality": modality,
        "method": "joint grid search + robust least squares with bootstrap uncertainty",
        "estimate": {
            "latitude": round(fit["latitude"], 5),
            "longitude": round(fit["longitude"], 5),
            "altitude_km": None,
            "altitude_note": "A burst altitude is not identifiable from surface arrival times alone with this model.",
            "utc": estimate_time.isoformat(),
            "celerity_m_s": round(fit["celerity_m_s"], 2),
            "origin_time_s": round(fit["t0_absolute_s"], 3),
        },
        "confidence": round(fit["confidence"], 4),
        "uncertainty": {
            **fit["uncertainty"],
            "note": (
                "Bootstrap spreads reflect the stated pick uncertainties and the assumed celerity model; "
                "a model floor is applied for unresolved atmospheric and burst-altitude effects."
            ),
        },
        "errors": None,
        "rms_arrival_residual_s": round(fit["rms_sigma"], 3),
        "residuals": fit["residuals"],
        "station_contributions": fit["station_contributions"],
        "candidates": fit["candidates"],
        "observation_count": fit["station_count"],
        "azimuthal_gap_deg": fit["azimuthal_gap_deg"],
        "observations": detections,
        "assumptions": [
            "Constant effective celerity along each path; wind and atmospheric structure are not inverted.",
            "All picks are associated with a single source; no outlier search over multiple events.",
            "The estimator receives station coordinates and picked arrival times only, never the ground truth.",
        ],
        "limitations": [
            "Location error can reach tens to hundreds of kilometres for regional networks with variable winds.",
            "Altitude is not estimated.",
            "Origin-time uncertainty is correlated with the assumed celerity.",
        ],
    }


def evaluate_localization(
    result: dict[str, Any],
    ground_truth: dict[str, Any],
) -> dict[str, Any]:
    """Attach error metrics after localization, using ground truth for scoring only.

    This is the only function in the estimation path that sees ground truth, and
    it cannot alter the estimate or its uncertainty.
    """
    truth_time = datetime.fromisoformat(str(ground_truth["utc"]).replace("Z", "+00:00"))
    detections = result.get("observations") or []
    first_detection = min((item["timestamp_s"] for item in detections), default=None)
    latency = (first_detection - truth_time.timestamp()) if first_detection is not None else None
    estimate = result.get("estimate")
    if result.get("status") != "estimated" or not estimate:
        return {**result, "errors": None}
    horizontal_error = haversine_km(
        estimate["latitude"],
        estimate["longitude"],
        ground_truth["latitude"],
        ground_truth["longitude"],
    )
    estimate_time = datetime.fromisoformat(str(estimate["utc"]).replace("Z", "+00:00"))
    time_error = (estimate_time - truth_time).total_seconds()
    errors = {
        "latitude_error_deg": round(estimate["latitude"] - ground_truth["latitude"], 5),
        "longitude_error_deg": round(estimate["longitude"] - ground_truth["longitude"], 5),
        "horizontal_error_km": round(horizontal_error, 3),
        "altitude_error_km": None,
        "time_error_s": round(time_error, 3),
        "first_detection_latency_s": round(latency, 3) if latency is not None else None,
        "rms_arrival_residual_s": result.get("rms_arrival_residual_s"),
    }
    return {**result, "errors": errors}
