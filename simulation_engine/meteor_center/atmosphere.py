"""Atmosphere models used by the meteor entry integrator.

The US Standard 1976 implementation is piecewise over geopotential altitude
with a documented exponential extension above 84.852 km. Scenario-level
surface pressure and temperature offsets are applied as explicit, labeled
adjustments, not as a weather reanalysis.
"""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0088
EARTH_RADIUS_M = EARTH_RADIUS_KM * 1000.0
G0 = 9.80665
R_SPECIFIC = 287.05287
GAMMA = 1.4

_LAYERS = [
    (0.0, 11.0, -6.5, 288.15, 101325.0),
    (11.0, 20.0, 0.0, 216.65, 22632.06),
    (20.0, 32.0, 1.0, 216.65, 5474.889),
    (32.0, 47.0, 2.8, 228.65, 868.0187),
    (47.0, 51.0, 0.0, 270.65, 110.9063),
    (51.0, 71.0, -2.8, 270.65, 66.93887),
    (71.0, 84.852, -2.0, 214.65, 3.95642),
]

ASSUMPTIONS = [
    "US Standard 1976 is used as a climatological profile; no assimilation of the actual 3-D atmosphere.",
    "Wind is represented as a single horizontal vector at all altitudes, not a vertical wind profile.",
    "Surface pressure and temperature offsets are applied uniformly and are scenario adjustments, not weather data.",
    "Above 84.852 km the density uses an exponential extension with a 6.0 km scale height.",
]


def _geopotential(h_m: float) -> float:
    z = max(0.0, h_m)
    return (EARTH_RADIUS_M * z) / (EARTH_RADIUS_M + z) / 1000.0


def standard_atmosphere(altitude_m: float) -> dict[str, float]:
    """Return temperature (K), pressure (Pa), density (kg/m^3), sound speed (m/s)."""
    h = max(0.0, min(float(altitude_m), 1.0e6))
    z = _geopotential(h)
    if z <= 84.852:
        for base, top, lapse, base_t, base_p in _LAYERS:
            if base <= z <= top:
                delta = z - base
                if abs(lapse) < 1e-9:
                    temperature = base_t
                    pressure = base_p * math.exp(-G0 * delta * 1000.0 / (R_SPECIFIC * base_t))
                else:
                    temperature = base_t + lapse * delta
                    pressure = base_p * (temperature / base_t) ** (-G0 / (lapse * R_SPECIFIC / 1000.0))
                break
        else:
            temperature, pressure = 186.87, 0.3734
    else:
        base_density = 6.958e-6
        temperature = 186.87
        density_ext = base_density * math.exp(-(z - 84.852) / 6.0)
        pressure = density_ext * R_SPECIFIC * temperature
        return {
            "altitude_km": h / 1000.0,
            "temperature_k": temperature,
            "pressure_pa": pressure,
            "density_kg_m3": density_ext,
            "sound_speed_m_s": math.sqrt(GAMMA * R_SPECIFIC * temperature),
        }
    density = pressure / (R_SPECIFIC * temperature)
    return {
        "altitude_km": h / 1000.0,
        "temperature_k": temperature,
        "pressure_pa": pressure,
        "density_kg_m3": density,
        "sound_speed_m_s": math.sqrt(GAMMA * R_SPECIFIC * temperature),
    }


def atmosphere_at(
    altitude_m: float,
    model: str = "us_standard_1976",
    surface_pressure_pa: float = 101325.0,
    atmospheric_temperature_k: float = 288.15,
) -> dict[str, float]:
    """Scenario-adjusted atmosphere.

    The adjustment scales density by the surface-pressure ratio and by the
    temperature ratio, keeping the ideal-gas relation self-consistent at the
    surface. It is an explicit scenario perturbation, not real weather.
    """
    base = standard_atmosphere(altitude_m)
    pressure_ratio = max(0.35, min(1.1, surface_pressure_pa / 101325.0))
    temp_ratio = max(0.5, min(1.2, atmospheric_temperature_k / 288.15))

    if model == "exponential_8km":
        density = 1.225 * pressure_ratio * math.exp(-max(0.0, altitude_m) / 8000.0) / temp_ratio
        temperature = max(150.0, atmospheric_temperature_k - 0.0065 * max(0.0, altitude_m) / 1000.0)
        pressure = density * R_SPECIFIC * temperature
        sound = math.sqrt(GAMMA * R_SPECIFIC * temperature)
        return {
            "altitude_km": altitude_m / 1000.0,
            "temperature_k": temperature,
            "pressure_pa": pressure,
            "density_kg_m3": density,
            "sound_speed_m_s": sound,
        }

    density = base["density_kg_m3"] * pressure_ratio / temp_ratio
    if model == "polar_winter":
        density *= 1.08
    temperature = max(150.0, base["temperature_k"] + (atmospheric_temperature_k - 288.15))
    pressure = density * R_SPECIFIC * temperature
    sound = math.sqrt(GAMMA * R_SPECIFIC * temperature)
    return {
        "altitude_km": altitude_m / 1000.0,
        "temperature_k": temperature,
        "pressure_pa": pressure,
        "density_kg_m3": density,
        "sound_speed_m_s": sound,
    }


def effective_sound_speed(
    altitude_m: float,
    atmospheric_temperature_k: float,
    wind_speed_m_s: float,
    wind_direction_deg: float,
    propagation_bearing_deg: float,
    mode: str = "wind_adjusted",
) -> float:
    """Effective celerity for a horizontal propagation bearing."""
    at = atmosphere_at(altitude_m, "us_standard_1976", 101325.0, atmospheric_temperature_k)
    base = at["sound_speed_m_s"]
    if mode != "wind_adjusted":
        return base
    projection = wind_speed_m_s * math.cos(math.radians(propagation_bearing_deg - wind_direction_deg))
    # Stratospheric ducting is not resolved; 0.55 is a documented effective factor.
    return max(200.0, base + 0.55 * projection)
