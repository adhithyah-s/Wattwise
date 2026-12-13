"""Optional, single-issuer OpenID Connect for explicitly linked local analysts."""
from base64 import urlsafe_b64encode
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import auth
from .storage import transaction

PREFIX = "/api/auth/oidc"
CALLBACK = PREFIX + "/callback"
COOKIE = "__Host-ww-oidc"
TTL = 300
router = APIRouter(prefix=PREFIX)


class Provider(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    client_id: str = Field(min_length=1)
    redirect_uri: str
    # Institution subject -> existing local analyst directory reference.
    accounts: dict[str, str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_provider(self):
        for url in (self.issuer, self.authorization_endpoint, self.token_endpoint, self.jwks_uri, self.redirect_uri):
            parts = urlsplit(url)
            if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                    or parts.query or parts.fragment or "\\" in url or any(c.isspace() for c in url)):
                raise ValueError("Supply fixed HTTPS endpoints.")
        if urlsplit(self.redirect_uri).path != CALLBACK:
            raise ValueError("Unexpected callback path.")
        if len(set(self.accounts.values())) != len(self.accounts) or any(
                not sub.strip() or not re.fullmatch("[a-f0-9]{32}", ref) for sub, ref in self.accounts.items()):
            raise ValueError("Use distinct analyst directory references.")
        return self

    def fingerprint(self):
        return digest(json.dumps(self.model_dump(), sort_keys=True))

    def binding(self, subject):
        return digest(json.dumps([self.issuer, self.client_id, subject, self.accounts[subject]]))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def provider(request=None):
    path = os.getenv("WATTWISE_OIDC_CONFIG")
    if not path or os.getenv("WATTWISE_HOSTED") == "1":
        raise HTTPException(404, "Institutional sign-in is disabled.")
    try:
        info = Provider.model_validate_json(Path(path).read_bytes())
    except (ValueError, OSError):
        raise HTTPException(503, "Institutional sign-in configuration unavailable.") from None
    if request is not None and (request.url.scheme != "https"
                                or request.url.netloc != urlsplit(info.redirect_uri).netloc):
        raise HTTPException(400, "Use the configured HTTPS origin.")
    return info


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS oidc_requests (
        state_digest TEXT PRIMARY KEY, browser_digest TEXT NOT NULL, verifier TEXT NOT NULL,
        nonce TEXT NOT NULL, config_digest TEXT NOT NULL, expires REAL NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS oidc_expiry ON oidc_requests(expires)")
    db.execute("""CREATE TABLE IF NOT EXISTS oidc_sessions (
        token TEXT PRIMARY KEY, binding TEXT NOT NULL)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_oidc AFTER DELETE ON sessions BEGIN
        DELETE FROM oidc_sessions WHERE token=OLD.token;
    END""")


def allowed(db, token, account):
    # Re-check the operator's mapping on each institutional request. Removing
    # the mapping, changing the issuer or recreating a local account ends access.
    try:
        config = provider()
    except HTTPException:
        return False
    row = db.execute("""SELECT s.binding,d.public_id FROM oidc_sessions s
                        JOIN analyst_directory d ON d.account=? WHERE s.token=?""",
                     (account, token)).fetchone()
    return bool(row and any(ref == row["public_id"] and config.binding(sub) == row["binding"]
                            for sub, ref in config.accounts.items()))


@router.get("/start")
def start(request: Request):
    config = provider(request)
    state, browser, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(4))
    challenge = urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with transaction(True) as db:
        initialize(db)
        db.execute("DELETE FROM oidc_requests WHERE expires<=?", (time.time(),))
        db.execute("INSERT INTO oidc_requests VALUES(?,?,?,?,?,?)",
                   (digest(state), digest(browser), verifier, nonce, config.fingerprint(), time.time()+TTL))
    params = dict(client_id=config.client_id, response_type="code", scope="openid",
                  redirect_uri=config.redirect_uri, code_challenge_method="S256",
                  code_challenge=challenge, state=state, nonce=nonce)
    response = RedirectResponse(config.authorization_endpoint+"?"+urlencode(params), status_code=303)
    response.set_cookie(COOKIE, browser, max_age=TTL, secure=True, httponly=True, samesite="lax", path="/")
    return response


def exchange(config, code, flow):
    try:
        import jwt
    except ImportError:
        raise HTTPException(503, "Install the optional identity dependencies.") from None
    data = dict(grant_type="authorization_code", code=code, client_id=config.client_id,
                redirect_uri=config.redirect_uri, code_verifier=flow["verifier"])
    secret = os.getenv("WATTWISE_OIDC_CLIENT_SECRET")
    try:
        with httpx.Client(timeout=8, follow_redirects=False, trust_env=False) as client:
            response = client.post(config.token_endpoint, data=data,
                                   auth=(config.client_id, secret) if secret else None)
            token = response.raise_for_status().json()["id_token"]
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or not header.get("kid"):
                raise ValueError
            keys = client.get(config.jwks_uri).raise_for_status().json()["keys"]
        matches = [k for k in keys if k.get("kid") == header["kid"] and k.get("kty") == "RSA"
                   and k.get("use", "sig") == "sig" and k.get("alg", "RS256") == "RS256"
                   and "verify" in k.get("key_ops", ["verify"])]
        if len(matches) != 1:
            raise ValueError
        key = jwt.PyJWK.from_dict(matches[0], algorithm="RS256").key
        if key.key_size < 2048:
            raise ValueError
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=config.issuer, audience=config.client_id,
                            options={"strict_aud": True, "require": ["exp", "iat", "iss", "aud", "sub", "nonce"]})
        if (claims["nonce"] != flow["nonce"] or claims.get("azp", config.client_id) != config.client_id
                or float(claims["iat"]) < time.time()-TTL):
            raise ValueError
        return claims["sub"]
    except httpx.HTTPError:
        raise HTTPException(503, "Institutional sign-in temporarily unavailable.") from None
    except (jwt.PyJWTError, ValueError, KeyError, AttributeError, TypeError, OverflowError):
        raise HTTPException(401, "Institutional sign-in could not be verified.") from None


@router.get("/callback")
def callback(request: Request, state: str, code: str):
    config = provider(request)
    browser = request.cookies.get(COOKIE)
    if not browser or not code or not state:
        raise HTTPException(400, "Restart institutional sign-in.")
    with transaction(True) as db:
        initialize(db)
        flow = db.execute("""SELECT * FROM oidc_requests WHERE state_digest=? AND browser_digest=?
                             AND config_digest=? AND expires>?""",
                          (digest(state), digest(browser), config.fingerprint(), time.time())).fetchone()
        if not flow:
            raise HTTPException(400, "Restart institutional sign-in.")
        db.execute("DELETE FROM oidc_requests WHERE state_digest=?", (digest(state),))
    subject = exchange(config, code, flow)
    if subject not in config.accounts:
        raise HTTPException(403, "No approved analyst link.")
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    auth.issue_session(None, response, request,
                       institutional=(config.accounts[subject], config.binding(subject)))
    return response
