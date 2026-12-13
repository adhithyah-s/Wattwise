"""Run a synthetic transfer and restore on an isolated loopback PostgreSQL cluster.

No database URL, existing service or existing campus data is accepted. PostgreSQL
CLI tools must be on PATH. Run with python -m scripts.rehearse_postgres.
"""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import tempfile
from contextlib import closing, contextmanager
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from backend.app import accounts, auth, impact, live, rates, storage
from scripts.benchmark_impact import setup
from scripts.impact_sample import END, fixture
from scripts.storage_roundtrip import rehearse_all


@contextmanager
def cluster(tmp):
    data = tmp / "pg"
    password = tmp / "bootstrap.txt"
    password.write_text(secrets.token_urlsafe(32), encoding="ascii")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env.update(PGHOST="127.0.0.1", PGUSER="ww_rehearsal", PGDATABASE="postgres",
               PGPORT=str(port), PGCLIENTENCODING="UTF8", PGCONNECT_TIMEOUT="5",
               PGPASSWORD=password.read_text(encoding="ascii"))

    def run(*args, sql=None, check=True):
        proc = subprocess.run(args, env=env, text=True, encoding="utf-8", errors="replace",
                              input=sql, capture_output=True, timeout=80, cwd=tmp)
        if check and proc.returncode:
            note = (tmp / "postgres.log").read_text(errors="replace")[-700:] if (tmp / "postgres.log").exists() else ""
            raise RuntimeError(f"{args[0]} failed. {proc.stderr[-700:]} {note}")
        return proc

    def query(sql, database="postgres", check=True):
        return run("psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-d", database, sql=sql, check=check)

    run("initdb", "-D", str(data), "-U", "ww_rehearsal", "--pwfile", str(password),
        "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C")
    options = f"-h 127.0.0.1 -p {port} -c shared_buffers=16MB -c max_connections=15"
    try:
        # Windows children can inherit pg_ctl's pipe handles. Give the launcher
        # a regular file so Python can observe its exit while postgres runs.
        with (tmp / "launch.log").open("wb") as log:
            subprocess.run(["pg_ctl", "-D", str(data), "-l", str(tmp / "postgres.log"),
                            "-w", "-t", "30", "-o", options, "start"],
                           cwd=tmp, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, timeout=45, check=True)
        yield run, query
    finally:
        if (data / "postmaster.pid").exists():
            run("pg_ctl", "-D", str(data), "-w", "-m", "fast", "stop")


def synthetic_source(tmp):
    data = {table: [] for table in ("campuses", "rooms", "intervals", "rate_periods", "decisions")}
    reference = {}
    with closing(sqlite3.connect(tmp / "synthetic.sqlite3")) as db, db, patch.object(live, "now", return_value=END):
        db.row_factory = sqlite3.Row
        db.executescript(storage.SCHEMA)
        db.execute(auth.ACCOUNT_TABLE)
        db.execute(accounts.ACTION_TABLE)
        for i, owner in enumerate(("alpha", "beta")):
            body = setup(10, 4)
            body.update(tariff=8 + i, campus="Synthetic " + owner)
            parsed = accounts.validate_setup(accounts.Setup(**body))
            db.execute("INSERT INTO analyst_accounts VALUES(?,?,?,?,?,1)", (owner, "Test", "unused", owner, parsed))
            periods = [dict(effective=None, tariff=4, emissions=.2),
                       dict(effective=(END-timedelta(days=2)).isoformat(), tariff=8+i, emissions=.727)]
            rates.store(db, owner, 1, END, periods)
            for a in fixture(10, 4)[3]:
                db.execute("INSERT INTO campus_actions VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           (owner+a["id"],owner,a["room"],a["decided"],a["decision"],a["equipment"],a["kw_before"],
                            .2,a["until"],None,a["interval_end"]))
            settings, rev, tables, *_ = accounts._campus_data(db, owner)
            actions = accounts.account_actions(db, owner)
            rates_list = rates.read(db, owner)
            r = impact.calculate(settings, rev, tables, actions, [], END, end=END.date(), rate_history=rates_list)
            reference[owner] = [r["usage"]["kwh"], r["usage"]["inr"], r["usage"]["kg"], r["peak"]["kw"]]
            data["campuses"].append([owner, settings["campus"], settings["timezone"], rev])
            for room in tables["rooms"]:
                data["rooms"].append([owner, room["room"], room["name"], room["capacity"]])
            for row in tables["readings"]:
                data["intervals"].append([owner,row["room"],row["interval_end"],row["kw"],row["occupants"],row["source"]])
            for period in rates_list:
                data["rate_periods"].append([owner,period["effective"] or "-infinity",period["tariff"],period["emissions"]])
            for a in actions:
                data["decisions"].append([owner,a["id"],a["room"],a["decided"],a["decision"],a["interval_end"],
                                          a["kw_before"],a["until"]])
    return data, reference


def copy_sql(data):
    out = io.StringIO()
    out.write("BEGIN;\n")
    for table, rows in data.items():
        out.write(f"CREATE TEMP TABLE stage_{table} (LIKE wattwise.{table}) ON COMMIT DROP;\n")
        out.write(f"\\copy stage_{table} FROM STDIN WITH (FORMAT CSV)\n")
        csv.writer(out, lineterminator="\n").writerows(rows)
        out.write("\\.\n")
        out.write(f"INSERT INTO wattwise.{table} SELECT * FROM stage_{table} ON CONFLICT DO NOTHING;\n")
        # A replay may skip identical rows only. Different data with the same key aborts the transaction.
        out.write(f"""DO $$ BEGIN IF EXISTS (SELECT * FROM stage_{table} EXCEPT SELECT * FROM wattwise.{table})
                      THEN RAISE EXCEPTION 'Replay conflict in {table}'; END IF; END $$;\n""")
    return out.getvalue() + "COMMIT;\n"


TOTALS = """
WITH priced AS (
 SELECT i.campus,i.interval_end,i.kw,p.tariff,p.emissions
 FROM wattwise.intervals i CROSS JOIN LATERAL (
    SELECT tariff, emissions FROM wattwise.rate_periods p
    WHERE p.campus=i.campus AND p.effective<=i.interval_end - interval '15 minutes'
    ORDER BY effective DESC LIMIT 1
 ) p
), slots AS (
 SELECT campus,interval_end,sum(kw) AS load,count(kw) AS observed,
        sum(kw*tariff)/4 AS cost,sum(kw*emissions)/4 AS kg
 FROM priced GROUP BY campus,interval_end
)
SELECT campus,round(sum(load)/4,2),round(sum(cost),2),round(sum(kg),2),
       max(load) FILTER (WHERE observed=(SELECT count(*) FROM wattwise.rooms r WHERE r.campus=slots.campus))
FROM slots GROUP BY campus ORDER BY campus;
"""


def verify(query, data, reference, db="postgres"):
    checks = {}
    for name, rows in data.items():
        result = query(f"SELECT count(*) FROM wattwise.{name};", db).stdout
        assert int(result) == len(rows)
        checks[name] = len(rows)
    totals = {}
    for line in query(TOTALS, db).stdout.splitlines():
        key, *values = line.split("|")
        totals[key] = [float(Decimal(v)) for v in values]
    assert totals == reference, (totals, reference)
    for scope in ("alpha", "beta", ""):
        result = query(f"""BEGIN; SET LOCAL ROLE ww_reader; SET LOCAL wattwise.campus='{scope}';
                   SELECT DISTINCT campus FROM wattwise.intervals; ROLLBACK;""", db).stdout.strip()
        assert result == scope, result
    csv_data = query("""COPY (SELECT campus,room,to_char(interval_end AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS') || '+00:00',
                     kw,occupants,source FROM wattwise.intervals ORDER BY campus COLLATE "C",room COLLATE "C",interval_end)
                     TO STDOUT WITH (FORMAT CSV);""", db).stdout
    original = io.StringIO()
    csv.writer(original, lineterminator="\n").writerows(sorted(data["intervals"]))
    assert csv_data == original.getvalue(), "Interval values differ after round trip"
    return dict(rows=checks, totals=totals, sha256=hashlib.sha256(csv_data.encode()).hexdigest())


def rehearse():
    schema = Path(__file__).with_name("phase3_postgres.sql").read_text(encoding="utf8")
    with tempfile.TemporaryDirectory(prefix="ww_pg_trial_") as directory:
        tmp = Path(directory)
        data, reference = synthetic_source(tmp)
        with cluster(tmp) as (run, query):
            version = query("SHOW server_version;").stdout.strip()
            query(schema)
            query(schema)
            query("CREATE ROLE ww_reader NOLOGIN; GRANT USAGE ON SCHEMA wattwise TO ww_reader; "
                  "GRANT SELECT ON ALL TABLES IN SCHEMA wattwise TO ww_reader;")
            sql = copy_sql(data)
            failure = query(sql.replace("COMMIT;", "SELECT 1/0;"), check=False)
            assert failure.returncode and query("SELECT count(*) FROM wattwise.campuses;").stdout.strip() == "0"
            query(sql)
            query(sql)
            conflict = [*data["intervals"][0]]
            conflict[3] = "123456"
            assert query(copy_sql({"intervals": [conflict]}), check=False).returncode
            verified = verify(query, data, reference)
            run("pg_dump", "-Fc", "-f", "rehearsal.dump", "postgres")
            query("CREATE DATABASE ww_restored;")
            run("pg_restore", "--exit-on-error", "-d", "ww_restored", "rehearsal.dump")
            assert verified == verify(query, data, reference, "ww_restored")
            recovery = rehearse_all(tmp, query, run)
            return dict(postgres=version, **verified, rollback=True, replay=True, scoped_reads=True, restored=True,
                        full_schema_rehearsal=recovery)


if __name__ == "__main__":
    print(json.dumps(rehearse(), indent=2))
