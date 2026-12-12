"""On the hosted build every write uploads the whole database with an etag check, so ordinary page loads
must not write. Otherwise parallel requests from one page fail with 409."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.main import app
from backend.app.storage import transaction

ADMIN = {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"}


class SessionWrites(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name) / "demo.db")))
        self.api = self.enterContext(TestClient(app))
        response = self.api.post("/api/auth/login", json=ADMIN)
        self.assertEqual(response.status_code, 200, response.text)

    def last_seen(self):
        with transaction() as db:
            return db.execute("SELECT last_seen FROM sessions").fetchone()[0]

    def test_reads_do_not_touch_a_fresh_session(self):
        before = self.last_seen()
        for path in ("/api/auth/session", "/api/overview", "/api/actions"):
            self.assertEqual(self.api.get(path).status_code, 200, path)
        self.assertEqual(self.last_seen(), before)

    def test_idle_timer_still_refreshes(self):
        old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        with transaction(True) as db:
            db.execute("UPDATE sessions SET last_seen=?", (old,))
        self.assertEqual(self.api.get("/api/auth/session").status_code, 200)
        self.assertGreater(self.last_seen(), old)

    def test_conflicting_touch_does_not_fail_the_request(self):
        old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        with transaction(True) as db:
            db.execute("UPDATE sessions SET last_seen=?", (old,))
        real = auth.transaction

        def conflicting(write=False):
            if write:
                raise HTTPException(409, "The simulation changed in another window. Refresh and try again.")
            return real(write)
        with patch.object(auth, "transaction", conflicting):
            self.assertEqual(self.api.get("/api/auth/session").status_code, 200)


if __name__ == "__main__":
    unittest.main()
