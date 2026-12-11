"""Measure training, forecasting and API latency at 100 and 1,000 rooms. Writes docs/BENCHMARK.md.

Run: python -m scripts.benchmark   (from the project folder)
Synthetic rooms are clones of the 7 room templates with their own seeded noise.
"""
import os
import platform
import statistics
import tempfile
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np

from backend.app import forecasting
from backend.app.simulator import ROOMS

ROOT = Path(__file__).resolve().parents[1]


def room_matrix(n_rooms):
    templates = list(ROOMS.values())
    base = {r["id"]: forecasting.dataset(r) for r in templates}
    rng = np.random.default_rng(42)
    for i in range(n_rooms):
        x, y, _, _ = base[templates[i % len(templates)]["id"]]
        x = np.asarray(x, float)
        yield x, np.asarray(y, float) + rng.normal(0, 0.05, len(y))


def time_training(n_rooms):
    start = time.perf_counter()
    models = []
    for x, y in room_matrix(n_rooms):
        cut = len(y) - 7 * 96
        models.append(lgb.train(forecasting.PARAMS, lgb.Dataset(x[:cut], label=y[:cut]), num_boost_round=forecasting.ROUNDS))
    return time.perf_counter() - start, models


def time_forecast(models, n_rooms):
    x96 = [np.asarray(forecasting.dataset(r)[0][-96:], float) for r in ROOMS.values()]
    start = time.perf_counter()
    for i in range(n_rooms):
        models[i % len(models)].predict(x96[i % len(x96)], num_threads=1)
    return time.perf_counter() - start


def api_latency(samples=40):
    os.environ["WATTWISE_DB"] = str(Path(tempfile.mkdtemp()) / "bench.db")
    from fastapi.testclient import TestClient
    from backend.app.main import app
    out = {}
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"})
        for path in ("/api/overview", "/api/forecasting?room=lab-a", "/api/optimization", "/api/college/timetable"):
            c.get(path)
            times = []
            for _ in range(samples):
                t = time.perf_counter()
                c.get(path)
                times.append((time.perf_counter() - t) * 1000)
            out[path] = (statistics.median(times), sorted(times)[int(0.95 * len(times)) - 1])
    return out


def main():
    lines = ["# Benchmark", "", f"Measured by `python -m scripts.benchmark` on {platform.platform()}, "
             f"Python {platform.python_version()}, single thread. Synthetic rooms are clones of the 7 templates.", ""]
    t100, models = time_training(100)
    lines += ["| Task | Rooms | Time |", "| --- | ---: | ---: |", f"| Train LightGBM (5 weeks, 15-min) | 100 | {t100:.1f} s |"]
    for n in (100, 1000):
        lines.append(f"| Forecast next 96 intervals | {n} | {time_forecast(models, n) * 1000:.0f} ms |")
    t1000, _ = time_training(1000)
    lines.append(f"| Train LightGBM (5 weeks, 15-min) | 1000 | {t1000:.1f} s |")
    lines += ["", "| Endpoint (7 rooms) | Median | p95 |", "| --- | ---: | ---: |"]
    for path, (med, p95) in api_latency().items():
        lines.append(f"| `GET {path}` | {med:.0f} ms | {p95:.0f} ms |")
    lines += ["", "Scaling path: training is per room and embarrassingly parallel (worker queue); forecasts are cached per issue time; "
              "readings move to a partitioned time-series table (PostgreSQL/TimescaleDB) keyed by room and interval; the API is stateless apart from the session table."]
    out = ROOT / "docs" / "BENCHMARK.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
