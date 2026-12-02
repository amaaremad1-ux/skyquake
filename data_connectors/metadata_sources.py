from __future__ import annotations

from datetime import datetime
from xml.etree import ElementTree as ET

import httpx

from backend.config import get_settings
from .base import ConnectorResult, now_iso

ZENODO_DOI = "10.5281/zenodo.15868512"
WMPG_DOI = "10.3390/data10090138"


async def fetch_zenodo_metadata() -> ConnectorResult:
    settings = get_settings()
    headers = {"User-Agent": "SKYQUAKE-X/0.9 scientific research platform"}
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, headers=headers) as client:
        response = await client.get(settings.zenodo_record_url)
    if response.status_code != 200:
        return ConnectorResult(
            source_key="zenodo_wmpg", source_name="Zenodo curated meteor/optical/infrasound dataset",
            endpoint=str(response.url), status="error", retrieved_at=now_iso(),
            warnings=[f"HTTP {response.status_code}: {response.text[:240]}"],
        )
    payload = response.json()
    metadata = payload.get("metadata", {})
    files = payload.get("files", [])
    records = [{
        "id": payload.get("id"),
        "doi": payload.get("doi"),
        "title": metadata.get("title"),
        "description": metadata.get("description"),
        "license": (metadata.get("license") or {}).get("id"),
        "files": [
            {
                "key": f.get("key"),
                "size_bytes": f.get("size"),
                "download_url": (f.get("links") or {}).get("self"),
            }
            for f in files
        ],
        "source_key": "zenodo_wmpg",
        "source_url": f"https://doi.org/{ZENODO_DOI}",
        "is_synthetic": False,
        "raw_data_type": "dataset metadata and file inventory",
        "retrieved_at": now_iso(),
    }]
    return ConnectorResult(
        source_key="zenodo_wmpg", source_name="Zenodo curated meteor/optical/infrasound dataset",
        endpoint=str(response.url), status="ok", retrieved_at=now_iso(), records=records,
        raw_count=1, license="CC BY 4.0",
        warnings=[
            "Raw optical archive is several GB and is not automatically downloaded. "
            "Only metadata, summary tables and event records are integrated in this local build."
        ],
        metadata={"data_type": "dataset metadata", "doi": ZENODO_DOI, "files": len(files)},
    )


async def fetch_crossref_descriptor() -> ConnectorResult:
    settings = get_settings()
    url = f"https://api.crossref.org/works/{WMPG_DOI}"
    headers = {"User-Agent": "SKYQUAKE-X/0.9 (mailto:local-research@example.invalid)"}
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, headers=headers) as client:
        response = await client.get(url)
    if response.status_code != 200:
        return ConnectorResult(
            source_key="crossref_wmpg", source_name="Crossref data descriptor metadata",
            endpoint=url, status="error", retrieved_at=now_iso(),
            warnings=[f"HTTP {response.status_code}: {response.text[:240]}"],
        )
    message = response.json().get("message", {})
    issued = message.get("issued", {}).get("date-parts", [[None]])
    records = [{
        "doi": message.get("DOI"),
        "title": (message.get("title") or [""])[0],
        "publisher": message.get("publisher"),
        "published": issued[0][0] if issued else None,
        "url": message.get("URL"),
        "license": [lic.get("URL") for lic in message.get("license", [])],
        "source_key": "crossref_wmpg",
        "source_url": f"https://doi.org/{WMPG_DOI}",
        "is_synthetic": False,
        "raw_data_type": "bibliographic metadata",
        "retrieved_at": now_iso(),
    }]
    return ConnectorResult(
        source_key="crossref_wmpg", source_name="Crossref data descriptor metadata",
        endpoint=url, status="ok", retrieved_at=now_iso(), records=records, raw_count=1,
        license="Metadata via Crossref; article license CC BY 4.0",
        warnings=["Bibliographic metadata only. Raw waveform files are not provided by Crossref."],
        metadata={"data_type": "publication metadata"},
    )


async def fetch_goes_glm_catalog(max_keys: int = 5, day: str | None = None) -> ConnectorResult:
    """List public GOES GLM Level-2 files from the NOAA Open Data S3 bucket.

    This connector intentionally lists object metadata only. GLM NetCDF files are
    large and require domain-specific validation before ingest.
    """
    settings = get_settings()
    date = day or datetime.now().strftime("%Y/%j")
    prefix = f"GLM-L2-LCFA/{date}/"
    url = f"https://noaa-goes19.s3.amazonaws.com/?list-type=2&prefix={prefix}&max-keys={min(max(max_keys, 1), 50)}"
    headers = {"User-Agent": "SKYQUAKE-X/0.9 scientific research platform"}
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, headers=headers) as client:
        response = await client.get(url)
    if response.status_code != 200:
        return ConnectorResult(
            source_key="goes_glm", source_name="NOAA GOES GLM Level-2 public products",
            endpoint=url, status="error", retrieved_at=now_iso(),
            warnings=[f"HTTP {response.status_code}: {response.text[:240]}"],
        )
    try:
        root = ET.fromstring(response.text)
        ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
        contents = root.findall("s3:Contents", ns)
        keys = []
        for item in contents:
            key = item.findtext("s3:Key", default="", namespaces=ns)
            size = item.findtext("s3:Size", default="0", namespaces=ns)
            modified = item.findtext("s3:LastModified", default="", namespaces=ns)
            keys.append({
                "key": key,
                "size_bytes": int(size or 0),
                "last_modified": modified,
                "url": f"https://noaa-goes19.s3.amazonaws.com/{key}",
            })
    except ET.ParseError as exc:
        return ConnectorResult(
            source_key="goes_glm", source_name="NOAA GOES GLM Level-2 public products",
            endpoint=url, status="invalid_response", retrieved_at=now_iso(),
            warnings=[f"S3 XML parse error: {exc}"],
        )
    records = [{
        "product": "GOES-19 GLM L2 Lightning Cluster-Filter Algorithm",
        "prefix": prefix,
        "objects": keys,
        "source_key": "goes_glm",
        "source_url": url,
        "license": "NOAA open data; consult NOAA/NCEI terms.",
        "is_synthetic": False,
        "raw_data_type": "satellite product inventory (NetCDF files not ingested)",
        "retrieved_at": now_iso(),
    }]
    return ConnectorResult(
        source_key="goes_glm", source_name="NOAA GOES GLM Level-2 public products",
        endpoint=url, status="ok", retrieved_at=now_iso(), records=records, raw_count=len(keys),
        license="NOAA open data; consult NOAA/NCEI terms.",
        warnings=[
            "Only product inventory metadata is retrieved. GLM NetCDF science data are not ingested in this build.",
            "Lightning is not a meteor signature; GLM data require careful filtering for fireball candidates."
        ] if keys else ["No GLM files were found for the requested day prefix; this is an explicit empty result."],
        metadata={"data_type": "satellite product inventory", "prefix": prefix, "objects_found": len(keys)},
    )
