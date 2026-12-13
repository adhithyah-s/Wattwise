"""Offline, disposable 28-day trial and field-coverage check with synthetic data."""
from contextlib import closing
from datetime import timedelta
import json
import math
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import live, main, prospective as trial, report_store, storage, weather_model
from backend.app.account_model import HORIZON, STEP
from scripts.benchmark_impact import setup
from scripts.impact_sample import END, fixture

HOUR = timedelta(hours=1)
OWNER = "LOAD@EXAMPLE.ORG"
ROOM = "R001"
URL = "/api/impact/trials"


def archive(db, start, count):
    for index in range(count):
        retrieved = start+HOUR*index
        hour = retrieved.replace(minute=0)
        stamps = [hour+HOUR*j for j in range(25)]
        temperatures = [16+6*math.cos(2*math.pi*(t.hour-12)/24) for t in stamps]
        weather_model.capture(db, "synthetic", retrieved,
                              {"time":[t.timestamp() for t in stamps], "temperature_2m":temperatures})


def record(db, stamp, kw):
    db.execute("INSERT INTO campus_samples VALUES(?,?,?,?,?,?,?)", (OWNER, ROOM, stamp, kw, 0, stamp, stamp))


def exercise():
    if not __debug__:
        raise RuntimeError("Run this verification with Python assertions enabled.")
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, WATTWISE_HOSTED="0",
            WATTWISE_DB=str(Path(tmp)/"synthetic.db")), patch.object(live, "now", return_value=END) as clock, \
            patch.object(live, "location", return_value="synthetic"), \
            patch.object(live, "fetch_weather", side_effect=AssertionError("external access")), \
            closing(TestClient(main.app)) as api:
        os.environ.pop("WATTWISE_POSTGRES_DSN", None)
        with storage.transaction(True) as db:
            db.executescript(storage.SCHEMA)
            report_store.initialize(db)
            archive(db, END-10*trial.DAY, 240)
        body = setup(1, 8)
        del body["datasets"]["readings"]
        user = api.post("/api/auth/register", json=body).raise_for_status().json()
        api.headers["X-CSRF-Token"] = user["csrf"]
        with storage.transaction(True) as db:
            for row in fixture(1, 8)[2]["readings"]:
                record(db, row["interval_end"], float(row["kw"]))
        key = api.post(URL, json={"room":ROOM}).raise_for_status().json()["id"]
        for day in range(trial.DAYS+1):
            start = END + day*trial.DAY
            with storage.transaction(True) as db:
                archive(db, start, 25)
                for j in range(1, HORIZON+1):
                    stamp = (start+j*STEP).isoformat()
                    record(db, stamp, 2+.15*(day%4)+math.cos((j-43)*math.pi/48))
            for offset in (trial.DAY, trial.DAY+trial.GRACE):
                clock.return_value = start+offset
                while trial.run_one():
                    pass

        def coverage():
            response = api.get(URL+"/readiness", params={"room":ROOM}).raise_for_status().json()
            return {k:v for k,v in response.items() if k != "days"}

        def review():
            return api.get(URL+"/"+key).raise_for_status().json()

        complete = coverage()
        assert complete["paired_input_days"] == trial.DAYS and not complete["forecast_validated"]
        frozen = review()
        scores = frozen["results"]
        assert scores["weather_days"] == scores["peak_days"] == trial.DAYS and not scores["auto_promote"]
        assert all(len(x["actual"]) == HORIZON and x["state"] == "scored" for x in frozen["days"])
        # Demonstrate that deleting one synthetic input changes coverage but
        # cannot retroactively alter the forecasts or frozen observations.
        with storage.transaction(True) as db:
            db.execute("DELETE FROM campus_samples WHERE stamp=?", ((start+STEP).isoformat(),))
        gap = coverage()
        assert gap["paired_input_days"] == trial.DAYS-1 and review() == frozen
        return dict(synthetic=True, scored_slots=trial.DAYS*HORIZON, coverage=complete,
                    after_missing_slot=gap, frozen_review_unchanged=True, scores=scores)


if __name__ == "__main__":
    print(json.dumps(exercise(), indent=2))
