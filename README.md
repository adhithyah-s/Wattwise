# WattWise · Campus energy operations

[![CI](https://github.com/adhithyah-s/Wattwise/actions/workflows/ci.yml/badge.svg)](https://github.com/adhithyah-s/Wattwise/actions/workflows/ci.yml) · 260+ tests · `pip-audit`: no known vulnerabilities

> **A campus wastes most energy not through inefficient equipment but through rooms left powered after the timetable says they're empty. The hard part is switching them off without ever stranding a person.**

## Demo reliability and campus pilot

- [Sign-in fixes, packaging and concurrent-use results](docs/RELIABILITY_AND_RELEASE.md) cover both packaged demo roles, conflicting saves and an isolated 50-user PostgreSQL check.
- [Two-room field pilot](docs/CAMPUS_PILOT.md) explains **Optimization → Campus pilot** in an analyst account, the required device inputs, evidence download and independent comparison. No physical savings have been verified.
- The annual dashboard amount is an upper scenario using simulated after-class loads. **Optimization → What-if simulator** lets you vary the recovered share from 0% to 100% and see the resulting cost, emissions and payback.

## What's new in v3.6

- **Campus twin** (Dashboard → Campus twin): a live floor plan coloured by each room's state. Click a room for its forecast, waste evidence and a live return-risk what-if; "simulate someone walks in" blocks a pending shutdown; a time scrubber runs the day forward.
- **One real meter, end to end** (Dashboard → Real meter): real 15-minute readings from La Trobe University meter 5 (UNICON open dataset, 8,272 intervals) are replayed onto the simulation clock and pass through ingestion checks, a LightGBM forecast trained only on past stored readings (split-conformal 80% interval), an after-hours waste flag and a priced setback plan. On the held-out week before the demo day the forecast error is 16.0 kW against 22.2 kW for same-time-last-week (27.9% lower) and the calibrated 80% interval covers 90%. Being a replay, it claims no saving. `POST /api/ingest/real-meter` and `scripts/replay_real_meter.py` stream further readings.
- **Tonight's list** (Optimization): the facilities manager's daily view, ranked by ₹ saved, with CSV and email-draft export of work orders.
- **Time-of-day tariff and hourly carbon**: each plan also shows its saving at a KERC-style time-of-day price (+₹1 peak 06–10 and 18–22, −₹1 at night) and an hourly carbon shape around the CEA average (assumptions, `backend/app/tod.py`).
- **Ask about the numbers** (Overview): a read-only question box. Fixed patterns over stored numbers, no language model; unsupported questions get the supported list.
- **Front page framing**: the headline (₹2.75 lakh and 27.8 t CO₂ a year for a campus like BMSIT&M, from simulated history), the operator story, "why not a timer", and the waste-by-cause bar.
- **Responsible AI** and **System & scale** pages, "why this is hard" notes on conformal intervals, CP-SAT and return-risk learning, and a **Demo mode** button (reset, run to 16:30, open the twin).
- **Security and operations**: per-client read rate limit, a retention purge of raw ingested data (`WATTWISE_RETENTION_DAYS`, default 400), `pip-audit` (no known vulnerabilities) and the test suite in GitHub Actions, and `docker compose up --build` for WattWise on PostgreSQL.

Round 2 prototype for Code Red 2026 PS-09, "Sustainable Smart Campus Operations". Use **Create account** for an analyst workspace with your own rooms and readings. Use **Login** with the demo credentials to explore the simulated campus.

## Analyst accounts

- Add an email, password, campus name and rooms. Save the recovery code displayed on signup. The campus editor asks for your password again after ten minutes.
- Choose timetable estimates, a room sensor or a readings CSV for occupancy. You can also enter a count manually. A measured count stays current for 30 minutes. A room with no timetable needs a measured count to identify waste.
- To connect a device, issue a key for that room. Send JSON to `POST /api/campus/readings` with the `X-Device-Key` header. Use `interval_end` with an explicit time zone and one or both of `occupants` and `kw`. Average power must cover a completed quarter-hour. Count-only samples can arrive independently.
- Weather is optional. Supply campus latitude and longitude, fetch weather and save, or enter a one-time temperature. The server requests current conditions and hourly temperatures from Open-Meteo. No weather key is required from the analyst. Saved locations refresh on use, with a 15-minute cache and shorter retries after a failure.
- Forecasts use each room’s meter history, timetable and calendar. Weather appears separately. Each room needs 192 consecutive quarter-hour readings ending at the latest campus meter interval for LightGBM. If all 96 matching intervals from last week exist, they can supply a fallback. The forecast starts after the latest campus reading.
- To record an analyst decision, send the flag’s room, decision, UTC interval end (as `interval_end`) and `reading_revision` to `POST /api/account/actions`. For `switched_off`, supply the names of all suggested devices as `equipment`. Use `dismissed` to mark a flag as legitimate use. On HTTP 409, refresh the workspace and review the flag again.
- Analyst decisions record human actions. Net savings compare pre-action power with complete 15-minute readings up to the next class, another switch-off in the room or four hours. Higher demand reduces the estimate. Gaps are reported separately.

See the [QA report](docs/CAMPUS_QA_2026-12-13.md) for two CSV fixtures and expected totals.

## Demo campus

The demo has three main views.

1. **Forecasting**: a next-day forecast of 96 fifteen-minute intervals per room from per-room LightGBM models, compared with a same-room, same-time weekly baseline and held-out MAE, with TreeSHAP explanations and predicted waste windows.
2. **Optimization**: an enumerated planner compares *keep running*, *defer 15 min* and *shut down now* over one horizon. Occupied rooms and essential equipment are protected. The server rechecks the room and equipment at approval. A deferred shutdown gets another check at the next interval boundary. Only intervals after execution count toward simulated savings.
3. **Dashboard**: current demand, energy today, estimated and measured savings, waste flags with evidence, room drill-down, upcoming classes, calendar events and the charts.

BMS Institute of Technology & Management (BMSIT&M) is the sample college. The timetable and calendar records come from the college's published PDFs and include their source links. The demo simulates meter readings, occupancy, forecast weather inputs, equipment telemetry and savings. The current weather card uses Open-Meteo.

## Run

On Windows, the easiest way is to open this folder in File Explorer, type `run.bat` in the address bar and press Enter. It creates the Python environment, installs the requirements, starts the server and opens the browser. The frontend is already built.

To run it by hand instead (requires Python 3.13+, plus Node.js 22+ if you rebuild the frontend):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
```

On macOS/Linux use `.venv/bin/python` and `npm --prefix frontend ...`. Open http://127.0.0.1:8765.

## Demo admin account (prototype)

| Field | Value |
| --- | --- |
| Display name | Ananya Rao (fictional) |
| Campus ID | `BMSIT-DEMO-ADMIN-01` |
| Role | Campus Facilities Administrator |
| Password | `WattWise-Demo-2026` |

The account is stored in `config/admins.json` as a salted PBKDF2-SHA256 hash. It is not in the frontend source. To change the password or add an admin, run:

```powershell
.\.venv\Scripts\python.exe -m backend.app.auth --campus-id BMSIT-DEMO-ADMIN-01 --name "Ananya Rao"
```

Set `WATTWISE_ADMINS_FILE` to use a different account file. Other settings are `WATTWISE_SESSION_IDLE_MINUTES` (default 30), `WATTWISE_SECURE_COOKIE=1` behind HTTPS, and `WATTWISE_DB`.

How the login works:
- A Campus ID is accepted only together with the right password, and only for the Campus Facilities Administrator role. Student and unknown IDs get the same generic error. There are no student accounts or student pages.
- Sessions live on the server. The cookie is HttpOnly and SameSite=Strict. Sessions expire after 30 minutes idle or 8 hours in total. Logging out deletes the session.
- Demo campus data requires an admin login. Signup, recovery and the weather preview are available before login. Analyst workspaces use separate accounts. Approvals, reject, reset, advance and occupancy also require the per-session CSRF token. Five failed logins in 15 minutes lock that Campus ID for 15 minutes. The API docs and schema are disabled.
- The login is a prototype. It is not connected to BMSIT&M's identity system.

## Judge walkthrough

1. Choose **Login** on the welcome page and sign in with the displayed demo account.
2. **Dashboard**: click **Reset** in the simulation bar. The clock reads 12:00 IST, Thu 10 Dec 2026. Look at demand (kW), energy today (kWh), the actual vs forecast line, room energy bars, the energy-share doughnut, the equipment stacked bars, room status, upcoming verified classes and calendar events.
3. **Timetable and calendar evidence**: Dashboard → *Class timetable* (filter by department, semester, section, room, weekday or date; each row links to its PDF page) and *Academic calendar* (month and year views).
4. **Forecasting**: issue time, model version, training and evaluation weeks, MAE vs baseline, input contributions, calendar assumptions for the target day, and predicted waste per room.
5. **Lab A waste flag**: click **Advance 15 min** 18 times from noon to reach 16:30. The Dashboard shows the actionable flag with its evidence. Room detail shows 2.4 kW against 0.4 kW idle, with 0 occupants.
6. **Optimization**: the plans are keep running 4.8 kWh, defer 1.3 kWh, and shut down now 0.8 kWh, so the estimated saving is 4.0 kWh. The page also shows the backend check preview and the infeasible cases for Classroom B (occupied) and Server Room C (essential).
7. **Approve**. Estimated savings becomes 4.0 kWh and accumulated savings is 0 kWh. Advance once and accumulated savings is 0.5 kWh at 16:45. Advance seven more times and it reaches 4.0 kWh at 18:30. *Optimization → Action history* traces each interval to the action ID.
8. **Reset**, advance to 16:30, then click **Returning occupant (Lab A)**. The pending shutdown is blocked and Action history records the reason.

## What v3.4 adds

- **Timetable consolidation** (*Optimization → Timetable consolidation*, `GET /api/consolidation`, read-only). On the verified CSE V semester timetable, the most lightly used classroom in each block and day is emptied, but only if every one of its lectures fits into another room of the same block that is free at that time. No other class moves. Labs, activities and two-room entries stay where they are. Result: 3 room-days a week can be kept off by moving 6 lectures, about 43 kWh a semester. The timetable is already tightly packed, so switching rooms off after class matters far more. Every move links to its page in the source PDF.

## What v3.3 adds

- **Role-based access.** There is a new read-only role, *Campus Facilities Viewer*. A demo viewer is `BMSIT-DEMO-VIEWER-01` / `WattWise-Viewer-2026` (fictional, prototype only). Viewers see every page and can use the what-if and schedule tools. The server refuses approvals, rejections and simulation changes from a viewer (403), and the browser shows the account as a read-only viewer. Administrators are the approvers. Analyst accounts see only their own campus.

## What v3.2 adds

- **Campus switch-off schedule** (*Optimization → Campus schedule*, `GET /api/campus-plan`, read-only). A constraint program solved with **OR-Tools CP-SAT**. For every room whose classes have ended, it picks one 15-minute boundary for switching off non-essential, shutdown-permitted equipment, or keeps it running.
  - Objective: minimise energy cost while the equipment is on, with an optional 18:00–22:00 time-of-day surcharge, plus P(someone returns after the switch-off) × the comfort penalty.
  - Constraints: one choice per room; at most N switch-offs per slot, for the facilities staff round; the exclusion list and occupied rooms are never switched; nothing is switched before the last class ends.
  - At 13:00 IST with one staff round, it schedules CVR 411C at 13:00 and Room 402 at 13:15. With two rounds, both switch off at 13:00.
- OR-Tools is optional (`requirements-optimizer.txt`, installed by `run.bat`). It is kept out of `requirements.txt` so the hosted bundle stays small. Without it, a labelled greedy fallback runs.

## What v3.1 adds

- **Waste by cause** (*Dashboard → Waste & anomalies*). Load above idle in an empty room over the last 7 days, per room, split into four causes: after the last class, before the first class, scheduled class with the room empty, and weekend or holiday. The split comes from the timetable and calendar.
- **Anomaly detection.** Forecast-residual detection over the last 24 hours. An interval is flagged when the metered load is outside both the room's 80% band and ±3 × its held-out RMSE. Anomalies are labelled above forecast during class, above forecast with no class, or below forecast (a possible meter fault or outage).
- **Campus heatmap.** Average kW per room and hour of day over the last 7 days.
- **Work orders.** Drafted from fixed templates, without an LLM: one per pending or executed action, and one per room with recurring waste, each with a suggested fix for its main cause. Nothing is sent.
- **Brick Schema export** (`GET /api/brick`, JSON-LD). Rooms, meters, occupancy counters and equipment, with the essential and permission flags that make up the exclusion list.
- **Calibrated intervals.** Split-conformal calibration (CQR) on the week before the held-out week widens each room's 80% band. Held-out coverage moves from 70–78% to 75–84%.
- **Next-24-hour campus peak** on the Forecasting page, with an 80% range from campus-total errors in the held-out week and the kVA value.

## What v3.0 adds

- **Ablation on the Forecasting page.** The same LightGBM setup is retrained without the timetable and academic calendar. On the held-out week, campus MAE rises from 0.46 to 0.66 kW (about 44% worse) and CV-RMSE from 10.5% to 18.6%. The data is simulated from that timetable, so this shows that the pipeline uses the schedule, not real-world accuracy.
- **Savings with a confidence range.** Each recommendation shows its expected saving and a range. For Lab A this is 3.7 kWh expected, with a range of 3.5–4.0 kWh. The low end assumes the return risk is at the upper 90% bound that the room's history supports (Beta posterior). The high end assumes nobody returns.
- **Comfort-impact score.** Each plan is rated None, Low, Moderate or High from the expected minutes someone waits for switched-off equipment to restart.
- **Exclusion list.** Essential equipment and equipment without shutdown permission are now labelled as the exclusion list.
- **What-if simulator** (*Optimization → What-if simulator*, `GET /api/what-if`, read-only). Sliders for room, return risk, tariff, comfort penalty and horizon re-run the planner live. With a return risk of 60%, the decision for Lab A changes to Keep running.
- **Campus business case.** Sliders for the number of similar labs and classrooms and the kit cost per room give the annual kWh, ₹ and CO₂, and the payback period. With the defaults (40 labs, 150 classrooms, ₹6,000 per room) the payback is about 50 months.
- **Peak demand.** The next-24-hour campus peak in kW and kVA, the peak if every predicted waste interval were switched off, and the monthly maximum-demand charge. In the demo, the peak falls during classes, so after-hours switch-offs save energy charges but not demand charges. The demand charge (₹350/kVA a month) and the kit cost are placeholder assumptions in `backend/app/config.py`.
- 83 tests, including 12 new ones in `tests/test_v3_features.py`. The worked Lab A numbers are unchanged.

## What v2.1 adds (after the jury review)

- **Cost and CO₂ everywhere.** Each saving is shown in kWh, ₹ and kg CO₂. The defaults are ₹7.20/kWh (KERC FY 2025-26 HT-2(c)(ii) energy charge) and 0.727 kg CO₂/kWh (CEA CO₂ Baseline Database v20.0), and both can be changed (`backend/app/config.py`). The Dashboard also shows a campus-wide yearly extrapolation with every assumption listed.
- **Planner with risk.** The planner picks the plan with the lowest expected cost: energy plus the chance that someone returns to switched-off equipment, multiplied by a comfort penalty. The return chance is measured from the room's history. A sensitivity table shows Shut down, Defer and Keep each winning under different return behaviour. Property tests check that the selection is always the minimum, savings are never negative and essential load is always kept.
- **Honest forecasting evaluation.** The synthetic data now includes seeded noise and unmodelled behaviour. Evaluation uses 3-fold rolling-origin cross-validation and reports MAE, RMSE, CV-RMSE and sMAPE against the baseline. Forecasts carry 80% prediction intervals with measured coverage. There is a leakage test, and the circularity of synthetic evaluation is stated in the UI and in [MODEL_CARD.md](MODEL_CARD.md).
- **Real-data path.** `POST /api/ingest/readings` accepts CSV or JSON with a per-device key or an admin session. It validates units, quarantines bad rows with a reason, is idempotent, rejects identifying fields, and feeds a report on Dashboard → Data quality. Ingested readings are stored and checked, but they do not yet change the dashboard, forecasts or planner, which still run on the simulated meters (tested end to end on 11 Dec 2026, see docs/INGESTION_TEST.md). See [examples/](examples/README.md) for a sample CSV, curl commands and an ESP32 client.
- **Scale.** `python -m scripts.benchmark` measures training, forecasting and API latency for 100 and 1,000 rooms. Results are in [docs/BENCHMARK.md](docs/BENCHMARK.md).
- **Hardening.** Responses now carry CSP and related security headers. The cookie is Secure automatically over HTTPS. Login throttling is stored in the database and limited per ID and per address, and expired sessions are purged. See [PRIVACY_AND_SECURITY.md](PRIVACY_AND_SECURITY.md).
- **Data verification.** A sample of timetable rows and calendar events was re-checked against the PDFs: [docs/VERIFICATION_LOG.md](docs/VERIFICATION_LOG.md).

## How college data is used

- `scenarios/bmsit/` holds the imported records and `sources.json` (source URLs, retrieval date, method and coverage). The CSE V semester sheets (all 15 sections) and the EEE V semester sheet are imported, along with the B.E. V semester 2026-27 (Odd) Calendar of Events. Faculty names on the sheets are deliberately not imported. The other 35 timetable PDFs and other calendars are listed as not imported, and the app says so instead of inventing schedules.
- Four rooms are driven by the verified timetable: Lab-CR-202 (CSE 5A), EAB-206 (CSE 5J), CVR 411C (CSE 5D/E/F labs) and Room 402 (EEE V). Their scheduled intervals set the simulated occupancy and equipment windows, and they feed the forecast's `timetable_scheduled` feature.
- The calendar gates every room. Holidays and dates outside the term have no scheduled use. Forecast features include `instructional_day` and `assessment_day`. Computer Lab A, Classroom B and Server Room C keep their demo-scenario schedules, which are labelled as such, so the worked Lab A numbers are preserved.

## Model and records

The backend generates seven weeks of reproducible simulated readings before the demo day. Each room's LightGBM model trains on five weeks and is evaluated on the final held-out week against the weekly baseline. Inputs are weekday, time of day, timetable scheduled use, instructional day, assessment day, the temperature forecast, and the load one week earlier. Observed occupancy and measured weather are never inputs. SQLite stores runs in `runtime/wattwise.sqlite3`. Reset starts an isolated run. A database from v1 is replaced automatically with a fresh run on first start.

## Verify

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The regression suite covers analyst signup, occupancy, device readings, forecast coverage, weather, conflicting updates and the following demo features.
- unauthenticated reads and actions, forged cookies, CSRF, session expiry, logout and throttling;
- student, unknown and Campus-ID-only logins;
- the 96-interval forecast and its explanations;
- the 4.8 / 1.3 / 0.8 kWh comparison and the 0.5 → 4.0 kWh measured savings;
- the returning-occupant block, protected rooms, expiry and stale evidence;
- sourced timetable and calendar records, including holidays and months with no data;
- planner properties and sensitivity, forecast cross-validation, intervals and leakage;
- ingestion idempotency, validation and privacy, security headers, and throttling that survives a restart.

See [the V1 structure](./WATTWISE_PROTOTYPE_STRUCTURE_V1.md) for the original component plan.
