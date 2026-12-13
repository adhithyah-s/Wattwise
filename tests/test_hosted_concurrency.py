"""On the hosted build every write uploads the whole database with an etag check, so ordinary page loads
must not write. Otherwise parallel requests from one page fail with 409."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import auth, hosted_storage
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


class SnapshotTransport(unittest.TestCase):
    """In-memory transport doubles only. No external store or credentials."""

    def setUp(self):
        self.enterContext(patch.object(hosted_storage, "_last", (None, None)))
        self.client = Mock()

    def load(self, version, content, response_version):
        metadata = Mock()
        metadata.json.return_value = {"url": "https://example.private.blob.vercel-storage.com/test",
                                      "etag": version}
        self.client.get.side_effect = [metadata, Mock(content=content, headers={"etag": response_version})]
        return hosted_storage.load_snapshot(self.client, attempts=1, sleep=lambda s: None)

    def test_stale_edge_copy_is_retried_not_failed(self):
        # Right after a write (for example the login session) the edge can still serve the previous body.
        def meta(version):
            m = Mock(status_code=200)
            m.json.return_value = {"url": "https://example.private.blob.vercel-storage.com/test", "etag": version}
            return m
        self.client.get.side_effect = [meta('"v2"'), Mock(content=b"old", headers={"etag": '"v1"'}),
                                       meta('"v2"'), Mock(content=b"new", headers={"etag": 'W/"v2"'})]
        self.assertEqual(hosted_storage.load_snapshot(self.client, sleep=lambda s: None), (b"new", '"v2"'))
        self.assertEqual(hosted_storage._last, ('"v2"', b"new"))

    def test_duplicate_read_and_concurrent_version_change(self):
        self.assertEqual(self.load("v1", b"old", '"v1"'), (b"old", "v1"))
        self.assertEqual(self.load("v1", b"ignored", "v2"), (b"old", "v1"))
        self.assertEqual(self.client.get.call_count, 3)
        with self.assertRaises(HTTPException) as raised:
            self.load("v2", b"new", "v3")
        self.assertEqual(raised.exception.status_code, 409)
        self.assertEqual(hosted_storage._last, ("v1", b"old"))
        self.assertEqual(self.load("v3", b"new", "v3"), (b"new", "v3"))

    def test_competing_writes_stop_on_precondition_failure(self):
        self.client.put.side_effect = [Mock(status_code=200), Mock(status_code=412), Mock(status_code=409)]
        hosted_storage.store_snapshot(self.client, b"first", "v1")
        for version in ("v1", None):
            with self.assertRaises(HTTPException) as raised:
                hosted_storage.store_snapshot(self.client, b"stale", version)
            self.assertEqual(raised.exception.status_code, 409)
            headers = self.client.put.call_args.kwargs["headers"]
            self.assertEqual(headers.get("x-if-match"), version)
            self.assertEqual(headers["x-allow-overwrite"], "1" if version else "0")
        self.assertEqual(self.client.put.call_count, 3)


if __name__ == "__main__":
    unittest.main()
