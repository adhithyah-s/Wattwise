"""Stream the real UNICON meter readings into a running WattWise server, one 15-minute interval at a time.

The last `--count` readings up to the same weekday and time of day as now are re-stamped onto today's clock and sent to
POST /api/ingest/real-meter, so the dashboard's real-meter forecast, waste flag and plan update from ingested data.

    python -m scripts.replay_real_meter --url http://127.0.0.1:8765 --campus-id BMSIT-DEMO-ADMIN-01 --speed 60

--speed 60 sends one interval every 15 seconds; --speed 0 sends them all at once.
The password is read from the WATTWISE_PASSWORD environment variable or prompted.
"""
import argparse
import getpass
import os
import time
from datetime import datetime, timedelta

import httpx

from backend.app import real_meter
from backend.app.simulator import IST


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--campus-id", default="BMSIT-DEMO-ADMIN-01")
    parser.add_argument("--speed", type=float, default=60.0)
    parser.add_argument("--count", type=int, default=96)
    args = parser.parse_args()
    password = os.getenv("WATTWISE_PASSWORD") or getpass.getpass("Password: ")
    client = httpx.Client(base_url=args.url, timeout=30)
    login = client.post("/api/auth/login", json={"campus_id": args.campus_id, "password": password})
    login.raise_for_status()
    headers = {"X-CSRF-Token": login.json()["csrf"]}
    now = datetime.now(IST).replace(second=0, microsecond=0)
    now -= timedelta(minutes=now.minute % 15)
    rows = real_meter.raw()
    # Pick the real reading with the same weekday and time of day as now, then send the day before it, interval by interval.
    end = max(i for i, (t, _) in enumerate(rows) if t.weekday() == now.weekday() and (t.hour, t.minute) == (now.hour, now.minute))
    for k, (_, kw) in enumerate(rows[max(0, end - args.count + 1):end + 1]):
        stamp = now - timedelta(minutes=15) * (min(args.count, end + 1) - 1 - k)
        r = client.post("/api/ingest/real-meter", headers=headers, json={"readings": [{"interval_end": stamp.isoformat(), "kw": kw}]})
        print(stamp.isoformat(), f"{kw:.1f} kW", r.status_code, r.json())
        time.sleep(900 / args.speed if args.speed > 0 else 0)

if __name__ == "__main__":
    main()
