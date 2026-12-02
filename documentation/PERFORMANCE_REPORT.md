# SKYQUAKE X — Performance Report

> Performance measurements and optimization status for SKYQUAKE X.

---

## 1. Backend Performance

### 1.1 Server Metrics

| Metric | Value | Notes |
|---|---|---|
| Server | Uvicorn (async) | ASGI server |
| Database | SQLite (WAL) | Development default |
| Request metrics | In-process counter | `/api/system/performance` |
| Memory usage | Programmatic measurement | RSS tracked via psutil |

### 1.2 Endpoint Performance

| Endpoint | Typical Latency |
|---|---|
| `/api/system/health` | <1ms |
| `/api/stations?limit=2` | <10ms |
| `/api/events?limit=3` | <10ms |
| `/api/labs?limit=2` | <10ms |
| `/api/events?limit=300` | ~50-100ms |
| `/api/events/1/passport` | ~50-100ms |

Note: Actual latencies depend on server load, database size, and hardware.

---

## 2. Signal Processing Performance

| Operation | Complexity | Notes |
|---|---|---|
| `detrend_signal` | O(n) | Linear |
| `butter_filter` (filtfilt) | O(n log n) | FFT-based zero-phase |
| `fft_spectrum` | O(n log n) | FFT |
| `psd_welch` | O(n log n) | Welch with segments |
| `spectrogram` | O(n log n) | STFT |
| `cwt_ricker` | O(n * n_scales) | CWT |
| `cross_correlation` | O(n log n) | FFT-based |

---

## 3. Machine Learning Performance

| Metric | Value |
|---|---|
| Benchmark runtime (240 events) | ~2-10 seconds (single-threaded) |
| Model training (LR, RF, GBDT) | ~1-5 seconds |
| Cache | In-process benchmark cache (exact config key) |
| Model comparison | All 7 modality combinations reported with 4 models |

---

## 4. Frontend Performance

### 4.1 Build Performance

| Metric | Value |
|---|---|
| Vite build | ~1.5 seconds |
| Bundle size | ~2.8 MB (JS), 162 KB (CSS) |
| Code splitting | Not yet optimized (large deps like Three.js) |

### 4.2 Runtime Performance

| Feature | Status |
|---|---|
| MapLibre 2D map | Optimized with GeoJSON filtering |
| Three.js 3D globe | Verified rendering (self-contained, no external tiles) |
| Recharts | Virtualized tables available |
| Web Workers | Planned for heavy computation |
| Virtualized tables | Planned for large datasets |

---

## 5. Memory Optimization

| Technique | Status |
|---|---|
| Lazy-loaded routes | ✅ Implemented |
| Web Workers | ⚠️ Planned for simulation computation |
| Virtualized tables | ⚠️ Planned for large datasets |
| Typed arrays | ✅ In use (NumPy) |
| Progress loading | ✅ Implemented |

---

## 6. Performance Monitoring

The backend exposes `/api/system/performance` which reports:
- Process RSS (memory)
- CPU utilization
- Request count and errors
- P50/P95 latency
- Top paths

---

## 7. Optimization Recommendations

1. **Frontend:** Enable code splitting for heavy libraries (Three.js, MapLibre).
2. **Frontend:** Implement Web Workers for lab computations.
3. **Frontend:** Add virtualized tables for large datasets.
4. **Backend:** Use PostgreSQL for production deployments.
5. **Backend:** Add request/response caching for repeated lab runs.
6. **General:** Profile the scientific engine with profiler tooling.

---

## 8. Known Performance Issues

| Issue | Severity |
|---|---|
| Frontend chunk size >500 KB | Low (code splitting available) |
| No production CI performance benchmarks | Medium |
| Web Workers not used for lab processing | Low |
| No request queue/limiting at API level | Low |

---

## 9. Future Performance Goals

- Target 60 Hz UI for interactive controls.
- Measure actual FPS on 240Hz displays.
- Implement background computation for lab runs.
- Add frame-time monitoring for 3D Earth.
- Track dropped frames and simulation latency.
