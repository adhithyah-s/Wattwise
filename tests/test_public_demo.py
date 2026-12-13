"""Exercise the public login package with real SQLite bytes and a local Blob stand-in."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
import gzip
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.app import auth, demo_sessions, hosted_storage as hosted, main, storage
from deployment.prepare import stage_demo_accounts


class DemoPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.dest = Path(folder.name)
        stage_demo_accounts(cls.dest)
        cls.config = cls.dest / "config/admins.json"
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.executescript(storage.SCHEMA)
            demo_sessions.seed(db)
            db.execute("PRAGMA user_version=1")
            db.commit()
            cls.seed = gzip.compress(db.serialize(), compresslevel=1)

    def setUp(self):
        self.enterContext(patch.dict(os.environ, WATTWISE_HOSTED="1", WATTWISE_ADMINS_FILE=str(self.config),
                                     BLOB_READ_WRITE_TOKEN="test-only"))
        os.environ.pop("WATTWISE_POSTGRES_DSN", None)
        self.enterContext(patch.object(hosted, "_last", (None, None)))
        self.enterContext(patch.object(auth.time, "sleep", lambda _: None))
        self.packed, self.version, self.uploads, self.reject = self.seed, 1, 0, 0
        self.client = self.enterContext(TestClient(main.app, base_url="https://testserver"))
        self.enterContext(patch.object(hosted, "httpx"))
        hosted.httpx.Client.side_effect = lambda **options: httpx.Client(transport=httpx.MockTransport(self.blob), **options)

    def blob(self, request):
        if request.method == "GET":
            if request.url.host == "vercel.com":
                return httpx.Response(200, json={"etag":str(self.version),
                    "url":"https://fixture.private.blob.vercel-storage.com/database"})
            return httpx.Response(200, content=self.packed, headers={"etag":str(self.version)})
        self.assertEqual(request.method, "PUT")
        self.assertEqual(request.headers["x-if-match"], str(self.version))
        self.uploads += 1
        self.version += 1
        if self.uploads <= self.reject:
            # A different instance committed a row between the GET and the PUT.
            with closing(sqlite3.connect(":memory:")) as db:
                db.deserialize(gzip.decompress(self.packed))
                db.execute("INSERT INTO runs VALUES (?,?)", ("other-" + str(self.version), "12:00"))
                db.commit()
                self.packed = gzip.compress(db.serialize(), compresslevel=1)
            return httpx.Response(412)
        self.packed = request.content
        return httpx.Response(200)

    def test_staged_accounts_match_the_login_screen_and_retain_roles(self):
        accounts = json.loads(self.config.read_text())["admins"]
        self.assertEqual(len(accounts), 2)
        page = (storage.ROOT / "frontend/src/pages/Login.jsx").read_text(encoding="utf-8")
        for label, pwd, role in (("ADMIN", "WattWise-Demo-2026", auth.ADMIN_ROLE),
                                 ("VIEWER", "WattWise-Viewer-2026", auth.VIEWER_ROLE)):
            name = f"BMSIT-DEMO-{label}-01"
            self.assertIn(f"<code>{name}</code>", page)
            self.assertIn(f"<code>{pwd}</code>", page)
            self.assertNotIn(pwd, self.config.read_text())
            response = self.client.post("/api/auth/login", json=dict(campus_id=name, password=pwd))
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["role"], role)
            self.client.headers["X-CSRF-Token"] = response.json()["csrf"]
            overview = self.client.get("/api/overview").raise_for_status().json()
            if role == auth.VIEWER_ROLE:
                clock = {k:overview[k] for k in ("clock", "run")}
                self.assertEqual(self.client.post("/api/simulation/advance", json=clock).status_code, 403)
            self.client.post("/api/auth/logout").raise_for_status()

    def test_conflicting_sign_in_preserves_winner_and_commits_once(self):
        self.reject = 2
        response = self.client.post("/api/auth/login", json=dict(campus_id="BMSIT-DEMO-ADMIN-01",
                                                                  password="WattWise-Demo-2026"))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.uploads, 3)
        self.client.get("/api/overview").raise_for_status()
        with storage.transaction() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM runs WHERE id LIKE 'other-%'").fetchone()[0], 2)
            for table in ("sessions", "demo_sessions"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 1)

    def test_two_simultaneous_logins_keep_both_simulations(self):
        ready = Barrier(2, timeout=15)
        guard = Lock()
        transport = self.blob
        conflicts = []

        def race(request):
            if request.method == "PUT" and request.headers["x-if-match"] == "1":
                ready.wait()
            with guard:
                if request.method == "PUT" and request.headers["x-if-match"] != str(self.version):
                    conflicts.append(self.version)
                    return httpx.Response(412)
                return transport(request)

        self.blob = race
        def visit(role, password):
            with closing(TestClient(main.app, base_url="https://testserver")) as api:
                reply = api.post("/api/auth/login", json=dict(campus_id=f"BMSIT-DEMO-{role}-01", password=password))
                reply.raise_for_status()
                return api.get("/api/overview").raise_for_status().json()["run"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            admin = pool.submit(visit, "ADMIN", "WattWise-Demo-2026")
            viewer = pool.submit(visit, "VIEWER", "WattWise-Viewer-2026")
            runs = {admin.result(), viewer.result()}
        self.assertEqual(len(runs), 2)
        self.assertEqual(len(conflicts), 1)
        with storage.transaction() as db:
            self.assertEqual({row[0] for row in db.execute("SELECT run FROM demo_sessions")}, runs)
            self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone()[0], 2)

    def test_busy_store_gives_up_without_cookie(self):
        self.reject = 10
        response = self.client.post("/api/auth/login", json=dict(campus_id="BMSIT-DEMO-VIEWER-01",
                                                                  password="WattWise-Viewer-2026"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.uploads, 5)
        self.assertNotIn("set-cookie", response.headers)

    def test_one_failed_login_record_after_conflict(self):
        self.reject = 1
        response = self.client.post("/api/auth/login", json=dict(campus_id="example", password="invalid"))
        self.assertEqual(response.status_code, 401)
        with storage.transaction() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM login_attempts").fetchone()[0], 1)
