"""All provider traffic is simulated. No real identity, provider or secrets are used."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
import httpx

from backend.app import auth, main, oidc, report_store, storage
from scripts.benchmark_impact import setup

try:
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from jwt.algorithms import RSAAlgorithm
except ImportError:
    jwt = None


class Disabled(unittest.TestCase):
    def test_default_off(self):
        with patch.dict(os.environ, WATTWISE_OIDC_CONFIG=""), TestClientWithoutStartup() as client:
            self.assertEqual(client.get(oidc.PREFIX+"/start").status_code, 404)

    def test_ambiguous_databases(self):
        with patch.dict(os.environ, WATTWISE_DB="unused", WATTWISE_POSTGRES_DSN="unused"):
            with self.assertRaisesRegex(RuntimeError, "only one"), storage.transaction():
                self.fail("Conflicting database selection")


def TestClientWithoutStartup():
    from contextlib import closing
    return closing(TestClient(main.app, base_url="https://campus.test", follow_redirects=False))


@unittest.skipUnless(jwt, "Requires scripts/requirements-integrations.txt")
class Institution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = dict(json.loads(RSAAlgorithm.to_jwk(cls.key.public_key())), kid="test", alg="RS256")

    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = tmp / "provider.json"
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(tmp/"app.sqlite3"), WATTWISE_HOSTED="0",
                                     WATTWISE_OIDC_CONFIG=str(self.file), WATTWISE_OIDC_CLIENT_SECRET=""))
        self.api = self.enterContext(TestClientWithoutStartup())
        with storage.transaction(True) as db:
            db.executescript(storage.SCHEMA)
            report_store.initialize(db)
        info = self.api.post("/api/auth/register", json=setup(1, 1)).raise_for_status().json()
        self.api.headers["X-CSRF-Token"] = info["csrf"]
        self.ref = self.api.post("/api/impact/memberships/identity").raise_for_status().json()["public_id"]
        self.api.post("/api/auth/logout").raise_for_status()
        self.config = dict(issuer="https://institution.test", authorization_endpoint="https://institution.test/login",
                           token_endpoint="https://institution.test/token", jwks_uri="https://institution.test/jwks",
                           client_id="test-client", redirect_uri="https://campus.test"+oidc.CALLBACK,
                           accounts={"student-001":self.ref})
        self.write()
        self.changes = {}
        self.jwks = [self.jwk]
        self.request_count = 0
        # Patch the provider transport only, leaving the in-process ASGI client intact.
        real = httpx.Client
        self.enterContext(patch("backend.app.oidc.httpx.Client",
                                side_effect=lambda **kw: real(transport=httpx.MockTransport(self.respond), **kw)))

    def write(self):
        self.file.write_text(json.dumps(self.config), encoding="utf8")

    def respond(self, req):
        self.request_count += 1
        if req.method == "GET":
            self.assertEqual(str(req.url), self.config["jwks_uri"])
            return httpx.Response(200, json={"keys":self.jwks})
        self.assertEqual(str(req.url), self.config["token_endpoint"])
        data = parse_qs(req.content.decode())
        self.assertEqual(data["redirect_uri"], [self.config["redirect_uri"]])
        proof = hashlib.sha256(data["code_verifier"][0].encode()).digest()
        self.assertEqual(base64.urlsafe_b64encode(proof).rstrip(b"=").decode(), self.params["code_challenge"])
        now = int(time.time())
        claims = dict(sub="student-001", iss=self.config["issuer"], aud="test-client", nonce=self.params["nonce"],
                      exp=now+60, iat=now, email="irrelevant@example.org", roles=["admin"])
        claims.update(self.changes)
        token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid":"test"})
        return httpx.Response(200, json={"id_token":token})

    def begin(self):
        response = self.api.get(oidc.PREFIX+"/start")
        self.assertEqual(response.status_code, 303, response.text)
        self.params = {k:v[0] for k,v in parse_qs(urlsplit(response.headers["location"]).query).items()}
        self.assertEqual(self.params["code_challenge_method"], "S256")
        self.assertEqual(self.params["scope"], "openid")
        return dict(code="fictional", state=self.params["state"])

    def test_link_and_revocation(self):
        params = self.begin()
        result = self.api.get(oidc.CALLBACK, params=params)
        self.assertEqual(result.status_code, 303, result.text)
        self.assertEqual(result.headers["location"], "/")
        account = self.api.get("/api/auth/session").raise_for_status().json()
        self.assertEqual(account["role"], auth.ANALYST_ROLE)
        self.assertEqual(account["campus_id"], "LOAD@EXAMPLE.ORG")
        self.api.headers["X-CSRF-Token"] = account["csrf"]
        self.assertEqual(self.api.post("/api/account/recovery").status_code, 428)
        self.assertEqual(self.api.get("/api/overview").status_code, 403)
        self.assertEqual(self.api.get(oidc.CALLBACK, params=params).status_code, 400)
        self.config["accounts"] = {"different":self.ref}
        self.write()
        self.assertEqual(self.api.get("/api/auth/session").status_code, 401)
        with storage.transaction() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM oidc_sessions").fetchone()[0], 0)

    def test_only_one_exchange_and_browser_bound(self):
        params = self.begin()
        with TestClientWithoutStartup() as second:
            self.assertEqual(second.get(oidc.CALLBACK, params=params).status_code, 400)
        self.assertEqual(self.request_count, 0)
        self.changes["sub"] = "unmapped"
        self.assertEqual(self.api.get(oidc.CALLBACK, params=params).status_code, 403)
        self.assertEqual(self.api.get(oidc.CALLBACK, params=params).status_code, 400)
        self.assertEqual(self.request_count, 2)

    def test_claims(self):
        for change in ({"nonce":"wrong"}, {"iss":"https://other.test"}, {"aud":"other"},
                       {"aud":["test-client","extra"]}, {"azp":"other"}, {"exp":0}, {"iat":0}):
            with self.subTest(change=change):
                self.changes = change
                self.assertEqual(self.api.get(oidc.CALLBACK, params=self.begin()).status_code, 401)
                self.assertEqual(self.api.get("/api/auth/session").status_code, 401)

    def test_unavailable_or_wrong_signing_key(self):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        wrong = dict(json.loads(RSAAlgorithm.to_jwk(other.public_key())), kid="test")
        for keys in ([], [wrong], [self.jwk, self.jwk]):
            self.jwks = keys
            self.assertEqual(self.api.get(oidc.CALLBACK, params=self.begin()).status_code, 401)

    def test_expiry_and_config_change(self):
        params = self.begin()
        with storage.transaction(True) as db:
            db.execute("UPDATE oidc_requests SET expires=0")
        self.assertEqual(self.api.get(oidc.CALLBACK, params=params).status_code, 400)
        params = self.begin()
        self.config["client_id"] = "replaced"
        self.write()
        self.assertEqual(self.api.get(oidc.CALLBACK, params=params).status_code, 400)
        self.assertEqual(self.request_count, 0)

    def test_config_errors_closed(self):
        for change in (dict(issuer="http://insecure"), dict(redirect_uri="https://campus.test/other"),
                       dict(accounts={}), dict(accounts={"x":self.ref, "y":self.ref})):
            with patch.dict(self.config, change):
                self.write()
                self.assertEqual(self.api.get(oidc.PREFIX+"/start").status_code, 503)
        with patch.dict(os.environ, WATTWISE_HOSTED="1"):
            self.assertEqual(self.api.get(oidc.PREFIX+"/start").status_code, 404)
