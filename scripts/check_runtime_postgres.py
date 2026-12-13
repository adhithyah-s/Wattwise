"""Exercise the real ASGI application on a disposable loopback PostgreSQL cluster."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
import sqlite3
from urllib.parse import urlsplit, parse_qs
import json
import os
from pathlib import Path
import secrets
import tempfile
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import auth, forecast_jobs, live, main, postgres, prospective, report_store, storage
from scripts.benchmark_impact import setup, END
from scripts.rehearse_postgres import cluster, synthetic_source
from scripts.storage_roundtrip import fixture as populate, _snapshot


def copy_fixture(tmp):
    """Exercise the native runtime schema against the complete synthetic SQLite fixture."""
    synthetic_source(tmp)
    with closing(sqlite3.connect(tmp / "synthetic.sqlite3")) as src, src:
        src.row_factory = sqlite3.Row
        populate(src)
        main.oidc.initialize(src)
        src.execute("INSERT INTO oidc_sessions VALUES ('example','inert')")
        src.execute("INSERT INTO oidc_requests VALUES ('inert','test','test','test','test',0)")
        reference = _snapshot(src)
        tables = [r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        with storage.transaction(True) as db:
            target = {r[0] for r in db.execute("""SELECT table_name FROM information_schema.tables
                WHERE table_schema='ww_runtime' AND table_type='BASE TABLE' AND table_name<>'schema_version'""")}
            assert target == set(tables), "Schema inventory changed"
            total = 0
            for name in tables:
                columns = [r[1] for r in src.execute(f'PRAGMA table_info("{name}")')]
                target_columns = [r[0] for r in db.execute("""SELECT column_name FROM information_schema.columns
                    WHERE table_schema='ww_runtime' AND table_name=? AND column_name<>'rowid'
                    ORDER BY ordinal_position""", (name,))]
                assert columns == target_columns, name
                if name == "report_changes":
                    continue
                rows = [tuple(r) for r in src.execute(f'SELECT * FROM "{name}" ORDER BY rowid')]
                args = ",".join("?" for _ in columns)
                db.executemany(f'INSERT INTO "{name}" ({",".join(columns)}) VALUES ({args})', rows)
            # The source can predate generation tracking. Restore the checkpoint
            # after bulk writes have fired the native invalidation triggers.
            db.execute("DELETE FROM report_changes")
            db.executemany("INSERT INTO report_changes VALUES(?,?)",
                           [tuple(r) for r in src.execute("SELECT * FROM report_changes")])
            for name in tables:
                query = f'SELECT * FROM "{name}"'
                original = sorted(map(tuple, src.execute(query)), key=repr)
                assert original == sorted(map(tuple, db.execute(query)), key=repr), name
                total += len(original)
            assert _snapshot(db) == reference
    return dict(tables=len(tables), rows=total, snapshot=reference)


def sign_in_check(public_id):
    from backend.app import oidc
    provider = oidc.Provider(issuer="https://demo.test", authorization_endpoint="https://demo.test/auth",
                             token_endpoint="https://demo.test/token", jwks_uri="https://demo.test/keys",
                             client_id="private-test", redirect_uri="https://app.test"+oidc.CALLBACK,
                             accounts={"approved":public_id})
    with closing(TestClient(main.app, base_url="https://app.test", follow_redirects=False)) as sso, \
            patch.object(oidc, "provider", return_value=provider), patch.object(oidc, "exchange", return_value="approved"):
        start = sso.get(oidc.PREFIX+"/start")
        state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
        assert sso.get(oidc.CALLBACK, params=dict(state=state, code="test")).status_code == 303
        assert sso.get("/api/auth/session").raise_for_status().json()["campus_id"] == "B@EXAMPLE.ORG"
        sso.post("/api/auth/logout").raise_for_status()
        with storage.transaction() as db:
            assert not db.execute("SELECT 1 FROM oidc_sessions").fetchone()


def run_checks(api, other):
    def register(client, email):
        body = dict(setup(2, 8), email=email)
        response = client.post("/api/auth/register", json=body).raise_for_status().json()
        client.headers["X-CSRF-Token"] = response["csrf"]

    register(api, "a@example.org")
    register(other, "b@example.org")
    owner = "A@EXAMPLE.ORG"
    assert api.get("/api/account/workspace").raise_for_status().json()["revision"] == 1
    base = "/api/impact/memberships"
    ref = other.post(base+"/identity").raise_for_status().json()
    sign_in_check(ref["public_id"])
    grant = api.post(base, json={**ref, "role":"summary"}).raise_for_status().json()["id"]
    other.get(base+"/"+grant+"/report").raise_for_status()
    api.delete(base+"/"+grant).raise_for_status()
    assert other.get(base+"/"+grant+"/report").status_code == 404
    trial = api.post("/api/impact/trials", json={"room":"R001"}).raise_for_status().json()["id"]
    api.post("/api/account/recovery").raise_for_status()
    live.connect(owner, "R001")
    device = live.connect(owner, "R001")["key"]
    live.manual(owner, "R002", 3, 0.5)
    live.manual(owner, "R002", 1, 0.8)
    with storage.transaction() as db:
        before = report_store.version(db, owner)

    def record(n):
        stamp = END - timedelta(minutes=15*n)
        live.receive(device, live.Sample(interval_end=stamp, kw=2.5+n/100, occupants=2))

    count = 28 * 96
    start = perf_counter()
    with ThreadPoolExecutor(8) as threads:
        list(threads.map(record, range(count)))
    elapsed = perf_counter()-start
    with storage.transaction() as db:
        assert report_store.version(db, owner) == (1, before[1]+count)
        assert db.execute("SELECT count(*) FROM campus_samples WHERE owner=?", (owner,)).fetchone()[0] == count
    readiness = api.get("/api/impact/trials/readiness?room=R001").raise_for_status().json()
    assert readiness["meter_days"] == 0 and readiness["paired_input_days"] == 0
    url = "/api/impact?format=json&end="+str(END.date())
    report = api.get(url).raise_for_status().json()
    assert api.get(url).raise_for_status().json()["snapshot"] == report["snapshot"]
    job = forecast_jobs.submit(owner)
    assert forecast_jobs.run_one() and forecast_jobs.lookup(owner, job["id"])["status"] == "ready"
    live.manual(owner, "R002", 0, 0.2)
    assert forecast_jobs.submit(owner)["id"] != job["id"]

    def revise(_):
        with storage.transaction(True) as db:
            return db.execute("UPDATE analyst_accounts SET revision=2 WHERE campus_id=? AND revision=1",
                              (owner,)).rowcount

    with ThreadPoolExecutor(8) as threads:
        assert sum(threads.map(revise, range(8))) == 1
    assert all(d["reason"] == "setup_changed" for d in prospective.review(owner, trial)["days"])
    try:
        with storage.transaction(True) as db:
            db.execute("UPDATE analyst_accounts SET revision=3")
            raise InterruptedError
    except InterruptedError:
        pass
    with storage.transaction() as db:
        assert report_store.version(db, owner)[0] == 2
        assert db.execute("SELECT count(*) FROM report_copies").fetchone()[0] > 0
    api.post("/api/account/delete", json={"email":owner}).raise_for_status()
    with storage.transaction() as db:
        for table in ("room_trials", "trial_days", "forecast_jobs", "report_copies", "campus_samples"):
            assert not db.execute(f"SELECT 1 FROM {table}").fetchone(), table
    assert api.get("/api/auth/session").status_code == 401
    other.get("/api/account/workspace").raise_for_status()
    fixture = dict(campus_id="LOCAL", name="Synthetic", role=auth.ADMIN_ROLE,
                   password_hash=auth.hash_password("test-only"))
    with patch.object(auth, "admins", return_value={"LOCAL":fixture}):
        login = api.post("/api/auth/login", json={"campus_id":"LOCAL","password":"test-only"})
        api.headers["X-CSRF-Token"] = login.raise_for_status().json()["csrf"]
        for path in ("overview", "forecasting", "actions", "optimization", "data-quality"):
            api.get("/api/"+path).raise_for_status()
        result = api.get("/api/overview").json()
        api.post("/api/simulation/advance", json={k:result[k] for k in ("run", "clock")}).raise_for_status()
        api.post("/api/auth/logout").raise_for_status()
    return {"samples":count, "oidc":True, "seconds":round(elapsed,3), "writers":8, "revisions_committed":1,
            "snapshot":report["snapshot"], "rollback":True, "deletion":True, "demo":True}


def main_check():
    if not __debug__:
        raise RuntimeError("Run checks without Python optimization.")
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ):
        for key in list(os.environ):
            if key.startswith(("PG", "WATTWISE_")):
                del os.environ[key]
        with cluster(Path(tmp)) as (run, query):
            port = int(query("SELECT inet_server_port()").stdout)
            password = secrets.token_hex(32)
            query(f"CREATE ROLE wattwise_app LOGIN PASSWORD '{password}'")
            query(Path(__file__).with_name("phase3_runtime_v1.sql").read_text(encoding="utf8"))
            assert query("SELECT has_schema_privilege('wattwise_app','ww_runtime','CREATE')").stdout.strip() == "f"
            os.environ["WATTWISE_POSTGRES_DSN"] = (f"host=127.0.0.1 port={port} dbname=postgres "
                                                  f"user=wattwise_app password={password} sslmode=disable")
            try:
                with patch.object(live, "now", return_value=END), patch.object(main, "weather_worker"), \
                        patch.object(prospective, "worker"), patch.object(forecast_jobs, "worker"), \
                        patch.object(live, "fetch_weather", side_effect=AssertionError("external access")), \
                        TestClient(main.app) as api, closing(TestClient(main.app)) as other:
                    result = run_checks(api, other)
                with storage.transaction() as db:
                    assert db.execute("SELECT count(*) FROM analyst_accounts").fetchone()[0] == 1
                postgres.close()
                query("CREATE DATABASE ww_import")
                query(Path(__file__).with_name("phase3_runtime_v1.sql").read_text(encoding="utf8"), "ww_import")
                original = os.environ["WATTWISE_POSTGRES_DSN"]
                os.environ["WATTWISE_POSTGRES_DSN"] = original.replace("dbname=postgres", "dbname=ww_import")
                copied = copy_fixture(Path(tmp))
                postgres.close()
                run("pg_dump", "-Fc", "-f", "runtime.dump", "ww_import")
                query("CREATE DATABASE ww_restore")
                run("pg_restore", "--exit-on-error", "-d", "ww_restore", "runtime.dump")
                os.environ["WATTWISE_POSTGRES_DSN"] = original.replace("dbname=postgres", "dbname=ww_restore")
                with storage.transaction() as db:
                    assert _snapshot(db) == copied["snapshot"]
                print(json.dumps(dict(result, reconnect=True, copy=copied, restored=True), indent=2))
            finally:
                postgres.close()


if __name__ == "__main__":
    main_check()
