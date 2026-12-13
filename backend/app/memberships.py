"""Read-only local campus sharing. No shared login or mutable current-campus selection."""
from datetime import date
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import accounts, impact, live
from .storage import transaction

router = APIRouter(prefix="/api/impact/memberships")


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS analyst_directory (
        account TEXT PRIMARY KEY, public_id TEXT UNIQUE NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS campus_memberships (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, viewer TEXT NOT NULL, created TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('summary','report')), CHECK(owner<>viewer), UNIQUE(owner,viewer))""")
    db.execute("CREATE INDEX IF NOT EXISTS viewer_campuses ON campus_memberships(viewer)")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_memberships AFTER DELETE ON analyst_accounts BEGIN
        DELETE FROM campus_memberships WHERE owner=OLD.campus_id OR viewer=OLD.campus_id;
        DELETE FROM analyst_directory WHERE account=OLD.campus_id;
    END""")


def _exists(db, account):
    if not db.execute("SELECT 1 FROM analyst_accounts WHERE campus_id=?", (account,)).fetchone():
        raise HTTPException(404, "Account unavailable.")


@router.post("/identity")
def identity(account=Depends(accounts.analyst)):
    """Create a stable local recipient reference. Knowing the ID alone grants no access."""
    with transaction(True) as db:
        _exists(db, account)
        db.execute("INSERT OR IGNORE INTO analyst_directory VALUES(?,?)", (account, secrets.token_hex(16)))
        public_id = db.execute("SELECT public_id FROM analyst_directory WHERE account=?", (account,)).fetchone()[0]
    return dict(public_id=public_id)


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    public_id: str = Field(pattern="^[0-9a-f]{32}$")
    role: Literal["summary", "report"]


@router.post("", status_code=201)
def grant(body: Grant, owner=Depends(accounts.confirmed)):
    with transaction(True) as db:
        _exists(db, owner)
        row = db.execute("SELECT account FROM analyst_directory WHERE public_id=?", (body.public_id,)).fetchone()
        if not row or row[0] == owner:
            raise HTTPException(422, "Choose another registered analyst's public ID.")
        if db.execute("SELECT 1 FROM campus_memberships WHERE owner=? AND viewer=?", (owner, row[0])).fetchone():
            raise HTTPException(409, "Revoke the existing membership before changing access.")
        membership = secrets.token_hex(16)
        db.execute("INSERT INTO campus_memberships VALUES(?,?,?,?,?)",
                   (membership, owner, row[0], live.now().isoformat(), body.role))
    return dict(id=membership, public_id=body.public_id, role=body.role)


@router.get("")
def memberships(account=Depends(accounts.analyst)):
    with transaction() as db:
        shared = db.execute("""SELECT m.id,a.campus,m.role,m.created FROM campus_memberships m
                               JOIN analyst_accounts a ON m.owner=a.campus_id
                               WHERE m.viewer=? ORDER BY a.campus,m.id""", (account,)).fetchall()
        granted = db.execute("""SELECT m.id,a.public_id,m.role,m.created FROM campus_memberships m
                                JOIN analyst_directory a ON m.viewer=a.account
                                WHERE m.owner=? ORDER BY m.created""", (account,)).fetchall()
    return dict(shared=[dict(r) for r in shared], granted=[dict(r) for r in granted])


@router.delete("/{membership}")
def revoke(membership: str, owner=Depends(accounts.confirmed)):
    with transaction(True) as db:
        if not db.execute("DELETE FROM campus_memberships WHERE id=? AND owner=?", (membership, owner)).rowcount:
            raise HTTPException(404, "Membership unavailable.")
    return dict(revoked=True)


def _access(account, membership):
    with transaction() as db:
        row = db.execute("SELECT owner,role FROM campus_memberships WHERE id=? AND viewer=?",
                         (membership, account)).fetchone()
        if not row:
            raise HTTPException(404, "Membership unavailable.")
        return tuple(row)


@router.get("/{membership}/report")
def read(membership: str, start: date | None = None, end: date | None = None,
         account=Depends(accounts.analyst)):
    owner, role = _access(account, membership)
    report = impact.analyst_snapshot(owner, start, end)
    # Recheck after the expensive calculation. A revoked grant must not publish a result.
    if _access(account, membership) != (owner, role):
        raise HTTPException(404, "Membership unavailable.")
    if role == "report":
        return impact.identify(report)
    # Explicit allowlist excludes room names, inspection notes, rate history and individual decisions.
    return {k: report[k] for k in ("campus", "timezone", "start", "end", "through", "generated_at",
                                  "partial", "method", "coverage", "waste_coverage", "usage", "waste",
                                  "follow_up", "opportunity", "opportunity_basis")}
