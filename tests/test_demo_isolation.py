"""Independent judges, stale tabs and disposal on throwaway SQLite databases."""
from concurrent.futures import ThreadPoolExecutor
import re
from datetime import timedelta

from fastapi.testclient import TestClient

from backend.app import auth, demo_sessions, storage
from backend.app.main import app
from tests.test_improvements import ADMIN, Base


def clock(client):
    data = client.get("/api/overview").raise_for_status().json()
    return {k: data[k] for k in ("run", "clock")}


class Isolation(Base):
    def judge(self):
        client = TestClient(app)
        self.addCleanup(client.close)
        login = client.post("/api/auth/login", json=ADMIN).raise_for_status().json()
        client.headers["X-CSRF-Token"] = login["csrf"]
        return client

    def test_insights_follow_each_judges_simulation(self):
        a, b = self.judge(), self.judge()
        start = clock(a)
        a.post("/api/simulation/advance", json=start).raise_for_status()
        for client in (a, b, a):
            current = clock(client)
            data = client.get("/api/insights").raise_for_status().json()
            self.assertEqual((data["run"], data["clock"]), (current["run"], current["clock"]))
            self.assertGreater(data["waste"]["totals"]["after_hours"]["kwh"], 0)

    def test_two_judges_choose_opposite_outcomes(self):
        a, b = self.judge(), self.judge()
        x, y = clock(a), clock(b)
        self.assertNotEqual(x["run"], y["run"])
        self.assertEqual(x["clock"], y["clock"])
        self.assertEqual(b.post("/api/simulation/advance", json=x).status_code, 409)
        for client, start in [(a, x), (b, y)]:
            client.post("/api/simulation/jump", json={**start, "until": "16:30"}).raise_for_status()
        pa, pb = [c.get("/api/optimization").json()["pending"][0]["id"] for c in (a, b)]
        self.assertNotEqual(pa, pb)
        self.assertEqual(b.get(f"/api/recommendations/{pa}").status_code, 404)
        self.assertEqual(b.post(f"/api/recommendations/{pa}/decision", json={"decision": "reject"}).status_code, 404)
        for client, rec, action in [(a, pa, "approve"), (b, pb, "reject")]:
            client.post(f"/api/recommendations/{rec}/decision", json={"decision": action}).raise_for_status()
            client.post("/api/simulation/advance", json=clock(client)).raise_for_status()
        ra, rb = [c.get("/api/impact?format=json").raise_for_status().json() for c in (a, b)]
        self.assertEqual(ra["follow_up"]["net"]["kwh"], .5)
        self.assertIsNone(rb["follow_up"]["net"])
        self.assertEqual(rb["decisions"][0]["state"], "rejected")
        self.assertEqual(ra["origin"], "Simulation")
        before = b.get("/api/forecasting").json()
        old = clock(a)
        a.post("/api/simulation/reset", json=old).raise_for_status()
        self.assertEqual(a.post("/api/simulation/reset", json=old).status_code, 409)
        self.assertEqual(a.get("/api/impact?snapshot=" + ra["snapshot"]).status_code, 409)
        self.assertEqual(before, b.get("/api/forecasting").json())
        self.assertEqual(a.get("/api/actions").json(), [])
        self.assertEqual(b.get("/api/actions").json()[0]["decision"], "reject")

    def test_cleanup_preview_rollback_and_retry(self):
        a, b = self.judge(), self.judge()
        run = clock(b)
        a.post("/api/auth/logout").raise_for_status()
        future = auth.now() + timedelta(hours=4)
        with storage.transaction(True) as db:
            db.execute("INSERT INTO measurements VALUES ('test','day',1,0,0,'fixture','time')")
            db.execute(auth.ACCOUNT_TABLE)
            db.execute("INSERT INTO analyst_accounts(campus_id,name,password_hash,campus,setup) VALUES ('keep','name','x','campus','{}')")
            self.assertEqual(demo_sessions.cleanup(db, auth.now()), 0)
            self.assertEqual(demo_sessions.cleanup(db, future), 1)
        with self.assertRaises(RuntimeError), storage.transaction(True) as db:
            self.assertEqual(demo_sessions.cleanup(db, future, preview=False), 1)
            raise RuntimeError("Simulated interruption")
        with storage.transaction(True) as db:
            self.assertEqual(demo_sessions.cleanup(db, future, preview=False), 1)
            self.assertEqual(demo_sessions.cleanup(db, future, preview=False), 0)
            self.assertEqual(db.execute("SELECT count(*) FROM measurements").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT setup FROM analyst_accounts").fetchone()[0], "{}")
            self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0], 2)
        self.assertEqual(clock(b), run)
        with storage.transaction(True) as db:
            db.execute("DELETE FROM demo_sessions")
        self.assertEqual(b.get("/api/overview").status_code, 409)

    def test_ten_judges_twenty_clock_writes_each(self):
        clients = [self.judge() for _ in range(10)]
        starts = [clock(c) for c in clients]
        self.assertEqual(len({s["run"] for s in starts}), 10)
        def play(pair):
            client, start = pair
            current = start
            for _ in range(20):
                current = client.post("/api/simulation/advance", json=current).raise_for_status().json()
                self.assertEqual(current["run"], start["run"])
            return current
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(play, zip(clients, starts)))
        self.assertEqual({r["clock"] for r in results}, {"2026-12-10T17:00:00+05:30"})
        self.assertEqual([clock(c) for c in clients], results)
        with storage.transaction() as db:
            for r in results:
                self.assertEqual(db.execute("SELECT count(*) FROM forecasts WHERE run=?", (r["run"],)).fetchone()[0], 21)

    def test_calendar_preserves_date_filter_and_unknown_dates(self):
        c = self.judge()
        path = "/api/impact/calendar"
        page = c.get(path + "?on=2026-12-25&room=AB&view=year").raise_for_status().text
        self.assertIn("Holiday · 0 classes", page)
        self.assertIn("Christmas", page)
        self.assertIn("on=2026-12-25&amp;view=month&amp;room=AB", page)
        self.assertIn("Class count unavailable", c.get(path + "?on=2027-12-25").text)
        self.assertIn("aria-current", c.get(path).text)
        multi = c.get(path + "?on=2026-08-26").text
        self.assertIn("Course Registration of BE V Semester", multi)
        self.assertIn("Ed Milad", multi)
        date_targets = re.findall(r'href="\?on=(2026-\d\d-\d\d)&amp;view=year&amp;room=AB#selected"', page)
        self.assertEqual(len(set(date_targets)), 365)
        self.assertIn("tabindex", page)
        self.assertIn("companion.js", page)
        self.assertIn("text/javascript", c.get("/api/impact/companion.js").headers["content-type"])
        self.assertEqual(c.get(path + "?on=2026-02-30").status_code, 422)
        self.assertNotIn("<abc>", c.get(path, params={"room": "<abc>"}).text)
