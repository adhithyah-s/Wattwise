# Benchmark

Measured by `python -m scripts.benchmark` on Linux-6.18.44-fc-v1523-x86_64-with-glibc2.39, Python 3.13.18, single thread. Synthetic rooms are clones of the 7 templates.

| Task | Rooms | Time |
| --- | ---: | ---: |
| Train LightGBM (5 weeks, 15-min) | 100 | 1.9 s |
| Forecast next 96 intervals | 100 | 14 ms |
| Forecast next 96 intervals | 1000 | 118 ms |
| Train LightGBM (5 weeks, 15-min) | 1000 | 12.6 s |

| Endpoint (7 rooms) | Median | p95 |
| --- | ---: | ---: |
| `GET /api/overview` | 21 ms | 30 ms |
| `GET /api/forecasting?room=lab-a` | 20 ms | 25 ms |
| `GET /api/optimization` | 5 ms | 6 ms |
| `GET /api/college/timetable` | 14 ms | 19 ms |

Scaling path: training is per room and embarrassingly parallel (worker queue); forecasts are cached per issue time; readings move to a partitioned time-series table (PostgreSQL/TimescaleDB) keyed by room and interval; the API is stateless apart from the session table.
