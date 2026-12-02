from __future__ import annotations

import httpx

from backend.config import get_settings
from .base import ConnectorResult, now_iso


async def fetch_weather_context(latitude: float, longitude: float) -> ConnectorResult:
    """Fetch official US National Weather Service forecast context for a point.

    The NWS API covers the United States and territories only. Outside coverage the
    connector returns an explicit error rather than substituting synthetic weather.
    """
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Coordinates outside valid range")
    settings = get_settings()
    headers = {
        "User-Agent": "(SKYQUAKE-X research platform, local deployment)",
        "Accept": "application/geo+json",
    }
    license_text = "US Government work; NWS API terms and attribution apply."
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, headers=headers) as client:
        points = await client.get(f"{settings.noaa_nws_url}/points/{latitude:.4f},{longitude:.4f}")
        if points.status_code != 200:
            return ConnectorResult(
                source_key="noaa_nws", source_name="NOAA National Weather Service API",
                endpoint=str(points.url), status="outside_coverage" if points.status_code == 404 else "error",
                retrieved_at=now_iso(), license=license_text,
                warnings=[
                    f"HTTP {points.status_code}. NWS data are primarily for US locations. "
                    "No synthetic weather was substituted."
                ],
            )
        point_data = points.json()
        forecast_url = point_data.get("properties", {}).get("forecastHourly")
        if not forecast_url:
            return ConnectorResult(
                source_key="noaa_nws", source_name="NOAA National Weather Service API",
                endpoint=str(points.url), status="invalid_response", retrieved_at=now_iso(),
                license=license_text, warnings=["NWS point response did not contain forecastHourly."],
            )
        forecast = await client.get(forecast_url, headers={"User-Agent": headers["User-Agent"]})
    if forecast.status_code != 200:
        return ConnectorResult(
            source_key="noaa_nws", source_name="NOAA National Weather Service API",
            endpoint=str(forecast.url), status="error", retrieved_at=now_iso(),
            license=license_text, warnings=[f"HTTP {forecast.status_code} while fetching hourly forecast."],
        )
    payload = forecast.json()
    periods = payload.get("properties", {}).get("periods", [])[:12]
    records = [
        {
            "start_time": period.get("startTime"),
            "end_time": period.get("endTime"),
            "temperature_c": (float(period["temperature"]) - 32) * 5 / 9
            if period.get("temperatureUnit") == "F" and period.get("temperature") is not None else period.get("temperature"),
            "wind_speed": period.get("windSpeed"),
            "wind_direction": period.get("windDirection"),
            "short_forecast": period.get("shortForecast"),
            "relative_humidity_pct": (period.get("relativeHumidity") or {}).get("value"),
            "source_key": "noaa_nws",
            "source_url": str(forecast.url),
            "license": license_text,
            "is_synthetic": False,
            "raw_data_type": "forecast context; not a local observation",
            "retrieved_at": now_iso(),
        }
        for period in periods
    ]
    return ConnectorResult(
        source_key="noaa_nws", source_name="NOAA National Weather Service API",
        endpoint=str(forecast.url), status="ok", retrieved_at=now_iso(), records=records,
        raw_count=len(periods), license=license_text,
        warnings=[
            "Forecast values are not local measurements and only apply to US NWS coverage.",
            "NWS data are contextual; they are not used as direct proof of any event.",
        ],
        metadata={
            "forecast_office": point_data.get("properties", {}).get("forecastOffice"),
            "grid": {
                "x": point_data.get("properties", {}).get("gridX"),
                "y": point_data.get("properties", {}).get("gridY"),
            },
            "data_type": "weather forecast context",
        },
    )
