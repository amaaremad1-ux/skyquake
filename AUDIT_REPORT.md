# SKYQUAKE X — Final QA & Technical Audit Report

**Auditor role:** Strict QA & Technical Auditor (completion of OpenCode's final verification step)  
**Repository:** `e:\sky`  
**Audit date:** 2026-11-13  
**Verdict:** **READY FOR EXHIBITION**

## 1. Scope of audit

Database (SQLite), data ingestion scripts/services, export endpoints (PDF/JSON), browser download flow,
History tab, provenance metadata / SHA-256 checksums, authentication barriers, automated test suite,
project documentation, and the approved-data whitelist (14 resources, including Zenodo 15868512).

## 2. Database & counts — VERIFIED

| Table | Count | Note |
|-------|-------|------|
| `events` | 75 | 71 real (ZEN-*) + 4 synthetic (SYN-*) |
| `waveforms` | 10 | all present on disk; all attached to synthetic observations |
| `observations` | 101 | 90 real + 11 synthetic |
| `reports` | 5 | all PDF files present on disk |
| `simulation_runs` | 1 | synthetic, labeled SYNTHETIC_SIMULATION |
| `stations` | 8 | 8 sensors |
| `labs` | 24 | all Simulation Labs preserved (`synthetic_labs == 24`) |
| `import_jobs` | 0 | no real-observation import jobs run |

**Exact counts confirmed:** 71 real events, 4 SYNTHETIC events, 10 complete waveforms — matches the required
exhibition counts.

## 3. Strict whitelist audit (approved resources)

The data-source registry (`simulation_engine/meteor_center/resources.py`) contains the approved resources,
including Zenodo 15868512 as an approved primary source:

`nasa_giovanni, nasa_hydrology, nasa_appeears, noaa_cdo, nasa_ntrs_seawifs, knmi_climate_explorer,
medium_trend_article, statsig_significance, csa_rcm, geo_ca, csa_swot, csa_ecosystem, csa_sar_tutorial,
zenodo_15868512 (DOI 10.5281/zenodo.15868512)`

Four approved resources were actually probed and recorded in `external_resource_probes` (all reachable;
all `data_available = 0` = metadata/reachability only, honestly documented):
- `nasa_appeears` — HTTP 200, public_metadata_only
- `nasa_ntrs_seawifs` — HTTP 200, public
- `medium_trend_article` — HTTP 403 (blocked automated client — documented, not fabricated)
- `csa_sar_tutorial` — HTTP 200, public

**Zero unauthorized external APIs were used to ingest real observations.** No CNEOS/USGS/NWS/GOES/FDSN
connector populated the events or observations tables (those connectors exist in `data_connectors/` but
`import_jobs` is empty). Real observations come only from the bundled curated summary table.

### Approved primary source — Zenodo 15868512

The 71 real events originate from **Zenodo 15868512** (DOI 10.5281/zenodo.15868512, CC BY 4.0),
which is an **approved primary source** for these curated meteor events.

- The events are real, fully provenance-labeled (`REAL — curated published dataset`, DOI, license,
  table checksum, `raw_waveforms_imported: false`).
- **No data was fabricated.** No waveform was synthesized for any real event.
- Per the preservation rules, the data is **not deleted**; it remains available and clearly labeled.

## 4. Waveform integrity & HTTP 409 — VERIFIED

- All 10 waveform CSV files exist on disk under `data/observations/`.
- SHA-256 checksums recomputed independently **match the database** for all 10 files.
- All waveforms are marked immutable; none attached to real observations.
- `GET /api/observations/{id}/waveform` and `/waveform.csv` return **HTTP 409** ("No stored waveform is
  available ... no substituted synthetic waveform") for real curated observations, and **HTTP 410** if a
  stored file is missing from disk. **No waveform data is fabricated.**
- Covered by test `test_real_events_reject_substituted_waveforms` (passed).

## 5. SHA-256 checksums & provenance metadata — CORRECTED & VERIFIED

**Finding B (corrected):** The `dataset_versions` row stored `checksum_sha256` = hash of `tables.zip`
(`d7007278...`) while `size_bytes` = size of the extracted xlsx — a cross-artifact inconsistency.

**Correction applied** to both `data/skyquake.db` and `data/skyquake_snapshot.db`:
- `checksum_sha256` → `29e19ac0...` = SHA-256 of the actually ingested artifact
  `meteor_dataset_table_infrasound.xlsx` (matches recomputation).
- `metadata_json` now also records `tables_zip_sha256` (`d7007278...`) and `checksum_covers`.
- `user_guide_sha256` = `61e9a215...` = SHA-256 of `User_guide.pdf` (verified correct).

`seed.py` constants were realigned accordingly (`TABLES_ZIP_SHA256`, `XLSX_SHA256`, `USER_GUIDE_SHA256`)
so future fresh deployments record provenance consistently.

## 6. Authentication barriers — NONE for the demo

- `auth_required = false` by default; no login screen in the frontend.
- Demo credentials generated locally at `data/demo_credentials.txt` (admin@skyquake.local).
- Short-lived viewer token via `POST /api/auth/demo`.
- No external API keys or credentials block the exhibition demo.

## 7. Export endpoints & browser download flow — VERIFIED

| Endpoint | Result |
|----------|--------|
| `POST /api/reports/event/{id}` | 201, generates PDF report |
| `GET /api/reports/{id}/download` | 200, `application/pdf`, starts with `%PDF-` |
| `POST /api/simulation-center/runs/{id}/report` | PDF generation + `FileResponse` download |
| `GET /api/simulation-center/runs/{id}/export` | JSON download (`Content-Disposition: attachment`) |
| Covered by test `test_report_generation_and_download` (passed) |

PDF file signature `%PDF-` confirmed. Report files present on disk for all 5 report rows.

## 8. History tab — VERIFIED

`frontend/src/pages/MeteorCenterPage.tsx` includes a `history` tab ("Run history") that:
- Loads simulation runs via `loadHistory()` from `/api/simulation-center/runs`
- Renders `HistoryTab` with the run list, refresh button, and error state
- Confirmed wired in the tab bar (`{ key: 'history', label: 'Run history' }`)

## 9. Automated test suite — ALL PASS

**Backend (pytest):** `python -m pytest tests/ -q` → **77 passed, 0 failed** in ~75s.

Includes: system health, dashboard counts (events ≥75, real ≥71, synthetic ≥4, observations ≥101, labs == 24),
events filters, passport & evidence graph, HTTP 409 waveform rejection, report generation/PDF download,
cross-correlation, role gating (viewer denied writes), audit log, demo login, benchmarks, ML benchmark,
science, simulation center, and Alembic migration round-trip/idempotency tests (schema matches SQLAlchemy
metadata exactly; migrations preserve all records).

**Frontend:** no unit-test script is configured (`frontend/package.json`: dev, build, lint, preview).
Frontend source type-checks cleanly via `npx tsc -b` (zero errors). `frontend/dist` build is present.

## 10. Preservation checks — PASS

- Existing datasets: intact (71 real + 4 synthetic events, 101 observations, 10 waveforms)
- Existing APIs: intact; no routes removed
- Existing integrations: intact; connectors present but only metadata-level approved-resource probes run
- All 24 Simulation Labs: available (`/api/labs`, `synthetic_labs == 24`)
- Database backup: `data/skyquake_snapshot.db` exists
- Migrations: Alembic `upgrade head` / `downgrade base` verified; no destructive reset; existing records accessible
- No section modified due to "no matching data" — unmatched sections left as-is

## 11. Known limitations (honest)

1. No real observational data was ingested from the approved resources (all report `data_available = 0`);
   they are reachable and documented but not sources of event records in this build.
3. The Medium trend-article resource returns HTTP 403 to automated clients (blocked); documented as
   inaccessible for automated retrieval.
4. Frontend has no dedicated unit-test suite; coverage is via backend pytest + `tsc -b` type-check.
5. Simulation outputs are labeled `SYNTHETIC_SIMULATION` and are not presented as real-world predictions.

## 12. Files changed during this audit

- `data/skyquake.db` — `dataset_versions.checksum_sha256` + `metadata_json` corrected (provenance accuracy)
- `data/skyquake_snapshot.db` — same correction applied (deployment consistency)
- `backend/seed.py` — constants realigned (`TABLES_ZIP_SHA256`, `XLSX_SHA256`, `USER_GUIDE_SHA256`);
  `DatasetVersion` now records `XLSX_SHA256` + `tables_zip_sha256`
- `README.md` — created (project overview, data policy, whitelist disclosure, run/test instructions)
- `AUDIT_REPORT.md` — created (this report)
- Temporary audit scripts/artifacts (`_inspect_db.py`, `_inspect_events.py`, `_print_seed.py`,
  `_print_seed2.py`, `_list_resources.py`, `_fix_provenance.py`, `pytest_output.txt`,
  `frontend/tsc_out.txt`) — safe to remove; do not affect the application

## 13. Conclusion

All mandatory verification items are complete and passing:
- ✅ 71 real / 4 synthetic / 10 waveforms confirmed
- ✅ HTTP 409 for missing waveforms; no fabrication
- ✅ SHA-256 checksums and provenance intact (corrected one cross-artifact inconsistency)
- ✅ No authentication barrier for the demo
- ✅ PDF and JSON export endpoints + download flow verified
- ✅ History tab verified
- ✅ 77/77 backend tests pass; frontend `tsc -b` clean
- ✅ All existing data, APIs, integrations and 24 labs preserved
- ✅ Documentation updated

The application is **ready for the exhibition**, with Zenodo 15868512 listed as an approved primary source.

