"""Versioned reporting rates. All boundaries are inclusive UTC interval starts."""
from bisect import bisect_right
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .account_model import STEP

UTC = timezone.utc


class Rate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    effective: AwareDatetime | None
    tariff: float | None = Field(ge=0, le=10000, allow_inf_nan=False)
    emissions: float | None = Field(ge=0, le=100, allow_inf_nan=False)


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    periods: list[Rate] = Field(min_length=1, max_length=4096)

    @model_validator(mode="after")
    def check_order(self):
        previous = None
        for i, period in enumerate(self.periods):
            if i == 0 and period.effective is None:
                continue
            if i == 0 or period.effective is None:
                raise ValueError("Only the first entry must have a null start. Use null rates for unknown history.")
            stamp = period.effective.astimezone(UTC)
            if stamp.minute % 15 or stamp.second or stamp.microsecond or (previous and stamp <= previous):
                raise ValueError("Use distinct, increasing quarter-hour boundaries with UTC offsets.")
            previous = period.effective = stamp
        return self


def current(setup, effective=None):
    return dict(effective=effective, tariff=setup["tariff"], emissions=setup["emissions"])


def read(db, owner):
    row = db.execute("SELECT periods FROM campus_rates WHERE owner=? ORDER BY revision DESC LIMIT 1",
                     (owner,)).fetchone()
    return json.loads(row[0]) if row else None


def store(db, owner, revision, now, periods):
    db.execute("INSERT INTO campus_rates VALUES (?,?,?,?)",
               (owner, revision, now.isoformat(), json.dumps(periods, allow_nan=False)))


def replace(db, owner, change, now):
    # Users may backfill historical changes. Only setup changes the current assumptions.
    row = db.execute("SELECT revision,setup FROM analyst_accounts WHERE campus_id=?", (owner,)).fetchone()
    if not row or row["revision"] != change.revision:
        raise HTTPException(409, "Reload the current campus revision before editing rates.")
    entries = [dict(effective=p.effective.isoformat() if p.effective else None,
                    tariff=p.tariff, emissions=p.emissions) for p in change.periods]
    last = entries[-1]
    if last["effective"] and datetime.fromisoformat(last["effective"]) > now:
        raise HTTPException(422, "Use historical or current boundaries only.")
    if last != current(json.loads(row["setup"]), last["effective"]):
        raise HTTPException(422, "The last period must match the current campus settings.")
    db.execute("UPDATE analyst_accounts SET revision=revision+1 WHERE campus_id=?", (owner,))
    store(db, owner, change.revision + 1, now, entries)
    return dict(revision=change.revision + 1, periods=entries)


def on_edit(db, owner, revision, before, after, now):
    if current(before) == current(after):
        return
    # A mid-interval edit starts at the next full quarter. Multiple edits
    # before that boundary supersede each other without creating overlaps.
    instant = now.astimezone(UTC)
    boundary = instant.replace(minute=instant.minute // 15 * 15, second=0, microsecond=0)
    if instant > boundary:
        boundary += STEP
    entries = read(db, owner) or [current(before)]
    entries = [p for p in entries if not p["effective"] or datetime.fromisoformat(p["effective"]) < boundary]
    entries.append(current(after, boundary.isoformat()))
    store(db, owner, revision, now, entries)


def decimal(value):
    return None if value is None else Decimal(str(value))


class Ledger:
    """Price energy by interval before summing. A missing factor only affects its own unit."""

    def __init__(self, setup, periods=None):
        self.periods = periods or [current(setup)]
        self.starts = [datetime.fromisoformat(p["effective"]) for p in self.periods[1:]]
        self.rates = [(decimal(p["tariff"]), decimal(p["emissions"])) for p in self.periods]

    def at(self, start):
        return self.rates[bisect_right(self.starts, start)]

    def total(self, intervals):
        total = Totals()
        for end, kwh in intervals:
            total.add(kwh, self.at(end - STEP))
        return total

    def describe(self, left, right, zone, demo):
        first = bisect_right(self.starts, left)
        periods = []
        for i in range(first, len(self.periods)):
            start = left if i == first else self.starts[i-1]
            if start >= right and periods:
                break
            stop = min(right, self.starts[i]) if i < len(self.starts) else right
            periods.append(dict(start=start.astimezone(zone).isoformat(), end=stop.astimezone(zone).isoformat(),
                                inr_per_kwh=self.periods[i]["tariff"], kg_per_kwh=self.periods[i]["emissions"]))
        version = sha256(json.dumps(self.periods, sort_keys=True).encode()).hexdigest()[:12]
        source = "Demo assumptions" if demo else "Campus rate history" if self.starts else "Campus settings"
        summary = dict(source=source, version=version)
        for k in ("inr_per_kwh", "kg_per_kwh"):
            values = {p[k] for p in periods}
            summary[k] = values.pop() if len(values) == 1 else None
        return summary, periods


class Totals:
    def __init__(self):
        self.kwh = self.inr = self.kg = Decimal(0)

    def add(self, energy, rates):
        tariff, emissions = rates
        self.kwh += energy
        if energy:
            self.inr = None if tariff is None or self.inr is None else self.inr + energy * tariff
            self.kg = None if emissions is None or self.kg is None else self.kg + energy * emissions

    def merge(self, other):
        self.kwh += other.kwh
        self.inr = None if None in (self.inr, other.inr) else self.inr + other.inr
        self.kg = None if None in (self.kg, other.kg) else self.kg + other.kg

    def display(self):
        def rounded(v):
            return None if v is None else float(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        return dict(kwh=rounded(self.kwh), inr=rounded(self.inr), kg=rounded(self.kg))
