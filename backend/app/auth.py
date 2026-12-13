"""Prototype admin authentication: Campus ID + password, server-side sessions, role checks.

This is a prototype. It is not connected to BMSIT&M's identity system. Admin accounts are read
from a JSON file outside the frontend source (default `config/admins.json`, override with
WATTWISE_ADMINS_FILE). Passwords are stored as salted PBKDF2-SHA256 hashes.
"""
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response

from .storage import ROOT, transaction
from .hosted_storage import SnapshotConflict
from . import demo_sessions

COOKIE = "wattwise_session"
IDLE = timedelta(minutes=int(os.getenv("WATTWISE_SESSION_IDLE_MINUTES", "30")))
ABSOLUTE = timedelta(hours=8)
TOUCH = timedelta(seconds=60)
ITERATIONS = 240_000
ADMIN_ROLE = "Campus Facilities Administrator"
# Read-only role: sees every page and the what-if tools, but cannot approve actions or change the simulation.
VIEWER_ROLE = "Campus Facilities Viewer"
WINDOW = 900  # seconds
MAX_PER_ID = 5
MAX_PER_CLIENT = 20


def hash_password(password, salt=None, iterations=ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def verify_password(password, stored):
    try:
        _, iterations, salt, digest = stored.split("$")
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    return hmac.compare_digest(candidate, digest)


def admins():
    path = os.getenv("WATTWISE_ADMINS_FILE", str(ROOT / "config" / "admins.json"))
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
    except FileNotFoundError:
        return {}
    return {a["campus_id"].upper(): a for a in data.get("admins", []) if a.get("active", True)}


def now():
    return datetime.now(timezone.utc)


def _throttled(db, campus_id, client):
    """Failed attempts are stored in the database, so a restart does not reset them. A Campus ID is
    locked after 5 failures from any address, and an address after 20 failures across any IDs."""
    since = time.time() - WINDOW
    db.execute("DELETE FROM login_attempts WHERE time < ?", (since,))
    per_id = db.execute("SELECT COUNT(*) FROM login_attempts WHERE campus_id=? AND time>=?", (campus_id, since)).fetchone()[0]
    per_client = db.execute("SELECT COUNT(*) FROM login_attempts WHERE client=? AND time>=?", (client, since)).fetchone()[0]
    return per_id >= MAX_PER_ID or per_client >= MAX_PER_CLIENT


def secure_cookie(request: Request):
    return (request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
            or os.getenv("WATTWISE_SECURE_COOKIE") == "1" or os.getenv("WATTWISE_HOSTED") == "1")


ANALYST_ROLE = "Campus Energy Analyst"
ACCOUNT_TABLE = """CREATE TABLE IF NOT EXISTS analyst_accounts (
    campus_id TEXT PRIMARY KEY, name TEXT NOT NULL, password_hash TEXT NOT NULL,
    campus TEXT NOT NULL, setup TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1
)"""


def find_account(db, campus_id):
    configured = admins().get(campus_id)
    if configured:
        return configured
    db.execute(ACCOUNT_TABLE)
    row = db.execute("SELECT campus_id,name,password_hash FROM analyst_accounts WHERE campus_id=?", (campus_id,)).fetchone()
    return {**dict(row), "role": ANALYST_ROLE} if row else None


def _auth_write(operation):
    """Retry only a rejected conditional upload, never an ambiguous network failure.

    A fresh transaction rechecks permissions, throttling and the current state.
    Do not use this for actions with external effects or user-facing conflicts.
    """
    started = time.monotonic()
    for attempt in range(5):
        try:
            with transaction(True) as db:
                return operation(db)
        except SnapshotConflict as conflict:
            if attempt == 4 or time.monotonic() - started >= 25:
                raise HTTPException(503, "The sign-in service is busy. Try again shortly.",
                                    headers={"Retry-After": "2"}) from conflict
            time.sleep((50 + secrets.randbelow(100)) * 2**attempt / 1000)


def login(campus_id, password, response: Response, client="local", request: Request = None):
    campus_id = (campus_id or "").strip().upper()[:64]

    def authenticate(db):
        if _throttled(db, campus_id, client):
            raise HTTPException(429, "Too many failed attempts. Wait 15 minutes and try again.")
        account = find_account(db, campus_id)
        stored = account["password_hash"] if account else f"pbkdf2_sha256${ITERATIONS}${'00' * 16}${'00' * 32}"
        if not verify_password(password or "", stored) or not account or account.get("role") not in (ADMIN_ROLE, VIEWER_ROLE, ANALYST_ROLE):
            db.execute("INSERT INTO login_attempts VALUES (?,?,?)", (campus_id, client, time.time()))
            return None
        return _new_session(db, account)

    # Commit either the failed attempt or the new session before returning a response.
    session = _auth_write(authenticate)
    if session is None:
        raise HTTPException(401, "Account ID or password is incorrect.")
    return _signed_in(response, request, session)


def issue_session(account, response, request, *, institutional=None):
    session = _auth_write(lambda db: _new_session(db, account, institutional))
    return _signed_in(response, request, session)


def _new_session(db, account, institutional=None):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    if institutional:
        token = "oidc." + token
    issued = now()
    if institutional:
        public_id, binding = institutional
        linked = db.execute("SELECT account FROM analyst_directory WHERE public_id=?", (public_id,)).fetchone()
        account = find_account(db, linked[0]) if linked else None
        if not account or account["role"] != ANALYST_ROLE:
            raise HTTPException(403, "No approved analyst link.")
    campus_id = account["campus_id"]
    # Purge expired and idle sessions so the table never accumulates stale tokens.
    db.execute("""UPDATE demo_sessions SET touched=(SELECT last_seen FROM sessions WHERE token=demo_sessions.token)
                  WHERE token IN (SELECT token FROM sessions WHERE expires <= ? OR last_seen <= ?)""",
               (issued.isoformat(), (issued - IDLE).isoformat()))
    db.execute("DELETE FROM sessions WHERE expires <= ? OR last_seen <= ?",
               (issued.isoformat(), (issued - IDLE).isoformat()))
    db.execute("DELETE FROM login_attempts WHERE campus_id=?", (campus_id,))
    db.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)",
               (hashlib.sha256(token.encode()).hexdigest(), campus_id, csrf, issued.isoformat(),
                issued.isoformat(), (issued + ABSOLUTE).isoformat()))
    if institutional:
        db.execute("INSERT INTO oidc_sessions VALUES(?,?)", (hashlib.sha256(token.encode()).hexdigest(), binding))
    if account.get("role") in (ADMIN_ROLE, VIEWER_ROLE):
        demo_sessions.begin(db, hashlib.sha256(token.encode()).hexdigest(), issued)
    return account, token, csrf, issued


def _signed_in(response, request, session):
    account, token, csrf, issued = session
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/",
                        secure=bool(request and secure_cookie(request)), max_age=int(ABSOLUTE.total_seconds()))
    return public(account, csrf, issued + IDLE)


def public(account, csrf, expires):
    return {"campus_id": account["campus_id"], "name": account["name"], "role": account["role"],
            "csrf": csrf, "expires": expires.isoformat(), "prototype": True,
            "notice": "Prototype login. Not connected to BMSIT&M's identity system."}


def _quiet_write(statement, params):
    """Housekeeping write (session touch or cleanup). On the hosted build every write uploads the whole
    database with an etag check, so two parallel page requests would otherwise make each other fail with 409.
    Losing one of these writes is harmless, so a conflict is ignored."""
    try:
        with transaction(True) as db:
            db.execute(statement, params)
    except HTTPException as e:
        if e.status_code != 409:
            raise


def _session(request: Request):
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in required.")
    digest = hashlib.sha256(token.encode()).hexdigest()
    # Read-only check: ordinary page loads must not write, so parallel requests never conflict.
    with transaction() as db:
        row = db.execute("SELECT * FROM sessions WHERE token=?", (digest,)).fetchone()
        current = now()
        expired = not row or current >= datetime.fromisoformat(row["expires"]) or \
            current - datetime.fromisoformat(row["last_seen"]) >= IDLE
        account = None if expired else find_account(db, row["campus_id"])
        if account and token.startswith("oidc."):
            from . import oidc
            if account["role"] != ANALYST_ROLE or not oidc.allowed(db, digest, row["campus_id"]):
                account = None
    if expired:
        if row:
            _quiet_write("DELETE FROM sessions WHERE token=?", (digest,))
        raise HTTPException(401, "Your session expired. Sign in again.")
    if not account:
        _quiet_write("DELETE FROM sessions WHERE token=?", (digest,))
        raise HTTPException(401, "This account is no longer active.")
    # Refresh the idle timer at most once a minute instead of on every request.
    if current - datetime.fromisoformat(row["last_seen"]) >= TOUCH:
        _quiet_write("UPDATE sessions SET last_seen=? WHERE token=?", (current.isoformat(), digest))
    return {**public(account, row["csrf"], min(current + IDLE, datetime.fromisoformat(row["expires"]))),
            "token": digest}


def require_account(request: Request):
    session = _session(request)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        sent = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(sent, session["csrf"]):
            raise HTTPException(403, "Missing or invalid request token. Refresh the page.")
    return session


def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        def remove_session(db):
            digest = hashlib.sha256(token.encode()).hexdigest()
            db.execute("UPDATE demo_sessions SET touched=? WHERE token=?", (now().isoformat(), digest))
            db.execute("DELETE FROM sessions WHERE token=?", (digest,))
        _auth_write(remove_session)
    response.delete_cookie(COOKIE, path="/")
    return {"signed_out": True}


def require_admin(request: Request):
    """Administrators (approvers) can do everything. Viewers can only read: any change, approval or
    simulation step is refused on the server, whatever the browser shows."""
    session = require_account(request)
    if session["role"] == ADMIN_ROLE:
        return session
    if session["role"] == VIEWER_ROLE and request.method in ("GET", "HEAD"):
        return session
    if session["role"] == VIEWER_ROLE:
        raise HTTPException(403, "Read-only viewer: approvals and simulation changes need the administrator (approver) role.")
    raise HTTPException(403, "Administrator role required.")


Admin = Depends(require_admin)


if __name__ == "__main__":
    import argparse
    import getpass
    parser = argparse.ArgumentParser(description="Create or update a prototype admin account file.")
    parser.add_argument("--file", default=str(ROOT / "config" / "admins.json"))
    parser.add_argument("--campus-id", default="BMSIT-DEMO-ADMIN-01")
    parser.add_argument("--name", default="Ananya Rao")
    parser.add_argument("--password", help="Prompted when omitted")
    args = parser.parse_args()
    password = args.password or getpass.getpass("Password: ")
    os.makedirs(os.path.dirname(args.file), exist_ok=True)
    try:
        data = json.loads(open(args.file, encoding="utf-8").read())
    except FileNotFoundError:
        data = {"admins": []}
    data["admins"] = [a for a in data["admins"] if a["campus_id"].upper() != args.campus_id.upper()]
    data["admins"].append({"campus_id": args.campus_id, "name": args.name, "role": ADMIN_ROLE,
                           "password_hash": hash_password(password), "active": True,
                           "fictional": True})
    open(args.file, "w", encoding="utf-8").write(json.dumps(data, indent=2) + "\n")
    print(f"Saved {args.campus_id} to {args.file}")
