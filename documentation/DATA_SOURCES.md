# SKYQUAKE X — Data Sources and Integrations

> Verified external data sources for real scientific data integration.

## 1. Integration Principles

- Every integration verifies official documentation.
- Verify actual API availability before claiming support.
- Verify data format and terms of use.
- Store source metadata and preserve provenance.
- Handle missing data and rate limits gracefully.
- Never silently replace failed real-data requests with synthetic observations.

## 2. Documented External Sources

| Source | URL | Data Type | Licensing | Status |
| NASA CNEOS Fireball | https://ssd-api.jpl.nasa.gov/fireball.api | Fireball event catalog | NASA public | Implemented (live preview verified 2026-11-12) |
| USGS FDSN Event | https://earthquake.usgs.gov/fdsnws/event/1/query | Earthquake catalog | USGS public | Implemented |
| EarthScope FDSN station | https://service.earthscope.org/fdsnws/station/1/query | Seismic station metadata | EarthScope open | Implemented (ANMO/ELFO metadata imported 2026-11-09) |
| GEOFON FDSN station | https://geofon.gfz.de/fdsnws/station/1/query | Seismic station metadata | GFZ open | Implemented (same connector) |
| GOES GLM | https://www.ncei.noaa.gov/data/geostationary-lightning-mapper/access/ | Lightning/GLM products | NOAA public | Metadata registered; formal connector pending |
| ORFEUS/EIDA | https://www.orfeus-eida.eu/ | Seismic waveform data | Various | Not yet implemented |
| Zenodo 15868512 | https://doi.org/10.5281/zenodo.15868512 | Meteor event summary table | CC BY 4.0 | Implemented (bundled, checksum-verified) |
| NOAA NWS | https://api.weather.gov | Weather forecast data | NOAA public | Partial (metadata sources) |

## 3. NASA CNEOS Fireball API

### Capabilities
- Global fireball detections from space-based sensors.
- Event metadata: date, location, altitude, velocity, energy.
- Does NOT provide raw waveforms.

### Implementation
- Connector: data_connectors/nasa_cneos.py.
- Fetches records with date range, limit, ordering.
- Converts to SKYQUAKE observation records with provenance.
- License: NASA/JPL public data.

### Constraints
- API rate limiting (429 handling).
- Returns catalog metadata only; no waveform download.

## 4. USGS Earthquake Catalog

### Capabilities
- Global earthquake catalog from USGS FDSN.
- Event metadata: time, location, magnitude, depth.
- GeoJSON format.

### Implementation
- Connector: data_connectors/usgs.py.
- Fetches events with date range, minimum magnitude.
- Converts to SKYQUAKE event records.
- License: USGS public data.

### Constraints
- No raw waveform data from this endpoint.

## 5. Zenodo Record 15868512

### Capabilities
- Curated meteor event summary table (Silber et al. 2025).
- Event coordinates, altitudes, modality information.

### Implementation
- Dataset: datasets/zenodo_15868512/.
- Imported as real (non-synthetic) events.
- Checksum verification: SHA-256 for data integrity.
- License: CC BY 4.0.

### Constraints
- Only summary-table fields are imported; raw waveforms are not bundled.

## 6. GOES GLM

### Capabilities
- Geostationary Lightning Mapper data.
- Flash extent and optical transient products.

### Current Status
- Not yet implemented as a formal connector.
- Metadata sources are configured; formal integration pending.

## 7. ORFEUS/EIDA

### Capabilities
- European seismic data network service.
- Station metadata and waveform data.

### Current Status
- Not yet implemented as a formal connector.
- FDSN station metadata connector partially developed.

## 8. Data Integrity Verification

Every imported dataset is verified:
- SHA-256 checksums for data files.
- Row count verification.
- Schema validation against expected fields.
- Provenance metadata stored with each record.

## 9. Provenance Tracking

Every dataset has a provenance ledger entry containing:
- Source name and URL
- License
- Checksum
- Import date
- Row count
- Raw archive download status
- 'Real' or 'Synthetic' label

## 10. Rate Limits and Error Handling

| Error | Handling |
| 429 (Rate Limited) | Return status 'rate_limited', no records imported |
| 404/500 (HTTP Error) | Return status 'error', no records imported |
| Invalid Response | Validate JSON structure, return 'invalid_response' |
| No Records | Return 'ok' with zero records and warning |

All integrations return structured results with status, records, warnings, and metadata.
