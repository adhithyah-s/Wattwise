"""Local, isolated ASGI workload for the packaged demo. Never targets a live URL."""
import argparse
import asyncio
from collections import Counter, defaultdict
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import secrets
import tempfile
from time import perf_counter
from unittest.mock import patch

import httpx

from backend.app import forecast_jobs, main, postgres, prospective, storage
from deployment.prepare import stage_demo_accounts
from scripts.rehearse_postgres import cluster


@contextmanager
def isolated(directory, engine):
    with patch.dict(os.environ):
        for key in list(os.environ):
            if key.startswith(("WATTWISE_", "PG")):
                del os.environ[key]
        stage_demo_accounts(directory)
        os.environ["WATTWISE_ADMINS_FILE"] = str(directory / "config/admins.json")
        if engine == "sqlite":
            os.environ["WATTWISE_DB"] = str(directory / "isolated.db")
            yield
            return
        with cluster(directory) as (_, query):
            port = int(query("SELECT inet_server_port()").stdout)
            password = secrets.token_hex(32)
            query(f"CREATE ROLE wattwise_app LOGIN PASSWORD '{password}'")
            query(Path(__file__).with_name("phase3_runtime_v1.sql").read_text(encoding="utf8"))
            os.environ["WATTWISE_POSTGRES_DSN"] = (f"host=127.0.0.1 port={port} dbname=postgres "
                                                  f"user=wattwise_app password={password} sslmode=disable")
            try:
                yield
            finally:
                postgres.close()


def stats(samples):
    times = sorted(t for _, t in samples)
    def pct(p):
        return round(times[math.ceil(len(times)*p)-1] * 1000, 1)
    return dict(count=len(times), p50_ms=pct(.5), p95_ms=pct(.95), max_ms=pct(1),
                status=dict(Counter(str(status) for status, _ in samples)))


async def exercise(users, rounds):
    samples = defaultdict(list)
    runs = set()
    failures = Counter()
    start = asyncio.Event()

    async def send(client, name, path, data=None):
        before = perf_counter()
        response = await client.request("GET" if data is None else "POST", "/api/" + path, json=data)
        samples[name].append((response.status_code, perf_counter()-before))
        response.raise_for_status()
        return response.json()

    async def visit(index):
        viewer = index % 2 == 1
        role, password = ("VIEWER", "WattWise-Viewer-2026") if viewer else ("ADMIN", "WattWise-Demo-2026")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app, raise_app_exceptions=False),
                                     base_url="https://isolated.invalid") as client:
            await start.wait()
            try:
                login = await send(client, "login", "auth/login",
                                   dict(campus_id=f"BMSIT-DEMO-{role}-01", password=password))
                client.headers["X-CSRF-Token"] = login["csrf"]
                overview = await send(client, "overview", "overview")
                run, clock = overview["run"], overview["clock"]
                if run in runs:
                    raise ValueError("duplicate simulation")
                runs.add(run)
                for _ in range(rounds):
                    await send(client, "optimization", "optimization")
                    if not viewer:
                        result = await send(client, "advance", "simulation/advance", dict(run=run, clock=clock))
                        if result["run"] != run or result["clock"] == clock:
                            raise ValueError("advance mismatch")
                        clock = result["clock"]
                    latest = await send(client, "overview", "overview")
                    if latest["run"] != run or latest["clock"] != clock:
                        raise ValueError("unexpected session state")
                await send(client, "logout", "auth/logout", {})
            except httpx.HTTPStatusError as exc:
                failures[str(exc.response.status_code)] += 1
            except (KeyError, ValueError) as exc:
                failures[str(exc)] += 1

    with patch.object(main, "weather_worker"), patch.object(prospective, "worker"), patch.object(forecast_jobs, "worker"):
        async with main.app.router.lifespan_context(main.app):
            tasks = [asyncio.create_task(visit(i)) for i in range(users)]
            await asyncio.sleep(0)
            begin = perf_counter()
            start.set()
            await asyncio.gather(*tasks)
            elapsed = perf_counter() - begin
            with storage.transaction() as db:
                remaining = db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    count = sum(map(len, samples.values()))
    return dict(users=users, rounds=rounds, duration_s=round(elapsed, 2), requests=count,
                requests_per_second=round(count/elapsed, 2), distinct_runs=len(runs),
                sessions_after_logout=remaining, failures=dict(failures),
                endpoints={k:stats(v) for k,v in samples.items()})


def main_check():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=["sqlite", "postgres"], default="sqlite")
    parser.add_argument("--users", type=int, default=32)
    parser.add_argument("--rounds", type=int, default=2)
    options = parser.parse_args()
    if not 1 <= options.users <= 200 or not 1 <= options.rounds <= 20:
        parser.error("Use 1–200 users and 1–20 rounds per user.")
    with tempfile.TemporaryDirectory() as folder, isolated(Path(folder), options.engine):
        data = asyncio.run(exercise(options.users, options.rounds))
        print(json.dumps(dict(engine=options.engine, scope="local in-process ASGI, synthetic data", **data), indent=2))
        return int(bool(data["failures"] or data["sessions_after_logout"] or data["distinct_runs"] != options.users))


if __name__ == "__main__":
    raise SystemExit(main_check())
