"""Local HTTP summary timings with synthetic data, without importing any live campus."""
import csv
import io
import json
import math
import os
from pathlib import Path
import platform
import statistics
import tempfile
import time
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.app import accounts, live, storage
from backend.app.main import app
from scripts.impact_sample import fixture, END


def setup(size, days):
    body, _, tables, *_ = fixture(size, days)
    body["datasets"] = {}
    for k, rows in tables.items():
        stream = io.StringIO()
        fields = accounts.DATASETS[k].replace("?", "").split(",")
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        body["datasets"][k] = stream.getvalue()
    body.update(name="Synthetic", email="load@example.org", password="temporary-only")
    return body


def peak_memory():
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD), ("peak", ctypes.c_size_t),
                        ("other", ctypes.c_size_t * 7)]
        counters = Counters()
        if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(counters), ctypes.sizeof(counters)):
            return round(counters.peak / 1024**2, 1)
    return None


def trial(size, days, reps=30):
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, WATTWISE_HOSTED="0",
            WATTWISE_DB=str(Path(tmp) / "synthetic.db")), patch.object(live, "now", return_value=END):
        with storage.transaction(True) as db:
            db.executescript(storage.SCHEMA)
        client = TestClient(app)
        client.post("/api/auth/register", json=setup(size, days)).raise_for_status()
        path = f"/api/impact?format=json&end={END.date()}"
        samples = []
        for _ in range(reps + 1):
            t = time.perf_counter()
            response = client.get(path)
            samples.append(1000 * (time.perf_counter() - t))
            response.raise_for_status()
        warm = sorted(samples[1:])
        data = response.json()
        assert data["coverage"]["intervals"] == size * days * 96 - 3
        short = client.get("/api/impact?format=summary&snapshot=" + data["snapshot"]).raise_for_status()
        assert short.json()["usage"] == data["usage"] and short.json()["counts"]["rooms"] == size
        client.close()
        return dict(summary_bytes=len(short.content), rooms=size, days=days, readings=data["coverage"]["intervals"], bytes=len(response.content),
                    process_peak_mib=peak_memory(), first_ms=round(samples[0], 1), warm_n=reps, median_ms=round(statistics.median(warm), 1),
                    p95_ms=round(warm[math.ceil(.95 * reps) - 1], 1))


def weekly_pdf():
    """Use device rows for a full week without bypassing the setup CSV size limit."""
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, WATTWISE_HOSTED="0",
            WATTWISE_DB=str(Path(tmp) / "synthetic.db")), patch.object(live, "now", return_value=END):
        with storage.transaction(True) as db:
            db.executescript(storage.SCHEMA)
            live.initialize(db)
        body = setup(100, 7)
        data = body["datasets"].pop("readings")
        client = TestClient(app)
        client.post("/api/auth/register", json=body).raise_for_status()
        with storage.transaction(True) as db:
            db.executemany("INSERT INTO campus_samples VALUES (?,?,?,?,?,?,?)", (
                (body["email"].upper(), r["room"], r["interval_end"], r["kw"], r["occupants"],
                 r["interval_end"], r["interval_end"]) for r in csv.DictReader(io.StringIO(data))))
        path = "/api/impact?end=" + str(END.date())
        t = time.perf_counter()
        pdf = client.get(path + "&format=pdf").raise_for_status().content
        elapsed = time.perf_counter() - t
        report = client.get(path + "&format=json").raise_for_status().json()
        assert pdf.startswith(b"%PDF") and report["coverage"]["intervals"] == 67197
        client.close()
        return dict(seconds=round(elapsed, 3), bytes=len(pdf), rooms=100, days=7,
                    readings=report["coverage"]["intervals"], peak_mib=peak_memory())


if __name__ == "__main__":
    print(platform.platform(), platform.processor(), os.cpu_count(), platform.python_version(), flush=True)
    for size in [10, 100]:
        for days in [2, 4]:
            print(json.dumps(trial(size, days)), flush=True)
    print(json.dumps(weekly_pdf()), flush=True)
