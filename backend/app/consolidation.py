"""Timetable consolidation on the verified BMSIT&M timetable.

Within each building block and weekday, a room that hosts only a few periods can often lend them to a
neighbouring room that is free at those times, so the first room stays switched off for the whole day.
For each block and day this is an interval-partitioning problem: the minimum number of rooms equals the
largest number of classes running at once, and assigning classes in start-time order (keeping a class in
its own room whenever that room is free) reaches that minimum. Only lectures in standard classrooms are
moved: labs, activities and multi-room entries stay where they are.

Assumptions (stated in the UI): rooms in the same block are interchangeable standard classrooms large
enough for any section; a room left unused all day avoids the per-room-day overhead measured in the
simulated history (lights and fans on before the first class and after the last)."""
import re
from collections import defaultdict

from . import college, config

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def block(room):
    """Building block from the room code: EAB-209 -> EAB, Lab-CR-203 -> Lab-CR, BSN-CR-101 -> BSN-CR."""
    if "/" in room:
        return None
    m = re.match(r"([A-Za-z]+(?:-[A-Za-z]+)*)[-\s]?\d", room.strip())
    return m.group(1).upper().replace(" ", "") if m else None


def plan(overhead_kwh_per_room_day, tariff=None):
    tariff = config.TARIFF_INR_PER_KWH if tariff is None else tariff
    rows = [r for r in college.timetable() if r["kind"] == "class" and len(r["rooms"]) == 1 and block(r["room"])]
    lab_rooms = {r["room"] for r in college.timetable() if r["kind"] == "lab"}
    by_day_block = defaultdict(list)
    for r in rows:
        if r["room"] in lab_rooms and r["room"].upper().startswith("LAB"):
            continue  # rooms that also host labs keep their equipment and schedule
        by_day_block[(r["weekday"], block(r["room"]))].append(r)
    days, moves, total_freed = [], [], 0
    for (weekday, blk), classes in sorted(by_day_block.items()):
        rooms_now = sorted({c["room"] for c in classes})
        if len(rooms_now) < 2:
            continue
        # Try to empty the most lightly used rooms first. A room is emptied only if every one of its lectures
        # fits into another room of the block that is free at that time; nothing else moves.
        busy = defaultdict(list)  # room -> [(start, end)]
        for c in classes:
            busy[c["room"]].append((c["start_min"], c["end_min"]))
        def free(room, c):
            return all(c["end_min"] <= s or c["start_min"] >= e for s, e in busy[room])
        load = {r: sum(e - s for s, e in busy[r]) for r in rooms_now}
        assigned = {c["id"]: c["room"] for c in classes}
        for room in sorted(rooms_now, key=lambda r: load[r]):
            own = [c for c in classes if assigned[c["id"]] == room]
            saved = {r: list(v) for r, v in busy.items()}
            busy[room] = []
            plan_moves = {}
            ok = True
            for c in sorted(own, key=lambda c: c["start_min"]):
                target = next((r for r in sorted(rooms_now, key=lambda r: -load[r]) if r != room and busy[r] and free(r, c)), None)
                if target is None:
                    ok = False
                    break
                busy[target].append((c["start_min"], c["end_min"]))
                plan_moves[c["id"]] = target
            if ok and own:
                assigned.update(plan_moves)
            else:
                busy.clear()
                busy.update(saved)
        used_after = sorted(r for r in rooms_now if busy[r])
        freed = [r for r in rooms_now if not busy[r]]
        peak = max(sum(1 for c in classes if c["start_min"] <= t < c["end_min"]) for t in range(480, 1020, 5))
        day_moves = [{"day": DAYS[weekday], "block": blk, "section": f"{c['department']} {c['semester']}{c['section']}",
                      "subject": c["subject"], "time": f"{c['start']}–{c['end']}", "from": c["room"], "to": assigned[c["id"]],
                      "source": c["source"], "source_page": c["source_page"]}
                     for c in classes if assigned[c["id"]] != c["room"]]
        if freed:
            moves += day_moves
            total_freed += len(freed)
        days.append({"day": DAYS[weekday], "weekday": weekday, "block": blk, "rooms_now": rooms_now, "rooms_after": used_after,
                     "freed": freed, "minimum_rooms": peak, "classes": len(classes), "moves": len(day_moves) if freed else 0})
    weekly_kwh = total_freed * overhead_kwh_per_room_day
    semester_weeks = 16
    return {"days": days, "moves": moves, "room_days_freed_per_week": total_freed,
            "weekly": {**config.impact(weekly_kwh), "inr": round(weekly_kwh * tariff, 2)},
            "semester": {**config.impact(weekly_kwh * semester_weeks), "inr": round(weekly_kwh * semester_weeks * tariff, 2)},
            "overhead_kwh_per_room_day": round(overhead_kwh_per_room_day, 3), "semester_weeks": semester_weeks,
            "method": ("For each building block and weekday, lectures are packed into the fewest rooms (interval partitioning: "
                       "the minimum equals the most classes running at once). The most lightly used room is emptied first, and only "
                       "if all its lectures fit into rooms of the same block that are free at those times. No other class moves. "
                       "Labs, activities and entries with two rooms are not moved."),
            "assumptions": ["Rooms in the same block are interchangeable standard classrooms large enough for any section (each "
                            "section has about 60 students). Check capacities and accessibility before proposing a move.",
                            f"A room left off all day avoids {overhead_kwh_per_room_day:.2f} kWh, the average before-class and "
                            "after-class load above idle per classroom-day in the simulated history.",
                            "A proposal for the timetable committee, not an automatic change. Section moves need faculty agreement."]}
