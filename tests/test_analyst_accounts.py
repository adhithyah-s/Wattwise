"""Self-service users can only read and change their own campus data."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.app.main import app


class AnalystAccounts(unittest.TestCase):
    def test_registration_isolation_and_return_login(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, WATTWISE_DB=str(Path(temp)/"test.db")), TestClient(app) as api:
            body = {"name":"Test Analyst","email":"analyst@example.org","password":"signup-test-password",
                    "campus":"Campus A","tariff":7,"emissions":0.7,"datasets":{
                        "rooms":"room,name,type,capacity,idle_kw\na,Lab A,lab,30,0.4",
                        "readings":"room,interval_end,kw,occupants\na,2026-12-10T16:30:00+05:30,2.4,0"}}
            signup = api.post("/api/auth/register",json=body)
            self.assertEqual(signup.status_code,200,signup.text)
            data=api.get("/api/account/workspace").json()
            self.assertAlmostEqual(data["kwh"],0.6)
            self.assertEqual(api.get("/api/overview").status_code,403)
            self.assertEqual(api.post("/api/account/workspace?revision=1",json=data["setup"]).status_code,403)
            api.headers["X-CSRF-Token"]=signup.json()["csrf"]
            self.assertEqual(api.post("/api/account/workspace?revision=1",json={**data["setup"],"campus":"Updated campus"}).status_code,200)
            self.assertEqual(api.post("/api/account/workspace?revision=1",json=data["setup"]).status_code,409)
            api.post("/api/auth/logout")
            self.assertEqual(api.get("/api/account/workspace").status_code,401)
            second={**body,"email":"other@example.org","datasets":{"rooms":body["datasets"]["rooms"]}}
            self.assertEqual(api.post("/api/auth/register",json=second).status_code,200)
            self.assertEqual(api.get("/api/account/workspace").json()["kwh"],0)
            api.post("/api/auth/logout")
            self.assertEqual(api.post("/api/auth/login",json={"campus_id":body["email"],"password":body["password"]}).status_code,200)
            self.assertEqual(api.get("/api/account/workspace").json()["setup"]["campus"],"Updated campus")
