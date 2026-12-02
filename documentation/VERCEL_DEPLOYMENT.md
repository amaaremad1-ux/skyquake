# SKYQUAKE X — Vercel Deployment

> Production deployment of the full application (React SPA + FastAPI backend) as a single Vercel project.

## 1. Live deployment

| Item | Value |
| --- | --- |
| Production URL | https://skyquake-x.vercel.app |
| Deployment ID | `dpl_X8MWfGMbrXB44NujsMusL2HxVZUm` |
| Deployment URL | https://skyquake-85tfn0t5p-asnmmh.vercel.app |
| Vercel project | `asnmmh/skyquake-x` |
| Framework preset | FastAPI (Python 3.12) |
| Build command | `npm ci --prefix frontend && npm run build --prefix frontend` |
| Function bundle | 428.5 MB uncompressed (limit 500 MB for Python) |
| Status | READY, production |

## 2. Architecture on Vercel

The project is deployed as **one FastAPI function** (`app.py` entrypoint). Vercel routes
every request to it:

- `/api/*` — the real FastAPI backend (109 operations, 27 tables).
- `/assets/*` — the compiled Vite bundle (`frontend/dist`).
- `/`, `/events`, `/benchmarks`, ... — SPA routes served by the backend's
  existing SPA fallback, so hard refreshes never 404.

`vercel.json`:

```json
{
  "buildCommand": "npm ci --prefix frontend && npm run build --prefix frontend",
  "functions": { "app.py": { "maxDuration": 300 } }
}
```

`.vercelignore` keeps local-only content (`.venv`, `node_modules`, tests, docs,
workspace database, demo credentials, local secret) out of the upload.

## 3. Runtime data (important limitation)

Vercel's function filesystem is read-only except `/tmp`. `app.py` therefore:

1. Copies the bundled `data/skyquake_snapshot.db` to `/tmp/skyquake/` at cold start.
2. Rewrites the legacy absolute paths stored in `waveforms.file_path` and
   `reports.file_path` (the development snapshot was created on Windows) to the
   writable runtime directory.
3. Copies the bundled waveform CSVs and report PDFs to `/tmp/skyquake/`.
4. Points `DATA_DIR` and `DATABASE_URL` at `/tmp/skyquake/` before importing the app.

**This makes the deployment fully functional but not permanently persistent:**

- Writes (laboratory runs, generated reports, workflow runs, annotations) are
  stored in the instance's `/tmp` and survive while that instance is warm.
- A cold start or a new deployment resets data to the bundled snapshot.
- Concurrent instances do not share state. A report generated on one instance
  may be missing on another.
- Durable multi-instance operation requires an external PostgreSQL database and
  object storage for report PDFs. The codebase already supports PostgreSQL
  (`DATABASE_URL`), but the PDF artifacts still use the local data directory.

Do not describe this deployment as a durable multi-user service.

## 4. Environment variables

No environment variables are required. The app sets, at runtime:

- `DATA_DIR=/tmp/skyquake`
- `DATABASE_URL=sqlite:////tmp/skyquake/skyquake.db`
- `ENVIRONMENT=production`
- `MPLCONFIGDIR=/tmp/matplotlib`

Optional:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Stable signing key for tokens (bypass mode does not need it) |
| `AUTH_REQUIRED=true` | Re-enable the login screen |
| `CORS_ORIGINS` | Extra origins, comma separated |
| `SKYQUAKE_RUNTIME_DATA_DIR` | Override the writable runtime directory |

Secrets must be added with `vercel env add` (or the dashboard), never committed.

## 5. Redeploying

```powershell
# Refresh the bundled database snapshot from the current development database
.\.venv\Scripts\python scripts\prepare_vercel_snapshot.py

# Build the SPA locally as a pre-flight check
npm run build --prefix frontend

# Deploy to production
npx vercel deploy --prod --yes --project skyquake-x
```

The snapshot script uses the SQLite online-backup API so WAL-mode writes are
included consistently.

## 6. Verification performed

Against https://skyquake-x.vercel.app:

- `GET /api/system/health` → 200 `{"status":"ok","database":"ok","environment":"production"}`
- `GET /api/auth/me` → `admin@skyquake.local`, role `administrator`, `auth_mode=bypass`
- `GET /api/events?limit=3` → 200, `total=75`
- `GET /api/observations/91/waveform` → 200 (2,000 samples; proves path remapping)
- `GET /api/reports` → 3 stored reports; `GET /api/reports/1/download` → PDF 200
- `POST /api/reports/platform` → 201; `DELETE /api/reports/4` → deleted
- `POST /api/labs/run` (`meteor-entry`) → 200, experiment stored, 153 ms
- `/`, `/events`, `/benchmarks`, `/earth`, `/map`, `/reports` → 200 HTML, SPA fallback works
- Browser: dashboard shows 75 events / 101 observations as Local Administrator,
  API connected, no console errors; 3D Earth and MapLibre canvases initialize.

### Meteor Center deployment (latest)

- `GET /api/simulation-center/config` → 200, 24 parameters, 7 presets
- `POST /api/simulation-center/run` (regional, seed 42) → 200 in 2.18 s;
  28.58 km / 59.0 s errors, 47.1 km 95% radius, 0.992 confidence
- `POST /runs/{id}/report` → `application/pdf`, 10,137 bytes, `%PDF-`
- `GET /runs/{id}/export` → 238,895 bytes; `DELETE /runs/{id}` → 200
- Browser at `/simulation`: WebGL globe, 7 parameter groups, 12 charts,
  signals/localization/resource tabs, live UI run completed in 2.0 s, no
  console errors; `/`, `/earth`, `/map`, `/labs` all render without errors
- Snapshot refreshed with 29 tables including `simulation_runs` and
  `external_resource_probes` (4 runs, 17 probe records)

## 7. Known issues

- Ephemeral storage as described in section 3.
- Function cold starts import SciPy/scikit-learn/ObsPy and can take several seconds.
- Static assets are served through the function (top-level middleware prevents
  CDN promotion of the `/assets` mount).
- Requests/responses are limited to 4.5 MB by Vercel; current payloads are far smaller.
