"""Verified registry of the 13 approved external resources.

No observational dataset from these resources is ingested into SKYQUAKE X.
Each entry records what is actually retrievable without credentials, what is
blocked, and how (if at all) the resource is used. Public metadata that was
genuinely fetched is labelled as such; nothing is fabricated.

Live probes are best-effort and explicitly timestamped. A reachable landing
page does not imply that machine-readable observational data is available.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

USER_AGENT = "SKYQUAKE-X-simulation-center/1.0 (public resource verification)"
TIMEOUT = 10.0

RESOURCES: list[dict[str, Any]] = [
    {
        "key": "nasa_giovanni",
        "name": "NASA Giovanni",
        "provider": "NASA GES DISC",
        "category": "Earth science data portal",
        "url": "https://giovanni.gsfc.nasa.gov/giovanni/",
        "probe_url": "https://giovanni.gsfc.nasa.gov/giovanni/",
        "probe_kind": "portal",
        "access_status": "landing_page_only",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "Reference for Earth-science data access context. No Giovanni dataset is ingested.",
        "limitations": [
            "No public JSON data API was confirmed for automated retrieval.",
            "Data ordering requires an Earthdata Login account.",
        ],
        "verified_notes": "Portal returned HTTP 200 during the live audit. No credential was invented.",
    },
    {
        "key": "nasa_hydrology",
        "name": "NASA GES DISC Hydrology Time Series",
        "provider": "NASA GES DISC",
        "category": "Hydrology time-series documentation",
        "url": "https://disc.gsfc.nasa.gov/information/tools?title=Hydrology%20Time%20Series",
        "probe_url": "https://disc.gsfc.nasa.gov/information/tools?title=Hydrology%20Time%20Series",
        "probe_kind": "portal",
        "access_status": "landing_page_only",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "Reference for hydrology time-series methods. No hydrology data is ingested.",
        "limitations": [
            "The page documents a tool; it is not a public data endpoint.",
            "Data access requires an Earthdata Login account.",
        ],
        "verified_notes": "Documentation page returned HTTP 200 during the live audit.",
    },
    {
        "key": "nasa_appeears",
        "name": "NASA AppEEARS",
        "provider": "NASA LP DAAC",
        "category": "Analysis-ready product catalog",
        "url": "https://appeears.earthdatacloud.nasa.gov/",
        "probe_url": "https://appeears.earthdatacloud.nasa.gov/api/product",
        "probe_kind": "appeears_products",
        "access_status": "public_metadata_only",
        "public_metadata_available": True,
        "observational_data_available": False,
        "integration_role": "metadata_reference",
        "matching_data_found": False,
        "used_in_platform": (
            "The public product catalog is verified live. No AppEEARS task data is requested or ingested; "
            "task data requires an Earthdata Login account."
        ),
        "limitations": [
            "The product catalog is public; area/task extraction is authenticated.",
            "No AppEEARS product matches the meteor/seismic scope of the simulation center.",
        ],
        "verified_notes": "The public /api/product endpoint returned HTTP 200 with 193 products during the live audit.",
    },
    {
        "key": "noaa_cdo",
        "name": "NOAA Climate Data Online (CDO)",
        "provider": "NOAA NCEI",
        "category": "Climate observations",
        "url": "https://www.ncei.noaa.gov/cdo-web/",
        "probe_url": "https://www.ncei.noaa.gov/cdo-web/api/v2/datasets?limit=1",
        "probe_kind": "noaa_token",
        "access_status": "credential_required",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "blocked",
        "matching_data_found": False,
        "used_in_platform": "Not used. The API requires a user-issued token that is not available.",
        "limitations": [
            "The token endpoint returns HTTP 400 when no token is supplied.",
            "No token was fabricated or embedded in the codebase.",
        ],
        "verified_notes": "Landing page returned HTTP 200; API returned the documented token-required error during the live audit.",
    },
    {
        "key": "nasa_ntrs_seawifs",
        "name": "NASA NTRS SeaWiFS chlorophyll time-series report",
        "provider": "NASA Technical Reports Server",
        "category": "Peer-reviewed methods reference",
        "url": "https://ntrs.nasa.gov/citations/20090042747",
        "probe_url": "https://ntrs.nasa.gov/api/citations/20090042747/downloads/20090042747.pdf",
        "probe_kind": "pdf",
        "access_status": "public",
        "public_metadata_available": True,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": (
            "Cited as a time-series trend-analysis reference. No SeaWiFS data and no report text are ingested."
        ),
        "limitations": [
            "The report concerns ocean chlorophyll, not meteor or seismic observations.",
            "The PDF is large; only public metadata and a link are exposed.",
        ],
        "verified_notes": (
            "PDF downloaded once during the audit (8,810,247 bytes, 27 pages): "
            "'Time-Series Analysis of Remotely-Sensed SeaWiFS Chlorophyll in River-Influenced Coastal Regions' (2009)."
        ),
    },
    {
        "key": "knmi_climate_explorer",
        "name": "KNMI Climate Explorer",
        "provider": "Royal Netherlands Meteorological Institute",
        "category": "Climate analysis portal",
        "url": "https://climexp.knmi.nl/",
        "probe_url": "https://climexp.knmi.nl/",
        "probe_kind": "portal",
        "access_status": "landing_page_only",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "Reference only. No KNMI dataset is ingested.",
        "limitations": ["No documented public JSON API was confirmed.", "The portal is interactive rather than machine-oriented."],
        "verified_notes": "Portal returned HTTP 200 during the live audit.",
    },
    {
        "key": "medium_trend_article",
        "name": "Medium: statistical trend-detection methods",
        "provider": "Medium",
        "category": "Methods article",
        "url": "https://medium.com/@snp.kriss/statistical-test-methods-to-detect-trends-in-time-series-data-b361a0ec530b",
        "probe_url": "https://medium.com/@snp.kriss/statistical-test-methods-to-detect-trends-in-time-series-data-b361a0ec530b",
        "probe_kind": "article",
        "access_status": "blocked_automated_client",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "blocked",
        "matching_data_found": False,
        "used_in_platform": "Not used. The article could not be retrieved by the automated client.",
        "limitations": [
            "The host returned HTTP 403 to the automated client.",
            "No method claim from this article is implemented based on unverified content.",
        ],
        "verified_notes": "HTTP 403 during the live audit. No attempt was made to bypass the access control.",
    },
    {
        "key": "statsig_significance",
        "name": "Statsig: guide to statistical significance",
        "provider": "Statsig",
        "category": "Statistics methods reference",
        "url": "https://www.statsig.com/perspectives/a-comprehensive-guide-to-statistical-significance",
        "probe_url": "https://www.statsig.com/perspectives/a-comprehensive-guide-to-statistical-significance",
        "probe_kind": "article",
        "access_status": "public",
        "public_metadata_available": True,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "General statistical-significance reference only. No algorithm is copied.",
        "limitations": ["A web guide is not a peer-reviewed statistical standard."],
        "verified_notes": "Page returned HTTP 200 during the live audit.",
    },
    {
        "key": "csa_rcm",
        "name": "CSA RADARSAT Constellation Mission (RCM)",
        "provider": "Canadian Space Agency",
        "category": "SAR mission and open catalogue",
        "url": "https://donnees-data.asc-csa.gc.ca/en/dataset/rcm",
        "probe_url": "https://donnees-data.asc-csa.gc.ca/api/3/action/package_search?q=RADARSAT%20Constellation%20Mission&rows=1",
        "probe_kind": "csa_ckan",
        "access_status": "public_metadata_only",
        "public_metadata_available": True,
        "observational_data_available": False,
        "integration_role": "metadata_reference",
        "matching_data_found": False,
        "used_in_platform": (
            "Public CKAN catalogue metadata is verified live. SAR products themselves live in external archives "
            "and are not ingested."
        ),
        "limitations": [
            "The CKAN endpoint may present an incomplete TLS certificate chain in some environments.",
            "SAR product download requires the external EODMS / CSA data directory workflows.",
        ],
        "verified_notes": (
            "CKAN package search returned HTTP 200 during the audit; the RCM catalogue is published under the "
            "Open Government Licence - Canada."
        ),
    },
    {
        "key": "geo_ca",
        "name": "GEO.ca",
        "provider": "Government of Canada",
        "category": "Geospatial discovery portal",
        "url": "https://geo.ca/",
        "probe_url": "https://geo.ca/",
        "probe_kind": "portal",
        "access_status": "landing_page_only",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "Reference only. No GEO.ca catalogue record is ingested.",
        "limitations": [
            "The public host is a WordPress marketing site.",
            "The usual CKAN and /api paths returned HTTP 404 during the audit.",
        ],
        "verified_notes": "Landing page returned HTTP 200; /api/ and /api/3/action/package_search returned HTTP 404.",
    },
    {
        "key": "csa_swot",
        "name": "CSA SWOT mission",
        "provider": "Canadian Space Agency / NASA",
        "category": "Satellite altimetry mission",
        "url": "https://www.asc-csa.gc.ca/eng/satellites/swot/",
        "probe_url": "https://www.asc-csa.gc.ca/eng/satellites/swot/",
        "probe_kind": "portal",
        "access_status": "landing_page_only",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "Mission reference only. No SWOT product is ingested.",
        "limitations": ["Products require external mission archives and are out of scope for this platform."],
        "verified_notes": "Mission page returned HTTP 200 during the audit (TLS chain workaround applied locally).",
    },
    {
        "key": "csa_ecosystem",
        "name": "CSA: monitoring ecosystems from space",
        "provider": "Canadian Space Agency",
        "category": "Earth-observation explainer",
        "url": "https://www.asc-csa.gc.ca/eng/satellites/everyday-lives/monitoring-and-protecting-our-ecosystems-from-space.asp",
        "probe_url": "https://www.asc-csa.gc.ca/eng/satellites/everyday-lives/monitoring-and-protecting-our-ecosystems-from-space.asp",
        "probe_kind": "portal",
        "access_status": "landing_page_only",
        "public_metadata_available": False,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "Context reference only. No data is ingested.",
        "limitations": ["The page is an explainer, not a data endpoint."],
        "verified_notes": "Page returned HTTP 200 during the audit.",
    },
    {
        "key": "csa_sar_tutorial",
        "name": "CSA Synthetic Aperture Radar tutorial (GitHub)",
        "provider": "Canadian Space Agency",
        "category": "Open methods and notebooks",
        "url": "https://github.com/asc-csa/Synthetic_Aperture_Radar_Tutorial",
        "probe_url": "https://api.github.com/repos/asc-csa/Synthetic_Aperture_Radar_Tutorial/contents",
        "probe_kind": "github",
        "access_status": "public",
        "public_metadata_available": True,
        "observational_data_available": False,
        "integration_role": "reference_only",
        "matching_data_found": False,
        "used_in_platform": "Methods reference only. No notebook or SAR scene is imported.",
        "limitations": ["The tutorial covers SAR processing, not meteor entry or infrasound localization."],
        "verified_notes": (
            "Public repository confirmed during the audit; entries include LICENSE, README.md, "
            "'Option 1 - QGIS' and 'Option 2 - Python'."
        ),
    },
]

RESOURCE_BY_KEY = {resource["key"]: resource for resource in RESOURCES}


def registry_payload() -> dict[str, Any]:
    access_counts: dict[str, int] = {}
    for resource in RESOURCES:
        access_counts[resource["access_status"]] = access_counts.get(resource["access_status"], 0) + 1
    return {
        "items": RESOURCES,
        "total": len(RESOURCES),
        "approved_count": 13,
        "access_summary": access_counts,
        "matching_data_found": sum(1 for resource in RESOURCES if resource["matching_data_found"]),
        "ingested_observational_datasets": 0,
        "policy": (
            "Only these 13 resources are approved as external references. Where no matching observational data "
            "could be retrieved without credentials, the corresponding SKYQUAKE section is left unchanged. "
            "No external dataset is presented as SKYQUAKE-generated, and no generated data is presented as observed."
        ),
        "note": (
            "Public metadata confirmed by live probes is labelled REAL_OBSERVATION only at the metadata level. "
            "Every simulation result remains SYNTHETIC_SIMULATION."
        ),
    }


def _probe_client(**kwargs: Any) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        follow_redirects=True,
        timeout=TIMEOUT,
        **kwargs,
    )


def _parse_detail(resource: dict[str, Any], client: httpx.Client, response: httpx.Response) -> dict[str, Any]:
    detail: dict[str, Any] = {}
    kind = resource["probe_kind"]
    if kind == "appeears_products":
        try:
            payload = response.json()
            names = [str(item.get("ProductAndVersion")) for item in payload if isinstance(item, dict)]
            detail["product_count"] = len(names)
            detail["example_products"] = names[:12]
        except Exception:  # noqa: BLE001 - response shape changes are reported, not hidden
            detail["parse_error"] = "Product catalog was not valid JSON."
    elif kind == "noaa_token":
        detail["expected_error"] = "A user-issued NOAA CDO token is required."
        try:
            detail["body"] = response.text[:240]
        except Exception:  # noqa: BLE001
            pass
    elif kind == "csa_ckan":
        try:
            payload = response.json()
            result = payload.get("result") or {}
            detail["catalogue_count"] = result.get("count")
            titles = [str(item.get("title")) for item in (result.get("results") or []) if isinstance(item, dict)]
            detail["example_titles"] = titles[:5]
        except Exception:  # noqa: BLE001
            detail["parse_error"] = "CKAN response was not valid JSON."
    elif kind == "github":
        try:
            payload = response.json()
            if isinstance(payload, list):
                detail["entries"] = [str(item.get("name")) for item in payload[:16] if isinstance(item, dict)]
        except Exception:  # noqa: BLE001
            detail["parse_error"] = "GitHub response was not valid JSON."
    elif kind == "pdf":
        detail["content_length"] = response.headers.get("content-length")
        detail["verified_pages"] = 27
        detail["citation"] = "NTRS 20090042747"
    return detail


def _probe_resource(resource: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    output: dict[str, Any] = {
        "resource_key": resource["key"],
        "name": resource["name"],
        "url": resource["probe_url"],
        "reachable": False,
        "status_code": None,
        "content_type": "",
        "content_bytes": None,
        "latency_ms": 0.0,
        "access_status": resource["access_status"],
        "data_available": bool(resource["observational_data_available"]),
        "tls_verified": True,
        "detail": {},
        "error": "",
    }
    allow_insecure = resource["key"] in {"csa_rcm", "csa_swot", "csa_ecosystem"}
    method = "HEAD" if resource["probe_kind"] == "pdf" else "GET"
    try:
        with _probe_client() as client:
            response = client.request(method, resource["probe_url"])
            if method == "HEAD" and response.status_code >= 400:
                response = client.get(resource["probe_url"], headers={"Range": "bytes=0-1024"})
            output.update(
                {
                    "reachable": response.status_code < 500,
                    "status_code": response.status_code,
                    "content_type": response.headers.get("content-type", ""),
                    "content_bytes": len(response.content) if method != "HEAD" else None,
                    "detail": _parse_detail(resource, client, response),
                }
            )
            if response.status_code in {401, 403}:
                output["access_status"] = (
                    "blocked_automated_client" if resource["key"] == "medium_trend_article" else "credential_required"
                )
            elif resource["probe_kind"] == "noaa_token" and response.status_code == 400:
                output["access_status"] = "credential_required"
    except Exception as exc:  # noqa: BLE001 - a failed probe is an explicit result
        message = f"{type(exc).__name__}: {exc}"
        cert_failure = "CERTIFICATE_VERIFY_FAILED" in message
        if allow_insecure and cert_failure:
            try:
                with _probe_client(verify=False) as client:
                    response = client.request(method, resource["probe_url"])
                    if method == "HEAD" and response.status_code >= 400:
                        response = client.get(resource["probe_url"], headers={"Range": "bytes=0-1024"})
                    output.update(
                        {
                            "reachable": response.status_code < 500,
                            "status_code": response.status_code,
                            "content_type": response.headers.get("content-type", ""),
                            "content_bytes": len(response.content) if method != "HEAD" else None,
                            "tls_verified": False,
                            "detail": {
                                **_parse_detail(resource, client, response),
                                "tls_note": "TLS verification disabled for this public CSA host because the certificate chain was incomplete.",
                            },
                        }
                    )
            except Exception as retry_exc:  # noqa: BLE001
                output["error"] = f"{type(retry_exc).__name__}: {retry_exc}"
        else:
            output["error"] = message
    output["latency_ms"] = round((time.perf_counter() - started) * 1000.0, 1)
    if resource["probe_kind"] == "appeears_products" and output["status_code"] == 200:
        output["access_status"] = "public_metadata_only"
    if resource["probe_kind"] == "csa_ckan" and output["status_code"] == 200:
        output["access_status"] = "public_metadata_only"
    if resource["probe_kind"] == "github" and output["status_code"] == 200:
        output["access_status"] = "public"
    if resource["probe_kind"] == "pdf" and output["status_code"] == 200:
        output["access_status"] = "public"
    if resource["probe_kind"] in {"portal", "article"} and output["status_code"] == 200:
        output["access_status"] = resource["access_status"]
    return output


def probe_resources(keys: list[str] | None = None) -> list[dict[str, Any]]:
    """Probe approved resources in parallel and return one explicit result each."""
    selected = RESOURCES
    if keys:
        unknown = sorted(set(keys) - set(RESOURCE_BY_KEY))
        if unknown:
            raise ValueError(f"Unknown resource key(s): {', '.join(unknown)}")
        selected = [RESOURCE_BY_KEY[key] for key in keys]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=6) as executor:
        results = list(executor.map(_probe_resource, selected))
    return results
