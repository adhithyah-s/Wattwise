"""Produce an offline, synthetic example. This command never opens a campus database."""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from random import Random

from backend.app import impact, impact_views
from backend.app.account_model import STEP

END = datetime(2026, 12, 7, tzinfo=timezone(timedelta(hours=5, minutes=30))).astimezone(timezone.utc)


def fixture(size=6, days=7):
    rng = Random(14)
    setup = dict(campus="Sample campus", timezone="Asia/Kolkata", tariff=7.2, emissions=.727, occupancy_mode="sensor")
    tables = dict(rooms=[], readings=[], equipment=[], timetable=[])
    actions = []
    for i in range(size):
        k = f"R{i+1:03}"
        names = ("Computing lab", "Electronics lab", "Design studio", "Seminar room", "Lecture hall", "Reading room")
        tables["rooms"].append(dict(room=k, name=names[i % 6], capacity="30", type="Lab" if i % 6 < 2 else "Classroom", idle_kw="0.2"))
        if i % 3 != 2:
            tables["equipment"].append(dict(room=k, equipment="Lights", category="Lighting", rated_kw="2", state="on", current_kw="2", essential="false", shutdown_permitted="true"))
        tables["timetable"].append(dict(room=k, weekday="Monday", start="09:00", end="16:00"))
        for j in range(days * 96):
            t = END - STEP * j
            if i == 1 and j in (12, 155, 175):
                continue
            hour = 23 - (j % 96) // 4
            occupied = 8 <= hour < 16
            kw = .2
            if occupied:
                kw += (size % 7 + 3) * (.4 + rng.random() * .5)
            elif 16 <= hour < 18 and i % 6 != 5:
                kw += 2.0 / (1 + i % 6)
            if i == 0 and j < 12:
                kw = .2
            if i == 1 and j < 12:
                kw = 1.2
            if (i == 0 and j == 12) or (i == 1 and j == 13):
                kw = 2.2 if i == 0 else .6
            tables["readings"].append(dict(room=k, interval_end=t.isoformat(), kw=str(round(kw, 3)), occupants="15" if occupied else "0"))
    if days and size:
        for i in range(min(size, 2)):
            t = END - STEP * (12 if i == 0 else 13)
            actions.append(dict(id=str(i), room=f"R{i+1:03}", decided=t.isoformat(), interval_end=t.isoformat(),
                                decision="switched_off", equipment='["Lights"]', kw_before=2.2 if i == 0 else .6,
                                until=END.isoformat()))
    tables["readings"].sort(key=lambda r: r["interval_end"], reverse=True)
    return setup, 1, tables, actions, [], END, (END - timedelta(days=days) + timedelta(hours=6)).date(), END.date()


def sample():
    args = fixture()
    report = impact.calculate(*args)
    report["origin"] = "Synthetic example"
    report["sources"] = ["synthetic meter and occupancy records"]
    return impact.identify(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    path = parser.parse_args().output
    path.mkdir(parents=True, exist_ok=True)
    r = sample()
    for ext, content in [("pdf", impact_views.pdf_bytes(r)), ("csv", impact_views.csv_bytes(r)),
                         ("html", impact_views.dashboard(r).encode())]:
        with (path / ("WattWise_Impact_Sample." + ext)).open("xb") as stream:
            stream.write(content)
    print(r["snapshot"], r["coverage"], r["follow_up"])
