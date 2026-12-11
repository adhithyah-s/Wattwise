# Ingestion end-to-end test (11 Dec 2026)

Run against a fresh local server (`uvicorn backend.app.main:app`, empty database), logged in as the demo admin.

| Step | Result |
| --- | --- |
| `GET /api/data-quality` before | 0 measurements |
| `POST /api/ingest/readings` with `examples/readings_sample.csv` and the demo device key | `received 4, accepted 4, duplicates 0, quarantined 0` |
| Same POST again (resend) | `received 4, accepted 0, duplicates 4` (idempotent) |
| `GET /api/data-quality` after | 4 measurements for Computer Lab A, 0 gaps, 0 flatlines, 0 outliers |
| `GET /api/overview` before vs after | byte-identical |
| `GET /api/forecasting?room=lab-a` before vs after | byte-identical |

**Conclusion.** The endpoint authenticates the device, validates, deduplicates, quarantines and stores readings, and the Data quality tab reports on them. Ingested readings do **not** yet drive the dashboard, forecasts or planner. The honest claim is: "the endpoint validates and stores device data; the demo runs on simulated meters."
