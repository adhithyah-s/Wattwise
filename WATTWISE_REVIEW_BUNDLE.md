# WattWise v2.1 review bundle

Every text source file of the prototype, preceded by the reviewer guide. Screenshots are in the review-pack zip (docs/walkthrough).

---

## FILE: REVIEW_GUIDE.md

````markdown
# WattWise v2: reviewer guide for an independent jury

You are reviewing a Round 2 hackathon prototype for **Code Red 2026, PS-09 "Sustainable Smart Campus Operations"**. Be critical. Check every claim below against the code, the data files and the screenshots. Report anything that is wrong, missing, misleading, insecure or weak. Do not take this guide's claims as true without checking them.

## 1. What the brief required (summary of the team's own brief)

- **Mandatory deliverables, visibly working:** (1) Forecasting of campus energy demand, (2) Optimization that compares feasible actions and shows their effects, and (3) a Dashboard that brings together data, evidence, recommendations and results. A static UI or a plain LLM wrapper is insufficient.
- **Access:** a Welcome page with only "Login with Campus ID", then an Admin Login page (Campus ID + password). Every other page and every operational API needs an authenticated admin session. Unauthenticated users get no campus data. Knowing a Campus ID alone must not authenticate. Seed a fictional admin: Ananya Rao, `BMSIT-DEMO-ADMIN-01`, Campus Facilities Administrator. Credentials live outside the frontend source. Role checks and authentication run on the server for approvals, reset and simulation controls. Provide logout and session expiry. Label it as a prototype. No student accounts or pages.
- **College sample (BMSIT&M):** a searchable timetable (department, semester, section, room, weekday, subject, period times) imported from the college's published timetables, and month and year calendar views from its published calendars. Each record stores its source link, academic year, effective date and verification status. Say when nothing verified exists, and never invent official schedules. The timetable and calendar must be real inputs (occupancy and demand; holidays, assessments and term dates feed forecasting). Simulated values must be labelled "Simulated".
- **Navigation and design:** a translucent taskbar with exactly three primary menus (Dashboard, Forecasting, Optimization). Timetable, calendar, rooms, equipment and action history are secondary views. The admin name and logout are utility controls. Design direction: "Atmy Communications Studio style". Superdesign was requested.
- **Dashboard:** demand in kW, energy today in kWh, estimated and accumulated savings, waste flags, room statuses, upcoming classes and calendar events, filters, room drill-down, and IST timestamps with the simulation clock. Charts: a line chart of actual vs forecast; several grouped or stacked bar charts (room demand, equipment use, plan comparisons); a pie or doughnut of energy share; tables for timetable, equipment, recommendations and interval savings. Charts update with the simulation, have legends and exact values, and distinguish kW from kWh.
- **Forecasting:** a next-day forecast of 96 × 15-minute predictions per room, actual vs predicted, a same-room same-time weekly baseline, issue time, model version, training and evaluation periods, and held-out MAE. Explain how the timetable, calendar, weather and past load contribute. No future observed data as input. Predict likely waste, with evidence: scheduled use, occupancy, meter values, expected idle load and freshness.
- **Optimization:** compare at least three plans over the same horizon (leave running, defer, switch off now) with predicted energy, savings, constraints and why the chosen plan is feasible. Protect occupied rooms and essential equipment. Require explicit approve or reject, and revalidate occupancy, freshness, permissions and expiry on the backend. Scenarios: Lab A (workstations left on, shutdown after two empty intervals), Classroom B (occupied after the timetable ends), Server Room C (essential), and a returning occupant who blocks the Lab A shutdown. Worked numbers: 4.8 / 1.3 / 0.8 kWh, estimate 4.0 kWh, 0.5 kWh after the first interval and 4.0 kWh after eight. Keep estimated and measured savings separate, and trace every saving to an action and a meter interval.
- **Technical:** extend the existing React/Vite frontend and FastAPI backend. Keep reset, advance 15 minutes and returning occupant for admins. Handle loading, errors, missing source records, stale readings, protected loads and blocked decisions.

The official challenge page is https://www.codered26.xyz/tracks/track-5/problems/ps-9. Its rubric weights are problem understanding 15%, innovation 20%, technical implementation 25%, business or user impact 20%, responsible AI, security and privacy 10%, and demo and scalability 10%.

## 2. Where to look

| Area | Files |
| --- | --- |
| Auth, sessions, CSRF, throttling | `backend/app/auth.py`, `config/admins.json`, the `require_admin` dependency in `backend/app/main.py` |
| API routes | `backend/app/main.py` (all under `/api`; docs disabled) |
| College data import | `backend/app/college.py`, `scenarios/bmsit/*.txt`, `calendar_be_5.json`, `sources.json` |
| Simulation (rooms, occupancy, equipment, meters) | `backend/app/simulator.py`, `scenarios/floor.json` |
| Forecasting, explanations, predicted waste | `backend/app/forecasting.py` |
| Detection, planning, approval, measurement | `backend/app/detection.py`, `planner.py`, `actions.py`, `agent.py` (template explanation, no LLM) |
| Storage | `backend/app/storage.py` (SQLite) |
| Frontend | `frontend/src/main.jsx` (routing, auth gate, taskbar, simulation bar), `pages/*.jsx`, `components/charts.jsx` (hand-written SVG charts), `style.css`, `frontend/DESIGN.md` |
| Tests | `tests/test_walkthrough.py`, `tests/test_security_and_demo.py`, `tests/test_improvements.py` (30 tests) |
| v2.1 additions | `backend/app/config.py` (₹, CO₂), `planner.py` (expected cost, sensitivity), `ingestion.py`, `scripts/benchmark.py`, `MODEL_CARD.md`, `PRIVACY_AND_SECURITY.md`, `docs/VERIFICATION_LOG.md`, `docs/BENCHMARK.md`, `examples/` |
| Screenshots of the walkthrough | `docs/walkthrough/01-welcome.png` … `12-mobile.png` |
| Setup | `README.md`, `run.bat` |

## 3. Claims to verify (traceability)

| # | Claim | How to check |
| --- | --- | --- |
| A1 | Every `/api` route except login and logout depends on `require_admin` | Read `main.py`; `test_no_campus_data_without_session` |
| A2 | Unauthenticated POSTs change nothing | `test_no_actions_without_session` |
| A3 | Student, unknown and Campus-ID-only logins fail with a generic error | `test_student_unknown_and_id_only_logins_fail` |
| A4 | State-changing calls need the CSRF header | `test_controls_require_csrf_token` |
| A5 | Sessions expire (30 min idle, 8 h absolute); logout deletes the server session | `auth.py`, `test_session_expires` |
| A6 | Password stored only as a PBKDF2 hash outside the frontend | `config/admins.json`; grep the frontend for the password (it should not appear) |
| C1 | Timetable rows transcribed from the BMSIT&M PDFs, each with source, page, academic year, effective date and status | `scenarios/bmsit/timetable_cse_5.txt` against https://bmsit.ac.in/img/pdf/timetable/5cse.pdf (15 pages) and `timetable_eee_5.txt` against `.../5eee.pdf` |
| C2 | Calendar events match https://bmsit.ac.in/admin/photo/announcement/197.pdf | `calendar_be_5.json` |
| C3 | Missing data is reported, not invented | `college.month_view`; `test_college_records_are_sourced` (March 2027 shows "No verified…") |
| C4 | Timetable drives occupancy and equipment for 4 rooms; calendar gates all rooms | `simulator.sessions`, `equipment_window`, `occupancy`; `test_timetable_drives_occupancy` |
| F1 | 96 predictions per room; train and test weeks don't overlap; evaluation ends at or before issue time | `forecasting.train`, `save`; `test_forecasting_demo` |
| F2 | Features exclude observed occupancy and observed weather | `forecasting.features` uses `forecast_temperature`, not `temperature` |
| F3 | TreeSHAP contributions grouped into timetable, calendar, weather, past load and time of day | `forecasting.contributions` |
| O1 | Plans come to 4.8 / 1.3 / 0.8 kWh; estimate 4.0 | `planner.compare`; `test_savings_demo` |
| O2 | Approval re-runs 5 backend checks; any failure blocks and is recorded | `actions.revalidate`, `decide` |
| O3 | Savings 0.5 kWh after 1 interval and 4.0 after 8, each row keyed to the action ID and interval | `actions.measure`, `savings` table; `test_savings_demo` |
| O4 | Returning occupant blocks the pending action with a recorded reason | `test_returning_occupant_blocks` |
| D1 | Taskbar has exactly three primary menus | `main.jsx` `MENUS` |
| D2 | Line, grouped bar, stacked bar and doughnut charts use API data and refresh after each advance | `Dashboard.jsx`, `charts.jsx`, `revision` refresh in `main.jsx` |

Run the tests with `python -m unittest discover -s tests -v` from the project folder after installing `requirements.txt`.

## 3b. Fixes made after the first jury review (verify each)

1. ₹ and CO₂ on every saving, plus a campus-wide yearly extrapolation with its assumptions: `config.impact`, `main.campus_extrapolation`, `test_cost_and_co2_everywhere`.
2. The planner uses expected cost with a return probability from history and a comfort penalty, and each of the three plans can win: `planner.sensitivity`, `test_every_plan_can_win`, `test_property_selection_is_minimum_and_savings_non_negative`.
3. Noise in the synthetic data, 3-fold rolling-origin CV, RMSE, CV-RMSE, sMAPE, 80% intervals with measured coverage, and a leakage test. Circularity is stated: `forecasting.train`, `test_forecast_evaluation_reports_cv_and_intervals`, `test_no_leakage_from_observed_data`.
4. An ingestion API with per-device keys, quarantine, idempotency and privacy rejection, plus a data-quality report, an ESP32 example and a measured 100/1,000-room benchmark: `ingestion.py`, `Ingestion` tests, `docs/BENCHMARK.md`.
5. Security headers, a Secure cookie on HTTPS, throttling stored in the database (per ID and per address), and session purge: `SECURITY_HEADERS`, `auth._throttled`, `test_throttle_survives_restart`.
6. Re-verification of a timetable and calendar sample: `docs/VERIFICATION_LOG.md`.
7. Bar labels rotate on narrow screens: `charts.jsx` (`narrow`).

## 4. Known limitations, stated by the builder

1. Only CSE V semester (15 sections) and EEE V semester timetables, and the B.E. V semester calendar, are imported. The other 35 timetable PDFs and the other calendars are listed as not imported. The PDFs are scans, so transcription was done by reading page images and could contain errors.
2. The calendar is marked "Tentative" by the college. Saturdays shaded red on it without a label are treated as working days. Semester-end exam dates aren't printed, so they aren't modelled.
3. Activities whose location isn't stated on a sheet (placements, library, sports, projects, IIC, yoga) are listed but not counted as room occupancy.
4. Computer Lab A, Classroom B and Server Room C keep demo-scenario schedules (labelled as such) to preserve the worked numbers. Only four timetable rooms use verified schedules.
5. All meters, occupancy, weather, telemetry and savings are synthetic. The MAE figures describe that synthetic data.
6. Superdesign wasn't available and no "Atmy Communications Studio" reference was supplied. The style is an interpretation.
7. The login is a prototype, not BMSIT&M SSO. The throttle is in memory, so a restart clears it.
8. The Vercel deployment script was updated but hasn't been tested. TreeSHAP explanations need native LightGBM, so they aren't available in the exported hosted model.
9. Bar-chart labels truncate on narrow phones. There is no dark mode.
10. Planner horizons for non-actionable rooms use a fixed 2 hours (Server Room C runs to midnight).
11. Forecast evaluation is still on synthetic data, so it partly measures recovery of the generator. Interval coverage is about 70–78% against a nominal 80%.
12. Ingested device data is validated and stored, but the demo forecasts and planner still run on the simulated meters. This was tested end to end: `docs/INGESTION_TEST.md`.
13. The planner enumerates three single-room plans exactly. There is no MILP or CP-SAT solver for coupled multi-room or tariff scheduling, and no AC setpoint optimisation.
14. The tariff (₹7.20/kWh) comes from a secondary summary of the KERC order and excludes fixed and demand charges. The comfort penalty (₹50 per return) is an assumption. The campus extrapolation depends on assumed room counts.
15. There is no pip-audit run, no read-rate limiting, no data-retention job, and no Docker or PostgreSQL.

## 5. What the review should produce

1. A verdict per mandatory deliverable (Forecasting, Optimization, Dashboard): does it fully work, partly work or fail, with evidence.
2. A requirement-by-requirement check of section 1, marked met, partly met or not met, with file and line references.
3. Security review: auth bypasses, data leaks before login, CSRF, session handling, credential storage and anything else.
4. Data integrity: spot-check at least 10 timetable rows and 10 calendar events against the source PDFs, and say whether anything looks invented or mislabelled.
5. Modelling critique: leakage, the validity of the evaluation, the waste-prediction definition, and the planner's realism.
6. UX and design critique from the screenshots: readability, chart correctness (units, legends, exact values) and responsiveness.
7. A scored estimate against the official rubric, then the top 10 fixes ranked by impact on a judge demo.
````

---

## FILE: README.md

````markdown
# WattWise · Campus energy operations (admin prototype, v2)

Round 2 prototype for Code Red 2026 PS-09, "Sustainable Smart Campus Operations". WattWise is an admin-only operations tool with three working deliverables:

1. **Forecasting**: a next-day forecast of 96 fifteen-minute intervals per room from per-room LightGBM models, compared with a same-room, same-time weekly baseline and held-out MAE, with TreeSHAP explanations and predicted waste windows.
2. **Optimization**: an enumerated planner compares *keep running*, *defer 15 min* and *shut down now* over one horizon. Occupied rooms and essential equipment are protected. Admin approval is revalidated on the server.
3. **Dashboard**: current demand, energy today, estimated and measured savings, waste flags with evidence, room drill-down, upcoming classes, calendar events and the charts.

BMS Institute of Technology & Management (BMSIT&M) is the sample college. The timetable and calendar records come from the college's published PDFs and include their source links. **Meter readings, occupancy, weather, equipment telemetry and savings are simulated**, and the UI labels them "Simulated".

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
- Every `/api` endpoint except login and logout needs a valid admin session. Without one, the API returns 401 with no campus data. Approvals, reject, reset, advance and occupancy also require the per-session CSRF token. Five failed logins in 15 minutes lock that Campus ID for 15 minutes. The API docs and schema are disabled.
- The login is a prototype. It is not connected to BMSIT&M's identity system.

## Judge walkthrough

1. **Welcome**: shows only "Login with Campus ID". **Admin Login**: sign in with the demo account.
2. **Dashboard**: click **Reset** in the simulation bar. The clock reads 16:00 IST, Thu 10 Dec 2026. Look at demand (kW), energy today (kWh), the actual vs forecast line, room energy bars, the energy-share doughnut, the equipment stacked bars, room status, upcoming verified classes and calendar events.
3. **Timetable and calendar evidence**: Dashboard → *Class timetable* (filter by department, semester, section, room, weekday or date; each row links to its PDF page) and *Academic calendar* (month and year views).
4. **Forecasting**: issue time, model version, training and evaluation weeks, MAE vs baseline, input contributions, calendar assumptions for the target day, and predicted waste per room.
5. **Lab A waste flag**: click **Advance 15 min** twice to reach 16:30. The Dashboard shows the actionable flag with its evidence. Room detail shows 2.4 kW against 0.4 kW idle, with 0 occupants.
6. **Optimization**: the plans are keep running 4.8 kWh, defer 1.3 kWh, and shut down now 0.8 kWh, so the estimated saving is 4.0 kWh. The page also shows the backend check preview and the infeasible cases for Classroom B (occupied) and Server Room C (essential).
7. **Approve**. Estimated savings becomes 4.0 kWh and accumulated savings is 0 kWh. Advance once and accumulated savings is 0.5 kWh at 16:45. Advance seven more times and it reaches 4.0 kWh at 18:30. *Optimization → Action history* traces each interval to the action ID.
8. **Reset**, advance twice, then click **Returning occupant (Lab A)**. The pending shutdown is blocked and Action history records the reason.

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

29 tests cover:
- unauthenticated reads and actions, forged cookies, CSRF, session expiry, logout and throttling;
- student, unknown and Campus-ID-only logins;
- the 96-interval forecast and its explanations;
- the 4.8 / 1.3 / 0.8 kWh comparison and the 0.5 → 4.0 kWh measured savings;
- the returning-occupant block, protected rooms, expiry and stale evidence;
- sourced timetable and calendar records, including holidays and months with no data;
- planner properties and sensitivity, forecast cross-validation, intervals and leakage;
- ingestion idempotency, validation and privacy, security headers, and throttling that survives a restart.

See [the V1 structure](./WATTWISE_PROTOTYPE_STRUCTURE_V1.md) for the original component plan.
````

---

## FILE: MODEL_CARD.md

````markdown
# Model card: WattWise day-ahead room demand forecaster

**Version:** `lightgbm-v2-timetable-calendar`. One LightGBM regressor per room, plus 10th and 90th percentile quantile models for an 80% prediction interval.

## Intended use
WattWise forecasts the next 96 fifteen-minute intervals (24 h) of average power (kW) per room. The forecast is used to plan operations and to flag intervals where load above idle is expected while the timetable schedules no use ("predicted waste"). It is not for billing or safety-critical control. Every action needs admin approval.

## Inputs (all known at issue time)
- Weekday and time of day.
- `timetable_scheduled`: from the verified BMSIT&M timetable for timetable rooms, or the labelled demo scenario schedule.
- `instructional_day` and `assessment_day`: from the verified B.E. V semester calendar.
- `temperature_forecast`: simulated.
- `load_week_ago`: observed load in the same room at the same time one week earlier.

Observed occupancy and measured weather are **never** inputs. The test `test_no_leakage_from_observed_data` changes both, and also inserts "future" readings, and checks that the predictions are identical.

## Training and evaluation data
There are seven weeks of **synthetic** 15-minute data. Week 1 provides lags only. Training uses weeks 2–6 and the final week is held out. Rolling-origin evaluation uses the last three weeks: each test week is forecast by a model trained only on earlier weeks. The baseline is seasonal-naive (same room, same time last week).

Run `python -m unittest tests.test_improvements -v`, or open the Forecasting page, to reproduce the metrics. They are computed when the server starts and are never hard-coded. Reported metrics are MAE, RMSE, CV-RMSE and sMAPE per room, each against the baseline, plus campus-total metrics for each fold and the empirical coverage of the 80% interval.

## Known limits and risks
- **Circularity.** The synthetic load is generated from the same timetable, calendar and temperature functions that the model uses as features. Seeded noise, random "left-on" behaviour and occasional unmodelled spikes are added, but the errors still mostly measure how well the model recovers the generator. Real-world accuracy is unknown until it is evaluated on metered data (via `/api/ingest/readings`) or a public dataset such as Building Data Genome 2.
- **Interval calibration.** Interval coverage is about 70–78% against a nominal 80%, so the intervals are slightly too narrow. Conformal calibration would fix this.
- **Calendar.** Only the B.E. V semester calendar is imported. Other programmes' holidays and exams are not modelled. Semester-end exam dates are not printed in the source.
- **Rooms.** There are 7 rooms. Four use verified timetables and three are demo scenarios. Equipment ratings are assumptions.
- **Failure modes.** Unannounced events, such as a guest lecture or a power cut, are not represented. A missing lag (a week-old gap) leaves the model running on calendar and timetable alone.
- **Explanations.** TreeSHAP contributions need native LightGBM, so they are unavailable in the exported hosted model.

## Planner (optimization)
The planner enumerates three plans: shut down now, defer 15 min and keep running. Each is scored by **expected cost**: expected kWh × tariff, plus P(someone returns to switched-off equipment) × comfort penalty. The return probability comes from the room's history and is Laplace-smoothed. The enumeration is exact, which is enough for three plans per room. A MILP or CP-SAT solver would be the next step for coupled multi-room or tariff-window scheduling. Hard constraints, applied before scoring and re-checked on the backend at approval, are:
- the room is unoccupied;
- the equipment is non-essential;
- the equipment has shutdown permission;
- the evidence is fresh;
- the recommendation has not expired.

The `sensitivity` table shows that each of the three plans wins under different return behaviour.
````

---

## FILE: PRIVACY_AND_SECURITY.md

````markdown
# Privacy and security

## Data collected
- **Occupancy:** aggregate counts per room and 15-minute interval only. The ingestion API rejects any row with fields beyond `room, interval_end, kw, occupants, temperature_c`, so MAC addresses, device IDs, images or names cannot be submitted. A Wi-Fi-based counter must hash and discard identifiers on the device and send only the count.
- **Timetable and calendar:** published institutional records. Faculty names printed on the sheets are deliberately not imported.
- **Accounts:** one fictional admin. The Campus ID, display name, role and a PBKDF2-SHA256 password hash are stored in `config/admins.json`.

This follows the data-minimisation principle of India's Digital Personal Data Protection Act, 2023: collect only what the purpose needs. It is a design intent, not a legal compliance claim.

**Retention (planned, not implemented):** keep raw 15-minute measurements for 13 months and aggregate after that. Delete quarantined rows after 30 days. Session rows are already purged on every login.

## Authentication and authorization
- Login takes a Campus ID and password, checked on the server. Only the Campus Facilities Administrator role can sign in. Unknown IDs, student IDs and wrong passwords get the same generic error, and unknown IDs are hashed too so their response timing matches.
- Sessions are random tokens stored as SHA-256 on the server. The cookie is HttpOnly and SameSite=Strict, and is Secure automatically over HTTPS or when hosted. Sessions expire after 30 minutes idle or 8 hours in total. Logout deletes the server session. Expired sessions are purged at login.
- A CSRF token is required on every state-changing admin request.
- Throttling is stored in the database, so it survives restarts. A Campus ID is locked after 5 failures in 15 minutes from any address, and an address after 20 failures across any IDs.
- Devices authenticate with per-device keys, stored as SHA-256 in `config/devices.json`. Each device can write only to the rooms it is registered for.
- Every `/api` route except login, logout and device ingestion requires an admin session. The API docs and schema are disabled.

## Web hardening
- Responses carry Content-Security-Policy (`default-src 'self'`, `frame-ancestors 'none'`), X-Frame-Options DENY, X-Content-Type-Options nosniff, Referrer-Policy no-referrer, Permissions-Policy and COOP. API responses are `no-store`. HSTS is sent over HTTPS.
- All SQL is parameterised. Request bodies are validated by Pydantic or the ingestion validator, and ingestion batches are capped at 2 MB and 5,000 rows.

## Responsible operation
- WattWise never switches equipment on its own. Each recommendation needs an explicit admin approval, which is re-validated on the server (occupancy, freshness, permission, expiry). Every decision, block and expiry is written to the audit log with its actor.
- Occupied rooms and essential loads (servers, cooling, networking, room services) are protected by hard constraints.
- Simulated values are labelled "Simulated" in the UI. Estimates are kept apart from measured simulated savings.

## Known gaps
- The demo credentials and device key are fictional and published in the README. Replace them before any real deployment.
- There is no rate limiting on API reads and no `pip-audit` run in CI. SQLite is single-node. The login is a prototype, not BMSIT&M SSO.
````

---

## FILE: WATTWISE_PROTOTYPE_STRUCTURE_V1.md

````markdown
# WattWise prototype structure · Version 1

Round 2 implementation plan for Team Strikers. This document describes the proposed prototype. The example readings and savings below are simulation fixtures.

## 1. Prototype scope

Build a local web application for a campus facilities operator. The operator sees a 24-hour electricity forecast, investigates unexpected after-hours demand, compares eligible actions, approves one, and tracks the energy saved as the simulation advances. The three submission deliverables are forecasting, optimization and an operations dashboard.

Use one simulated floor, three rooms, a shared clock and 15-minute intervals. Assume three contributors, one demo laptop and simulated equipment controls. Label the data source and simulation time on every operational screen. Live meters, a seven-day forecast, HVAC scheduling, reinforcement learning and multi-campus deployment are later extensions.

| Room | Scenario | Expected behavior |
| --- | --- | --- |
| Computer Lab A | Class ends at 16:00. Workstations remain on after everyone leaves. | Detect the excess load and evaluate a workstation shutdown. Preserve networking power. |
| Classroom B | The timetable says class ended, but a study group stays. | Show the schedule discrepancy and preserve occupied-room services. |
| Server Room C | Nobody is present overnight. Servers and cooling are essential. | Display overnight consumption and protect both loads. |

## 2. Architecture and repository

React reads the FastAPI backend. The backend owns the simulation clock, SQLite records, forecasts, planner and action history. The simulator is the only component that changes simulated equipment states. The same normalized readings contract can later accept a meter adapter.

### Prototype architecture diagram

![WattWise architecture showing the admin demo console and analyst accounts on one FastAPI server, inputs from BMSIT records, the simulator, keyed devices and live weather, the demo pipeline from forecasting to measured savings, data quality, the analyst workspace with occupancy sources, and SQLite storage](./WattWise_V1_Architecture.svg)

[Open the full-size diagram](./WattWise_V1_Architecture.svg)

Follow Lab A through the diagram. At 16:30 the detector has two qualifying readings. The planner compares three actions and the agent presents the evidence in Room detail. When the operator approves, FastAPI passes the decision to `actions.py` for a fresh eligibility check. A returning occupant blocks execution. If the check passes, the simulator switches off the workstations and preserves networking power. At 16:45, Action history can display the first 0.5 kWh saved. The forecast follows a parallel path to the campus overview. The diagram also shows the analyst path: a new account is set up in seven steps, each room's occupancy comes from a fresh sensor, CSV or typed count (otherwise a timetable estimate), and a room that is empty outside its schedule and drawing more than 0.15 kW above idle is flagged.

### Repository layout

```text
scenarios/                     Room inventory, schedules, weather and demo fixtures
backend/app/
  main.py                      API routes and request validation
  storage.py                   SQLite schema, queries and transactions
  simulator.py                 Seed, clock, equipment states and interval readings
  forecasting.py               Baseline, LightGBM, evaluation and saved predictions
  detection.py                 After-hours flags and timestamped evidence
  planner.py                   Feasible actions, energy estimates and ranking
  actions.py                   Approval, execution, audit trail and measurement
  agent.py                     Tool calls and evidence-based explanations
frontend/src/
  pages/                       Overview, Room Detail and Action History
  components/                  Forecast chart, evidence card and simulation controls
  api/                         Shared requests and response types
tests/                         Scenario replay and decision checks
README.md                      Setup, model training, launch and demo reset
```

## 3. Shared data contract

Use stable IDs and timezone-aware timestamps. Display campus time in Asia/Kolkata. Each meter record describes average power over the interval ending at its timestamp. Compute interval energy as average kW × 0.25 hours. Distinguish missing readings from measured zeros.

| Record | Required fields |
| --- | --- |
| Room | ID, name, room type |
| Equipment | ID, room ID, category, state, power by state, essential flag, permitted actions |
| Schedule | Room ID, start, end, activity |
| Reading | Run ID, room ID, interval end, average kW, occupant count, outdoor temperature, data quality |
| Forecast | Room ID, issue time, target interval, predicted average kW, model version |
| Recommendation | Run ID, ID, room and equipment IDs, action, evidence timestamps, alternative plans, estimated kWh, expiry, status |
| Action event | Recommendation ID, event time, operator or system, decision, outcome and reason |
| Savings interval | Run ID, action ID, interval end, reference kWh, post-action kWh |

Store anonymous occupancy counts. Seeded fixtures include simulated device telemetry for Lab A so the workstation load can be identified separately from networking power.

## 4. Forecasting, detection and optimization

1. **Generate history.** Produce several weeks of weekday and weekend activity, weather, scheduled sessions and occasional after-hours loads. Fix the demo seed. Reserve the final week for evaluation.
2. **Forecast demand.** Predict 96 intervals per room for the next day. Use the same room and time one week earlier as the baseline. Train LightGBM using available past loads, calendar features, schedules and weather forecasts. Exclude future observed occupancy and measured weather from model inputs. Report held-out mean absolute error in kW for each room and both models.
3. **Detect waste.** After a scheduled session ends, require two consecutive complete intervals with zero occupancy and demand above the configured idle threshold. Record the observed load, expected idle load, timestamps and telemetry identifying eligible equipment. Missing or stale evidence leaves the case pending investigation.
4. **Evaluate plans.** Compare leaving equipment running, switching eligible workstations off now, and deferring by one interval. Calculate energy over the same horizon for every plan. Reject actions affecting protected loads or occupied rooms. Select the feasible plan with the lowest predicted kWh. A small enumerated planner is sufficient for v1. The same objective and constraints can later be used with OR-Tools.
5. **Explain the recommendation.** The agent retrieves room state, schedule, equipment permissions and planner output. Display its reasoning as observable evidence and calculations. Use a template fallback if an LLM service is unavailable. The backend independently validates every approval.

## 5. Worked demo and savings calculation

At 16:30, Lab A has been empty for two complete intervals since its class ended. Its simulated meter reads 2.4 kW. Device telemetry attributes 2.0 kW to idle workstations and 0.4 kW to essential networking. The original equipment schedule keeps both loads on until 18:30. Assume constant load and no further occupancy during this fixture.

| Plan from 16:30 to 18:30 | Energy used | Estimated saving against original schedule |
| --- | ---: | ---: |
| Leave equipment running | 4.8 kWh | 0 kWh |
| Defer shutdown until 16:45 | 1.3 kWh | 3.5 kWh |
| Switch off eligible workstations at 16:30 | 0.8 kWh | 4.0 kWh |

On approval, recheck occupancy, freshness, equipment eligibility and expiry. Apply the action at the interval boundary and log it once. Replay the original schedule beside the approved schedule with identical occupancy and weather. At 16:45 the first completed interval should show **0.5 kWh saved in simulation**. Only after eight such intervals should the total reach 4.0 kWh. The dashboard must distinguish up-front estimated savings from savings accumulated so far.

## 6. Operator screens and API

| Screen | Information and interaction |
| --- | --- |
| Campus overview | Current demand in kW, energy today in kWh, 24-hour forecast, active flags and room selector |
| Room detail | Timestamped demand, occupancy, schedule, device eligibility, candidate plans, evidence and approve/reject controls |
| Action history | Operator decision, execution outcome, reference and post-action energy, accumulated savings |
| Demo controls | Reset to the fixed seed, advance 15 minutes and simulate a returning occupant |

| Endpoint | Contract |
| --- | --- |
| GET /overview | Simulation time, campus totals, forecast series and active recommendations |
| GET /rooms/{id} | Room history, timetable, occupancy, freshness and equipment |
| GET /recommendations/{id} | Evidence, feasible alternatives, selected action, expiry and estimated impact |
| POST /recommendations/{id}/decision | Accept approve or reject. Revalidate against current state. Return the recorded outcome on duplicate approval. |
| GET /actions | Decisions, execution results and time-indexed simulated savings |
| POST /simulation/advance | Advance one interval, generate readings, measure impact and update flags |
| POST /simulation/occupancy | Set a scenario occupancy event and invalidate affected pending actions |
| POST /simulation/reset | Start a fresh seeded run with isolated recommendations and savings |

Persist execution and its audit event together. Give each measured interval a unique action-and-time key so replaying an API request cannot double-count savings.

## 7. Team ownership and build order

| Owner | Responsibilities | First integration handoff |
| --- | --- | --- |
| Data and forecasting | Seeded scenarios, readings, forecasts and evaluation | One reproducible day of readings plus a sample forecast response |
| Backend and optimization | Storage, detection, planner, agent tools, decisions and measurement | Lab A recommendation and working approval endpoint |
| Frontend and demo | Three screens, simulation controls and walkthrough | Clickable room detail using the agreed API fixture |

1. Agree on record fields, units, timestamps and the Lab A fixture. All members use the same example.
2. Connect one simulated reading to one dashboard card through the real API.
3. Implement detection, planning, approval and subsequent meter changes. Verify the worked calculation.
4. Connect the forecasting model and show its held-out error alongside the baseline.
5. Add evidence explanations, protected-room scenarios and the returning-occupant interaction.
6. Document startup commands and rehearse from a clean reset on the presentation laptop.

## 8. Round 2 acceptance checks

- Resetting reproduces the same starting readings and clears the active run's counters.
- Every room has 96 future predictions. The evaluation records the dates used for training and testing.
- Lab A produces one actionable recommendation after two qualifying intervals. Its evidence matches the meter and schedule.
- Classroom B stays powered while occupied. Server Room C retains all essential loads.
- A new occupant or stale reading blocks pending execution and records the reason.
- Rejection preserves the reference schedule. Repeated approval creates one execution.
- The first completed interval after the example shutdown saves 0.5 kWh. Eight intervals total 4.0 kWh under the stated assumptions.
- An operator can trace every displayed saving to the action and interval records. The dashboard labels these results as simulated.

**Demo sequence:** Open the campus forecast, advance Lab A to 16:30, inspect the evidence, compare three plans, approve the workstation action, and advance to 16:45 to show the first measured simulation interval. Reset, return an occupant before approval, and show the changed decision.
````

---

## FILE: backend/app/actions.py

````python
from .detection import evidence
from .simulator import ROOMS, STEP, state, switch_off


def record(db, rec, now, decision, outcome, reason, actor):
    db.execute("UPDATE recommendations SET status=? WHERE id=?", (outcome,rec["id"]))
    db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
               (rec["id"],rec["run"],now.isoformat(),actor,decision,outcome,reason))


def revalidate(db, rec, now):
    """Fresh backend checks at decision time. Returns (passed, checks)."""
    occupants, equipment = state(db, rec["run"], rec["room"], now)
    device = next((d for d in equipment if d["id"] == rec["equipment"]), None)
    latest = db.execute("SELECT time,kw,quality FROM readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 1",
                        (rec["run"], rec["room"])).fetchone()
    fresh = bool(latest and latest["time"] == now.isoformat() and latest["quality"] == "complete" and latest["kw"] is not None)
    proof = evidence(db, rec["run"], rec["room"], now)
    checks = [
        {"check": "Recommendation not expired", "passed": now.isoformat() < rec["expiry"],
         "detail": "Expires " + rec["expiry"][11:16] + " IST"},
        {"check": "Room still unoccupied", "passed": occupants == 0, "detail": f"{occupants} people (simulated)"},
        {"check": "Evidence fresh", "passed": fresh,
         "detail": ("Latest reading " + latest["time"][11:16] + " IST, " + str(latest["quality"])) if latest else "No reading"},
        {"check": "Equipment permits shutdown and is not essential",
         "passed": bool(device and not device["essential"] and "shutdown" in device["permitted"]),
         "detail": device["label"] if device else "Equipment not found"},
        {"check": "Two qualifying empty intervals still hold", "passed": bool(proof and proof[1]["id"] == rec["equipment"]),
         "detail": "Detector re-run on current readings"},
    ]
    return all(c["passed"] for c in checks), checks


def decide(db, rec, now, decision, actor="operator"):
    if rec["status"] == "pending":
        if decision == "reject":
            record(db,rec,now,decision,"rejected","Administrator kept the original schedule.",actor)
        else:
            passed, checks = revalidate(db, rec, now)
            if not passed:
                failed = "; ".join(c["check"] + " failed (" + c["detail"] + ")" for c in checks if not c["passed"])
                record(db,rec,now,decision,"blocked","Blocked at approval: " + failed + ".",actor)
            else:
                switch_off(db,rec)
                label = next(d["label"] for d in ROOMS[rec["room"]]["equipment"] if d["id"] == rec["equipment"])
                kept = ", ".join(d["label"] for d in ROOMS[rec["room"]]["equipment"] if d["essential"])
                record(db,rec,now,decision,"executed",f"{label} switched off at the interval boundary. {kept} remains powered.",actor)
    return dict(db.execute("SELECT * FROM events WHERE recommendation=?", (rec["id"],)).fetchone())


def expire(db, run, now):
    for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status='pending' AND expiry<=?",
                          (run,now.isoformat())).fetchall():
        record(db,rec,now,"expire","expired","Approval window closed. Recheck current evidence.","system")


def measure(db, run, start, end):
    for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status='executed' AND horizon>=?",
                          (run,end.isoformat())):
        _, reference = state(db,run,rec["room"],start,reference=True)
        actual = db.execute("SELECT kw FROM readings WHERE run=? AND room=? AND time=?",
                            (run,rec["room"],end.isoformat())).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO savings VALUES (?,?,?,?,?)",
                   (run,rec["id"],end.isoformat(),sum(d["current_kw"] for d in reference)*0.25,actual*0.25))
````

---

## FILE: backend/app/agent.py

````python
import json

from . import config, planner


def explain(rec):
    """Template explanation built only from recorded evidence and planner output (no LLM)."""
    data = dict(rec)
    data["evidence"] = proof = json.loads(data["evidence"])
    data["plans"] = plans = json.loads(data["plans"])
    best = plans[0]
    data["selected_action"] = best["action"]
    data["estimated_kwh"] = best["saving"]
    last = proof["readings"][-1]
    data["explanation"] = (
        f"Scheduled use ended at {proof['session_end'][11:16]} IST. The two completed intervals since then were empty "
        f"(simulated occupancy 0) and metered {', '.join(f'{r['kw']:.1f}' for r in proof['readings'])} kW against an expected "
        f"idle load of {proof['idle_kw']:.1f} kW. Telemetry attributes the excess to non-essential equipment that permits "
        f"shutdown. '{best['action']}' uses {best['kwh']:.1f} kWh until {data['horizon'][11:16]} IST, an estimated "
        f"{best['saving']:.1f} kWh less than the original schedule. Latest reading: {last['time'][11:16]} IST.")
    device = next(d for d in proof["equipment"] if d["id"] == data["equipment"])
    history = proof.get("return_history", {"days": 0, "returns": 0, "p_return": 0.0})
    data["return_history"] = history
    data["sensitivity"] = planner.sensitivity(proof["equipment"], device, best["hours"], history["p_return"])
    data["impact"] = config.impact(best["saving"])
    data["factors"] = config.factors()
    data["reasoning"] = [
        {"step": "Schedule", "value": f"Session ended {proof['session_end'][11:16]} IST"},
        {"step": "Occupancy", "value": " / ".join(f"{r['time'][11:16]}: {r['occupants']} people" for r in proof["readings"])},
        {"step": "Meter", "value": " / ".join(f"{r['time'][11:16]}: {r['kw']:.2f} kW" for r in proof["readings"])},
        {"step": "Expected idle", "value": f"{proof['idle_kw']:.2f} kW (essential load)"},
        {"step": "Return risk", "value": f"{history['returns']} returns on {history['days']} past scheduled days "
                                         f"→ P(return) ≈ {history['p_return']:.1%} (Laplace-smoothed)"},
        {"step": "Calculation", "value": f"{best['saving']:.2f} kWh = eligible kW × hours switched off; "
                                         f"≈ ₹{best['saving'] * config.TARIFF_INR_PER_KWH:.2f}, "
                                         f"{best['saving'] * config.EMISSION_KG_PER_KWH:.2f} kg CO₂"},
        {"step": "Decision rule", "value": f"Minimum expected cost: energy at ₹{config.TARIFF_INR_PER_KWH:.2f}/kWh "
                                           f"+ ₹{config.COMFORT_PENALTY_INR:.0f} per return to switched-off equipment"},
    ]
    return data
````

---

## FILE: backend/app/auth.py

````python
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

COOKIE = "wattwise_session"
IDLE = timedelta(minutes=int(os.getenv("WATTWISE_SESSION_IDLE_MINUTES", "30")))
ABSOLUTE = timedelta(hours=8)
ITERATIONS = 240_000
ADMIN_ROLE = "Campus Facilities Administrator"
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
        data = json.loads(open(path, encoding="utf-8").read())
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


def login(campus_id, password, response: Response, client="local", request: Request = None):
    campus_id = (campus_id or "").strip().upper()[:64]
    with transaction(True) as db:
        if _throttled(db, campus_id, client):
            raise HTTPException(429, "Too many failed attempts. Wait 15 minutes and try again.")
    account = admins().get(campus_id)
    # Always run one hash check so unknown IDs take as long as known ones.
    stored = account["password_hash"] if account else hash_password("unused", "00" * 16)
    if not verify_password(password or "", stored) or not account or account.get("role") != ADMIN_ROLE:
        with transaction(True) as db:
            db.execute("INSERT INTO login_attempts VALUES (?,?,?)", (campus_id, client, time.time()))
        raise HTTPException(401, "Campus ID or password is incorrect, or the account is not an administrator.")
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    issued = now()
    with transaction(True) as db:
        # Purge expired and idle sessions so the table never accumulates stale tokens.
        db.execute("DELETE FROM sessions WHERE expires <= ? OR last_seen <= ?",
                   (issued.isoformat(), (issued - IDLE).isoformat()))
        db.execute("DELETE FROM login_attempts WHERE campus_id=?", (campus_id,))
        db.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)",
                   (hashlib.sha256(token.encode()).hexdigest(), campus_id, csrf, issued.isoformat(),
                    issued.isoformat(), (issued + ABSOLUTE).isoformat()))
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/",
                        secure=bool(request and secure_cookie(request)), max_age=int(ABSOLUTE.total_seconds()))
    return public(account, csrf, issued + IDLE)


def public(account, csrf, expires):
    return {"campus_id": account["campus_id"], "name": account["name"], "role": account["role"],
            "csrf": csrf, "expires": expires.isoformat(), "prototype": True,
            "notice": "Prototype login. Not connected to BMSIT&M's identity system."}


def _session(request: Request):
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in required.")
    digest = hashlib.sha256(token.encode()).hexdigest()
    with transaction(True) as db:
        row = db.execute("SELECT * FROM sessions WHERE token=?", (digest,)).fetchone()
        current = now()
        if not row or current >= datetime.fromisoformat(row["expires"]) or \
                current - datetime.fromisoformat(row["last_seen"]) >= IDLE:
            if row:
                db.execute("DELETE FROM sessions WHERE token=?", (digest,))
            raise HTTPException(401, "Your session expired. Sign in again.")
        account = admins().get(row["campus_id"])
        if not account:
            db.execute("DELETE FROM sessions WHERE token=?", (digest,))
            raise HTTPException(401, "This account is no longer active.")
        db.execute("UPDATE sessions SET last_seen=? WHERE token=?", (current.isoformat(), digest))
    return {**public(account, row["csrf"], min(current + IDLE, datetime.fromisoformat(row["expires"]))),
            "token": digest}


def require_admin(request: Request):
    session = _session(request)
    if session["role"] != ADMIN_ROLE:
        raise HTTPException(403, "Administrator role required.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        sent = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(sent, session["csrf"]):
            raise HTTPException(403, "Missing or invalid request token. Refresh the page.")
    return session


def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        with transaction(True) as db:
            db.execute("DELETE FROM sessions WHERE token=?", (hashlib.sha256(token.encode()).hexdigest(),))
    response.delete_cookie(COOKIE, path="/")
    return {"signed_out": True}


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
````

---

## FILE: backend/app/college.py

````python
"""Verified BMSIT&M timetable and calendar records, imported from the college's published PDFs.

Every record carries its source link, academic year, effective date and verification status.
Nothing here is generated: a class or date without an imported record is reported as unavailable.
"""
import json
import re
from datetime import date, datetime, timedelta
from functools import lru_cache

from .storage import ROOT

DATA = ROOT / "scenarios" / "bmsit"
PERIODS = {"I": (510, 565), "II": (565, 620), "III": (640, 695), "IV": (695, 750),
           "V": (805, 860), "VI": (860, 915), "VII": (915, 970)}
ORDER = list(PERIODS)
DAYS = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5}
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# Entries that do not state a location on the sheet. They are listed but never counted as room occupancy.
ACTIVITY = re.compile(r"PLACEMENT|IIC|DEPARTMENT|DEPT|LIBRARY|SPORTS|CULTURAL|YOGA|NCMC|PROCTORING|MINI|PROJECT|\bMP\b|EVS|ESP|ENV",
                      re.I)


def hhmm(minute):
    return f"{minute // 60:02d}:{minute % 60:02d}"


@lru_cache(maxsize=1)
def sources():
    return json.loads((DATA / "sources.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def timetable():
    rows = []
    for meta in sources()["timetables"]:
        section = None
        for line in (DATA / meta["file"]).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("@"):
                name, division, version, wef, room, page = line[1:].split("|")
                section = {"section": name, "division": division, "version": version, "effective_from": wef,
                           "home_room": room, "page": int(page)}
                continue
            day, cells = line.split(":", 1)
            for cell in filter(None, (c.strip() for c in cells.split(";"))):
                periods, subject = cell.split("=", 1)
                room = section["home_room"]
                if "@" in subject:
                    subject, room = (s.strip() for s in subject.split("@", 1))
                first, _, last = periods.partition("-")
                last = last or first
                start, end = PERIODS[first][0], PERIODS[last][1]
                kind = "activity" if ACTIVITY.search(subject) else ("lab" if "LAB" in subject.upper() else "class")
                rows.append({
                    "id": f"{meta['department']}-{meta['semester']}-{section['section']}-{day}-{first}",
                    "department": meta["department"], "department_name": meta["department_name"],
                    "semester": meta["semester"], "section": section["section"], "division": section["division"],
                    "weekday": DAYS[day], "weekday_name": DAY_NAMES[DAYS[day]],
                    "periods": f"{first}-{last}" if last != first else first,
                    "start": hhmm(start), "end": hhmm(end), "start_min": start, "end_min": end,
                    "subject": subject, "kind": kind, "room": room,
                    "rooms": [r.strip() for r in room.split("/")],
                    "academic_year": meta["academic_year"], "effective_from": section["effective_from"],
                    "version": section["version"], "source": meta["source"], "source_page": section["page"],
                    "status": meta["status"],
                })
    return rows


@lru_cache(maxsize=1)
def calendar():
    meta = sources()["calendars"][0]
    data = json.loads((DATA / meta["file"]).read_text(encoding="utf-8"))
    events = [{**e, "source": meta["source"], "academic_year": meta["academic_year"], "status": meta["status"],
               "calendar": meta["title"]} for e in data["events"]]
    return {"term": data["term"], "events": events, "meta": meta}


def events_on(day: date):
    iso = day.isoformat()
    return [e for e in calendar()["events"] if e["start"] <= iso <= e["end"]]


@lru_cache(maxsize=512)
def day_context(day: date):
    """Calendar facts for one date, used as forecasting and occupancy inputs."""
    term = calendar()["term"]
    iso = day.isoformat()
    events = events_on(day)
    in_term = term["start"] <= iso <= term["last_working_day"]
    holiday = next((e["title"] for e in events if e["kind"] == "holiday"), None)
    assessment = next((e["title"] for e in events if e["kind"] == "assessment"), None)
    covered = "2026-08-17" <= iso <= term["last_working_day"]
    instructional = in_term and day.weekday() < 6 and not holiday
    return {"date": iso, "covered": covered, "in_term": in_term, "holiday": holiday, "assessment": assessment,
            "instructional": instructional, "events": [e["title"] for e in events]}


def classes_in_room(room_code, day: date):
    ctx = day_context(day)
    if not ctx["instructional"]:
        return []
    iso = day.isoformat()
    return [r for r in timetable() if room_code in r["rooms"] and r["weekday"] == day.weekday()
            and r["effective_from"] <= iso and r["kind"] != "activity"]


def filter_timetable(department=None, semester=None, section=None, room=None, weekday=None, on=None, q=None):
    rows = timetable()
    if on:
        day = date.fromisoformat(on)
        weekday = day.weekday()
        rows = [r for r in rows if r["effective_from"] <= on]
    if department:
        rows = [r for r in rows if r["department"] == department]
    if semester:
        rows = [r for r in rows if r["semester"] == int(semester)]
    if section:
        rows = [r for r in rows if r["section"] == section]
    if room:
        rows = [r for r in rows if any(room.lower() in x.lower() for x in r["rooms"])]
    if weekday is not None and weekday != "":
        rows = [r for r in rows if r["weekday"] == int(weekday)]
    if q:
        rows = [r for r in rows if q.lower() in (r["subject"] + " " + r["room"] + " " + r["section"]).lower()]
    return rows


def month_view(year, month):
    first = date(year, month, 1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    days = []
    d = first
    while d <= last:
        days.append(day_context(d))
        d += timedelta(days=1)
    covered = any(x["covered"] for x in days)
    return {"year": year, "month": month, "days": days, "verified": covered,
            "message": None if covered else "No verified published calendar information is imported for this month."}
````

---

## FILE: backend/app/config.py

````python
"""Configurable assumptions. Every value can be overridden with an environment variable.

Defaults and their sources:
- Tariff: Rs 7.20/kWh, KERC FY 2025-26 HT-2(c)(ii) energy charge for private educational
  institutions (as reproduced in a secondary tariff summary). Fixed/demand charges are excluded.
  Verify against the current KERC tariff order before quoting.
- Grid emission factor: 0.727 kg CO2/kWh, CEA CO2 Baseline Database v20.0 (Dec 2024),
  weighted average for 2023-24.
- Comfort and restart penalties are planning assumptions, not measured values.
"""
import os


def _f(name, default):
    return float(os.getenv(name, default))


TARIFF_INR_PER_KWH = _f("WATTWISE_TARIFF_INR_PER_KWH", 7.20)
EMISSION_KG_PER_KWH = _f("WATTWISE_EMISSION_KG_PER_KWH", 0.727)
# Cost charged to a plan each time someone returns to equipment that was switched off
# (waiting for restart, lost work). Expressed in rupees so it can be traded off against energy.
COMFORT_PENALTY_INR = _f("WATTWISE_COMFORT_PENALTY_INR", 50.0)
RESTART_MINUTES = _f("WATTWISE_RESTART_MINUTES", 5.0)
RESTART_KWH = _f("WATTWISE_RESTART_KWH", 0.05)
# Campus extrapolation: how many rooms on campus resemble each monitored room type (assumption).
CAMPUS_SIMILAR_LABS = _f("WATTWISE_CAMPUS_SIMILAR_LABS", 40)
CAMPUS_SIMILAR_CLASSROOMS = _f("WATTWISE_CAMPUS_SIMILAR_CLASSROOMS", 150)

SOURCES = {
    "tariff": "KERC FY 2025-26 HT-2(c)(ii) private educational institutions energy charge, ₹7.20/kWh (assumed; configurable)",
    "emission": "CEA CO2 Baseline Database v20.0, 2023-24 weighted average 0.727 tCO2/MWh (configurable)",
    "comfort": "Planning assumption: ₹50 per return to switched-off equipment, 5 min restart (configurable)",
}


def impact(kwh):
    """Convert energy to cost and emissions with the configured factors."""
    if kwh is None:
        return {"kwh": None, "inr": None, "co2_kg": None}
    return {"kwh": round(kwh, 3), "inr": round(kwh * TARIFF_INR_PER_KWH, 2), "co2_kg": round(kwh * EMISSION_KG_PER_KWH, 3)}


def factors():
    return {"tariff_inr_per_kwh": TARIFF_INR_PER_KWH, "emission_kg_per_kwh": EMISSION_KG_PER_KWH,
            "comfort_penalty_inr": COMFORT_PENALTY_INR, "restart_minutes": RESTART_MINUTES,
            "restart_kwh": RESTART_KWH, "sources": SOURCES}
````

---

## FILE: backend/app/detection.py

````python
import json
from datetime import datetime, timedelta
from uuid import uuid4

from .planner import compare
from .simulator import ROOMS, STEP, at_minute, sessions, state


def evidence(db, run, key, now):
    room = ROOMS[key]
    spans = sessions(key, now.date())
    if not spans or not room["session"] or now.weekday() >= 5:
        return None
    end = at_minute(now,spans[-1][1])
    horizon = at_minute(now,room["base_end"])
    if now - 2 * STEP < end or now >= horizon:
        return None
    occupants, equipment = state(db,run,key,now)
    eligible = [d for d in equipment if not d["essential"] and "shutdown" in d["permitted"] and d["current_kw"] > 0]
    if occupants or not eligible:
        return None
    rows = [dict(r) for r in db.execute(
        "SELECT time,kw,occupants,quality FROM readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 2",(run,key))]
    if len(rows) != 2 or any(row["time"] != (now-i*STEP).isoformat() or
        row["quality"] != "complete" or row["occupants"] != 0 or
        row["kw"] is None or row["kw"] <= room["idle_kw"] + 0.05 for i,row in enumerate(rows)):
        return None
    return {"readings":rows[::-1],"idle_kw":room["idle_kw"],"equipment":equipment,
            "session_end":end.isoformat()},eligible[0],horizon


def return_history(db, run, key, now):
    """Observed share of past scheduled days on which someone came back after the room had been
    empty for two intervals following the session. Laplace-smoothed so it is never exactly 0 or 1."""
    room = ROOMS[key]
    days = returns = 0
    day = now.date() - timedelta(days=1)
    start = now - timedelta(weeks=7)
    while day >= start.date():
        spans = sessions(key, day)
        if spans and room["session"]:
            t0 = datetime.combine(day, datetime.min.time(), tzinfo=now.tzinfo)
            begin = t0 + timedelta(minutes=spans[-1][1]) + 3 * STEP
            end = t0 + timedelta(minutes=room["base_end"])
            row = db.execute("SELECT MAX(occupants) FROM readings WHERE run=? AND room=? AND time>=? AND time<=?",
                             (run, key, begin.isoformat(), end.isoformat())).fetchone()
            if row[0] is not None:
                days += 1
                returns += row[0] > 0
        day -= timedelta(days=1)
    return {"days": days, "returns": returns, "p_return": (returns + 1) / (days + 2)}


def scan(db, run, now):
    for key in ROOMS:
        result = evidence(db,run,key,now)
        if not result:
            continue
        proof, device, horizon = result
        prior = db.execute("""SELECT 1 FROM recommendations WHERE run=? AND room=? AND horizon=?
                              AND status IN ('pending','executed','rejected')""",(run,key,horizon.isoformat())).fetchone()
        if prior:
            continue
        history = return_history(db, run, key, now)
        proof["return_history"] = history
        plans = compare(proof["equipment"],device,(horizon-now).total_seconds()/3600, history["p_return"])
        db.execute("INSERT INTO recommendations VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (uuid4().hex,run,key,now.isoformat(),(now+STEP).isoformat(),horizon.isoformat(),
                    device["id"],json.dumps(proof),json.dumps(plans),"pending"))
````

---

## FILE: backend/app/forecasting.py

````python
"""Day-ahead demand forecasting: weekly baseline and per-room LightGBM.

Inputs known at issue time only: weekday and time of day, the verified timetable (scheduled use),
the verified academic calendar (instructional day, assessment day), the temperature forecast and
the observed load one week earlier. Observed occupancy and measured weather are never inputs.
"""
import json
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from .simulator import (HISTORY_START, MIDNIGHT, ROOMS, STEP, assessment, forecast_temperature, historical_kw,
                        instructional, minutes, scheduled)

WEEK = timedelta(days=7)
VERSION = "lightgbm-v2-timetable-calendar"
FEATURES = ["weekday", "time_of_day", "timetable_scheduled", "temperature_forecast", "load_week_ago",
            "instructional_day", "assessment_day"]
GROUPS = {"weekday": "Academic calendar", "instructional_day": "Academic calendar", "assessment_day": "Academic calendar",
          "timetable_scheduled": "Timetable", "time_of_day": "Time of day", "temperature_forecast": "Weather forecast",
          "load_week_ago": "Past load (same time last week)"}


def features(room, target, weekly_load):
    t = target - STEP
    return [t.weekday(), minutes(t), int(scheduled(room,t)), forecast_temperature(t), weekly_load,
            int(instructional(t)), int(assessment(t))]


def metrics(actual, predicted):
    """MAE, RMSE, CV-RMSE and sMAPE (kW-based) for one evaluation window."""
    import numpy as np
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    err = a - p
    rmse = float(np.sqrt(np.mean(err ** 2)))
    denom = np.abs(a) + np.abs(p)
    smape = float(np.mean(np.where(denom > 0, 2 * np.abs(err) / np.where(denom > 0, denom, 1), 0)))
    return {"mae_kw": float(np.mean(np.abs(err))), "rmse_kw": rmse,
            "cv_rmse": rmse / float(np.mean(a)) if np.mean(a) else None, "smape": smape}


def dataset(room):
    x, y, baseline, times = [], [], [], []
    t = HISTORY_START + WEEK + STEP
    while t <= MIDNIGHT:
        lag = historical_kw(room, t - WEEK)
        x.append(features(room, t, lag))
        y.append(historical_kw(room, t))
        baseline.append(lag)
        times.append(t)
        t += STEP
    return x, y, baseline, times


PARAMS = {"objective": "regression", "verbosity": -1, "num_threads": 1, "seed": 42,
          "num_leaves": 15, "learning_rate": 0.12, "min_data_in_leaf": 10}
ROUNDS = 65
FOLDS = 3  # rolling-origin: each of the last 3 weeks is forecast by a model trained only on earlier weeks


@lru_cache(maxsize=1)
def train():
    exported = Path(__file__).with_name("trained.json")
    if exported.is_file():
        from .portable_model import Forest
        data = json.loads(exported.read_text())
        if data["evaluation"].get("model") == VERSION:
            return {key: Forest(trees) for key, trees in data["models"].items()}, data["evaluation"]
    import lightgbm as lgb
    import numpy as np
    models, rooms = {}, {}
    week = 7 * 96
    campus = {}
    for key, room in ROOMS.items():
        x, y, baseline, times = dataset(room)
        x, y, baseline = np.asarray(x, float), np.asarray(y, float), np.asarray(baseline, float)
        folds = []
        for k in range(FOLDS, 0, -1):
            cut, stop = len(y) - k * week, len(y) - (k - 1) * week
            fold_model = lgb.train(PARAMS, lgb.Dataset(x[:cut], label=y[:cut]), num_boost_round=ROUNDS)
            pred = fold_model.predict(x[cut:stop], num_threads=1)
            folds.append({"test_from": (times[cut] - STEP).isoformat(), "test_through": times[stop - 1].isoformat(),
                          "train_rows": cut, "model": metrics(y[cut:stop], pred),
                          "baseline": metrics(y[cut:stop], baseline[cut:stop])})
            fold_sum = campus.setdefault(k, {"actual": np.zeros(stop - cut), "model": np.zeros(stop - cut),
                                             "baseline": np.zeros(stop - cut)})
            fold_sum["actual"] += y[cut:stop]
            fold_sum["model"] += pred
            fold_sum["baseline"] += baseline[cut:stop]
        cutoff = len(y) - week
        model = lgb.train(PARAMS, lgb.Dataset(x[:cutoff], label=y[:cutoff]), num_boost_round=ROUNDS)
        models[key] = model
        held = folds[-1]
        lo, hi = (q.predict(x[cutoff:], num_threads=1) for q in quantile_models()[key]) if quantile_models() else (None, None)
        coverage = float(np.mean((y[cutoff:] >= lo) & (y[cutoff:] <= hi))) if lo is not None else None
        rooms[key] = {"baseline_mae_kw": held["baseline"]["mae_kw"], "model_mae_kw": held["model"]["mae_kw"],
                      "model_rmse_kw": held["model"]["rmse_kw"], "baseline_rmse_kw": held["baseline"]["rmse_kw"],
                      "model_cv_rmse": held["model"]["cv_rmse"], "baseline_cv_rmse": held["baseline"]["cv_rmse"],
                      "model_smape": held["model"]["smape"], "baseline_smape": held["baseline"]["smape"],
                      "interval_coverage_80": coverage, "train_rows": cutoff, "test_rows": len(y) - cutoff,
                      "folds": folds,
                      "cv_mean": {"model_mae_kw": float(np.mean([f["model"]["mae_kw"] for f in folds])),
                                  "baseline_mae_kw": float(np.mean([f["baseline"]["mae_kw"] for f in folds]))}}
    split = MIDNIGHT - WEEK
    campus_folds = [{"fold": FOLDS - k + 1, "model": metrics(v["actual"], v["model"]), "baseline": metrics(v["actual"], v["baseline"])}
                    for k, v in sorted(campus.items(), reverse=True)]
    return models, {"rooms": rooms, "campus_folds": campus_folds,
                    "train_from": (HISTORY_START + WEEK + STEP).isoformat(), "train_through": split.isoformat(),
                    "test_from": (split + STEP).isoformat(), "test_through": MIDNIGHT.isoformat(), "model": VERSION,
                    "features": FEATURES, "folds": FOLDS, "interval": "80% (LightGBM quantile models, alpha 0.1 and 0.9)",
                    "data_note": ("Evaluated on synthetic data generated from the same timetable, calendar and temperature "
                                  "functions that the model uses as inputs, plus seeded noise and unmodelled behaviour. "
                                  "Errors therefore measure how well the model recovers the generator, not real-world "
                                  "accuracy. Validate on real meter data (e.g. via /api/ingest) before relying on them.")}


@lru_cache(maxsize=1)
def quantile_models():
    """Per-room LightGBM quantile models (10th and 90th percentile) for 80% prediction intervals."""
    try:
        import lightgbm as lgb
        import numpy as np
    except ImportError:
        return None
    result = {}
    for key, room in ROOMS.items():
        x, y, _, _ = dataset(room)
        cutoff = len(y) - 7 * 96
        x, y = np.asarray(x[:cutoff], float), np.asarray(y[:cutoff], float)
        result[key] = tuple(lgb.train({**PARAMS, "objective": "quantile", "alpha": a}, lgb.Dataset(x, label=y),
                                      num_boost_round=ROUNDS) for a in (0.1, 0.9))
    return result


def lag_series(db, run, key, targets):
    past = {r[0]: r[1] for r in db.execute(
        "SELECT time,kw FROM readings WHERE run=? AND room=? AND time BETWEEN ? AND ?",
        (run,key,(targets[0]-WEEK).isoformat(),(targets[-1]-WEEK).isoformat()))}
    return [past.get((t-WEEK).isoformat()) for t in targets]


def predict(db, run, key, targets):
    """Predictions for target intervals using only inputs available a day ahead."""
    models, _ = train()
    room = ROOMS[key]
    lags = lag_series(db, run, key, targets)
    x = [features(room,t,float("nan") if lag is None else lag) for t,lag in zip(targets,lags,strict=True)]
    return [max(0,p) for p in models[key].predict(x,num_threads=1)], lags, x


def interval(key, x):
    quantiles = quantile_models()
    if not quantiles:
        return None, None
    lo, hi = (q.predict(x, num_threads=1) for q in quantiles[key])
    return [max(0, v) for v in lo], [max(0, v) for v in hi]


def save(db, run, now):
    targets = [now + STEP * n for n in range(1,97)]
    result = {}
    for key in ROOMS:
        predictions, lags, x = predict(db, run, key, targets)
        lo, hi = interval(key, x)
        result[key] = [{"time":t.isoformat(),"kw":round(p,3),"baseline_kw":lag,
                        "lo_kw":round(min(lo[i], p),3) if lo else None,"hi_kw":round(max(hi[i], p),3) if hi else None}
                       for i,(t,p,lag) in enumerate(zip(targets,predictions,lags))]
    db.execute("INSERT INTO forecasts VALUES (?,?,?)", (run,now.isoformat(),json.dumps(result)))


def contributions(db, run, key, now):
    """Average contribution (kW) of each input group to the next-day forecast for one room."""
    models, _ = train()
    model = models[key]
    if not hasattr(model, "predict") or type(model).__name__ == "Forest":
        return None
    import numpy as np
    targets = [now + STEP * n for n in range(1,97)]
    _, _, x = predict(db, run, key, targets)
    contrib = model.predict(np.asarray(x, dtype=float), pred_contrib=True, num_threads=1)
    mean = contrib.mean(axis=0)
    mean_abs = np.abs(contrib[:, :-1]).mean(axis=0)
    groups = {}
    for name, value, magnitude in zip(FEATURES, mean[:-1], mean_abs):
        g = groups.setdefault(GROUPS[name], {"group":GROUPS[name],"mean_kw":0.0,"mean_abs_kw":0.0,"features":[]})
        g["mean_kw"] += float(value)
        g["mean_abs_kw"] += float(magnitude)
        g["features"].append(name)
    return {"base_kw": float(mean[-1]), "groups": sorted(groups.values(), key=lambda g: -g["mean_abs_kw"]),
            "method": "LightGBM TreeSHAP feature contributions averaged over the 96 forecast intervals"}


def predicted_waste(room, series):
    """Intervals where the forecast expects load above idle while the timetable and calendar expect no use."""
    windows, total = [], 0.0
    for point in series:
        from datetime import datetime
        t = datetime.fromisoformat(point["time"])
        excess = point["kw"] - room["idle_kw"]
        if excess > 0.15 and not scheduled(room, t - STEP) and not all(d["essential"] for d in room["equipment"]):
            total += excess * 0.25
            if windows and windows[-1]["end"] == (t - STEP).isoformat():
                windows[-1]["end"] = point["time"]
                windows[-1]["kwh"] += excess * 0.25
            else:
                windows.append({"start": (t - STEP).isoformat(), "end": point["time"], "kwh": excess * 0.25})
    for w in windows:
        w["kwh"] = round(w["kwh"], 3)
    return {"kwh": round(total, 3), "windows": windows}
````

---

## FILE: backend/app/hosted_storage.py

````python
"""Store the single-operator demo as a versioned SQLite snapshot in private Blob."""
import gzip
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

BLOB_API = "https://vercel.com/api/blob"
OBJECT_NAME = "simulator/active.sqlite3.gz"
SEED = Path(__file__).with_name("seed.sqlite3.gz")


def load_snapshot(client):
    metadata = client.get(BLOB_API, params={"url": OBJECT_NAME})
    if metadata.status_code == 404:
        return SEED.read_bytes(), None
    metadata.raise_for_status()
    item = metadata.json()
    url = item["url"]
    target = urlsplit(url)
    if target.scheme != "https" or not (target.hostname or "").endswith(".private.blob.vercel-storage.com"):
        raise RuntimeError("Invalid private store URL")
    response = client.get(url, params={"cache": "0"})
    response.raise_for_status()
    return response.content, item["etag"]


def store_snapshot(client, payload, etag):
    headers = {
        "x-add-random-suffix": "0",
        "x-vercel-blob-access": "private",
        "x-content-type": "application/octet-stream",
        "x-cache-control-max-age": "0",
        "x-allow-overwrite": "1" if etag else "0",
    }
    if etag:
        headers["x-if-match"] = etag
    response = client.put(BLOB_API, params={"pathname": OBJECT_NAME}, headers=headers, content=payload)
    if response.status_code in (409, 412):
        raise HTTPException(409, "The simulation changed in another window. Refresh and try again.")
    response.raise_for_status()


@contextmanager
def cloud_transaction(write):
    headers = {"Authorization": "Bearer " + os.environ["BLOB_READ_WRITE_TOKEN"], "x-api-version": "12"}
    with httpx.Client(headers=headers, timeout=25) as client:
        packed, etag = load_snapshot(client)
        db = sqlite3.connect(":memory:")
        try:
            db.deserialize(gzip.decompress(packed))
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            yield db
            db.commit()
            if write and db.total_changes:
                store_snapshot(client, gzip.compress(db.serialize(), compresslevel=1), etag)
        finally:
            db.close()
````

---

## FILE: backend/app/ingestion.py

````python
"""Meter and occupancy ingestion for real devices (ESP32, building meters, CSV exports).

- Authenticated per device (X-Device-Key, stored as SHA-256 in config/devices.json) or by an admin session.
- A device may only write rows for the rooms it is registered to.
- Every row is validated for units and ranges. Bad rows are quarantined with a reason, never silently dropped.
- Idempotent: resending the same row is reported as a duplicate. A different value for an existing
  (room, interval) is quarantined as a conflict rather than overwriting.
- Late and out-of-order rows are accepted.
- Privacy: only aggregate occupant counts per room and interval are accepted. Any extra field (for example a
  MAC address or person identifier) rejects the row.
"""
import csv
import hashlib
import hmac
import io
import json
import os
from datetime import datetime, timedelta, timezone
from statistics import median

from .simulator import IST, ROOMS
from .storage import ROOT

FIELDS = {"room", "interval_end", "kw", "occupants", "temperature_c"}
MAX_ROWS = 5000


def devices():
    path = os.getenv("WATTWISE_DEVICES_FILE", str(ROOT / "config" / "devices.json"))
    try:
        return {d["device_id"]: d for d in json.loads(open(path, encoding="utf-8").read())["devices"] if d.get("active", True)}
    except FileNotFoundError:
        return {}


def device_for_key(key):
    if not key:
        return None
    digest = hashlib.sha256(key.encode()).hexdigest()
    for device in devices().values():
        if hmac.compare_digest(device["key_sha256"], digest):
            return device
    return None


def parse(body: bytes, content_type: str):
    text = body.decode("utf-8-sig")
    if "csv" in content_type:
        reader = csv.DictReader(io.StringIO(text))
        return [dict(r) for r in reader]
    data = json.loads(text)
    return data["readings"] if isinstance(data, dict) else data


def validate(row, allowed_rooms, now):
    """Return (clean_row, None) or (None, reason)."""
    if not isinstance(row, dict):
        return None, "Row is not an object"
    extra = set(row) - FIELDS
    if extra:
        return None, "Unexpected fields " + ", ".join(sorted(extra)) + ": only aggregate room readings are accepted"
    room = str(row.get("room", "")).strip()
    if room not in ROOMS:
        return None, f"Unknown room '{room[:40]}'"
    if allowed_rooms is not None and room not in allowed_rooms:
        return None, "Device is not registered for this room"
    try:
        t = datetime.fromisoformat(str(row.get("interval_end", "")).strip())
    except ValueError:
        return None, "interval_end is not an ISO 8601 timestamp"
    if t.tzinfo is None:
        return None, "interval_end must include a timezone offset (e.g. +05:30)"
    t = t.astimezone(IST)
    if t.minute % 15 or t.second or t.microsecond:
        return None, "interval_end must fall on a 15-minute boundary"
    if t > now + timedelta(minutes=5):
        return None, "interval_end is in the future"
    try:
        kw = float(row.get("kw"))
    except (TypeError, ValueError):
        return None, "kw must be a number (average kW over the interval)"
    rated = sum(d["kw"] for d in ROOMS[room]["equipment"])
    if not 0 <= kw <= rated * 1.5 + 1:
        return None, f"kw {kw} outside 0–{rated * 1.5 + 1:.1f} kW for this room"
    occupants = row.get("occupants")
    if occupants in (None, ""):
        occupants = None
    else:
        try:
            occupants = int(occupants)
        except (TypeError, ValueError):
            return None, "occupants must be a whole number (aggregate count)"
        if not 0 <= occupants <= ROOMS[room]["capacity"] * 2:
            return None, f"occupants {occupants} outside 0–{ROOMS[room]['capacity'] * 2}"
    temperature = row.get("temperature_c")
    if temperature in (None, ""):
        temperature = None
    else:
        try:
            temperature = float(temperature)
        except (TypeError, ValueError):
            return None, "temperature_c must be a number"
        if not -10 <= temperature <= 60:
            return None, "temperature_c outside -10–60 °C"
    return {"room": room, "interval_end": t.isoformat(), "kw": round(kw, 4), "occupants": occupants,
            "temperature_c": temperature}, None


def ingest(db, rows, source, allowed_rooms=None, now=None):
    now = now or datetime.now(timezone.utc).astimezone(IST)
    if len(rows) > MAX_ROWS:
        raise ValueError(f"Batch too large: {len(rows)} rows (max {MAX_ROWS})")
    received = now.isoformat()
    summary = {"received": len(rows), "accepted": 0, "duplicates": 0, "quarantined": 0, "reasons": {}}
    for index, raw in enumerate(rows):
        clean, reason = validate(raw, allowed_rooms, now)
        if clean:
            existing = db.execute("SELECT kw, occupants, temperature_c FROM measurements WHERE room=? AND interval_end=?",
                                  (clean["room"], clean["interval_end"])).fetchone()
            if existing:
                if (existing[0], existing[1], existing[2]) == (clean["kw"], clean["occupants"], clean["temperature_c"]):
                    summary["duplicates"] += 1
                    continue
                reason = "Conflicts with an existing reading for this room and interval"
            else:
                db.execute("INSERT INTO measurements VALUES (?,?,?,?,?,?,?)",
                           (clean["room"], clean["interval_end"], clean["kw"], clean["occupants"], clean["temperature_c"],
                            source, received))
                summary["accepted"] += 1
                continue
        summary["quarantined"] += 1
        summary["reasons"][reason] = summary["reasons"].get(reason, 0) + 1
        room = str(raw.get("room", ""))[:40] if isinstance(raw, dict) else ""
        db.execute("INSERT INTO quarantine VALUES (?,?,?,?,?,?)",
                   (received, source, index, room, json.dumps(raw, default=str)[:1000], reason))
    return summary


def quality(db):
    """Data-quality report over ingested measurements."""
    report = []
    for key, room in ROOMS.items():
        rows = db.execute("SELECT interval_end, kw, occupants FROM measurements WHERE room=? ORDER BY interval_end",
                          (key,)).fetchall()
        q = dict(db.execute("SELECT reason, COUNT(*) FROM quarantine WHERE room=? GROUP BY reason", (key,)).fetchall())
        if not rows and not q:
            continue
        times = [datetime.fromisoformat(r[0]) for r in rows]
        expected = int((times[-1] - times[0]).total_seconds() // 900) + 1 if times else 0
        values = [r[1] for r in rows]
        flat, run_len = 0, 1
        for a, b in zip(values, values[1:]):
            run_len = run_len + 1 if a == b and a > 0 else 1
            if run_len == 8:
                flat += 1
        outliers = []
        if len(values) >= 8:
            mid = median(values)
            mad = median(abs(v - mid) for v in values) or 0.05
            outliers = [rows[i][0] for i, v in enumerate(values) if abs(v - mid) / (1.4826 * mad) > 6]
        report.append({"room": key, "name": room["name"], "rows": len(rows),
                       "first": rows[0][0] if rows else None, "last": rows[-1][0] if rows else None,
                       "missing_intervals": max(0, expected - len(rows)), "flatline_runs": flat,
                       "outliers": outliers[:20], "outlier_count": len(outliers),
                       "missing_occupancy": sum(r[2] is None for r in rows), "quarantined": q})
    totals = db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
    recent = [dict(zip(("received", "source", "row", "room", "raw", "reason"), r)) for r in
              db.execute("SELECT * FROM quarantine ORDER BY rowid DESC LIMIT 25")]
    return {"measurements": totals, "rooms": report, "recent_quarantine": recent,
            "checks": ["15-minute alignment and timezone", "unit ranges per room (kW, people, °C)",
                       "duplicates and conflicting resends", "gaps between first and last reading",
                       "flatlines (8+ identical non-zero intervals)", "outliers (robust z-score > 6)",
                       "privacy: aggregate counts only, extra fields rejected"]}
````

---

## FILE: backend/app/main.py

````python
import json
import os
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import actions, auth, college, config, forecasting, ingestion, planner
from .agent import explain
from .auth import Admin
from .detection import scan
from .simulator import ROOMS, STEP, at_minute, new_run, sample, scheduled, sessions, state, forecast_temperature
from .storage import ROOT, SCHEMA, active, transaction

SIMULATED = "Simulated"


def reset(db):
    run = new_run(db)
    now = datetime.fromisoformat(active(db)["clock"])
    forecasting.save(db,run,now)
    return {"run":run,"clock":now.isoformat()}


@asynccontextmanager
async def lifespan(app):
    if os.getenv("WATTWISE_HOSTED") == "1":
        yield
        return
    with transaction(True) as db:
        for ddl in SCHEMA.split(";"):
            if ddl.strip():
                db.execute(ddl)
        run = active(db)
        stale = run and db.execute("SELECT COUNT(DISTINCT room) FROM readings WHERE run=?", (run["id"],)).fetchone()[0] != len(ROOMS)
        if not run or stale:
            reset(db)
    yield


app = FastAPI(title="WattWise", version="2.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


SECURITY_HEADERS = {
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if auth.secure_cookie(request):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


class Login(BaseModel):
    campus_id: str = Field(max_length=64)
    password: str = Field(max_length=256)


class ClockCommand(BaseModel):
    run: str
    clock: datetime


class OccupancyCommand(ClockCommand):
    room: str
    occupants: int = Field(ge=0)


class Decision(BaseModel):
    decision: Literal["approve","reject"]


# ---------------------------------------------------------------- authentication

@app.post("/api/auth/login")
def sign_in(body: Login, request: Request, response: Response):
    return auth.login(body.campus_id, body.password, response, request.client.host if request.client else "local", request)


@app.post("/api/auth/logout")
def sign_out(request: Request, response: Response):
    return auth.logout(request, response)


@app.get("/api/auth/session")
def session(admin=Admin):
    return {k: v for k, v in admin.items() if k != "token"}


# ---------------------------------------------------------------- shared helpers

def check_clock(db, cmd):
    run = active(db)
    if run["id"] != cmd.run or run["clock"] != cmd.clock.isoformat():
        raise HTTPException(409,"Simulation changed. Refresh before trying again.")
    return cmd.run,cmd.clock


def iso(t):
    return t.isoformat()


def freshness(reading, now):
    if not reading:
        return {"fresh": False, "label": "No reading", "age_minutes": None}
    age = int((now - datetime.fromisoformat(reading["time"])).total_seconds() // 60)
    ok = age == 0 and reading["quality"] == "complete" and reading["kw"] is not None
    label = "Fresh" if ok else ("Missing value" if reading["kw"] is None else f"Stale ({age} min old)")
    return {"fresh": ok, "label": label, "age_minutes": age, "time": reading["time"], "quality": reading["quality"]}


def waste_flag(room, reading, occupants, equipment, now, rec, fresh):
    if not reading or reading["kw"] is None:
        return None
    interval_start = now - STEP
    spans = sessions(room["id"], interval_start.date())
    minute = interval_start.hour * 60 + interval_start.minute
    after_last = not spans or minute >= spans[-1][1]
    flexible = sum(d["current_kw"] for d in equipment if not d["essential"])
    excess = reading["kw"] - room["idle_kw"]
    if scheduled(room, interval_start) or occupants or excess <= 0.05 or flexible <= 0 or not after_last:
        return None
    prior = None
    if spans:
        prior = at_minute(now, spans[-1][1]).isoformat()
    if rec:
        stage = "Actionable: approval pending"
    elif any("shutdown" in d["permitted"] for d in equipment if not d["essential"] and d["current_kw"] > 0):
        stage = "Suspected: waiting for a second qualifying empty interval"
    else:
        stage = "Monitor only: no shutdown permission configured for this equipment"
    return {"room": room["id"], "room_name": room["name"], "stage": stage, "actionable": bool(rec),
            "evidence": {"scheduled_use": [f"{s // 60:02d}:{s % 60:02d}–{e // 60:02d}:{e % 60:02d}" for s, e in spans] or ["No scheduled use today"],
                         "schedule_source": "Verified BMSIT&M timetable" if room.get("timetable_room") else "Demo scenario schedule (simulated)",
                         "last_scheduled_end": prior, "occupancy": occupants, "occupancy_source": SIMULATED,
                         "meter_kw": reading["kw"], "expected_idle_kw": room["idle_kw"], "excess_kw": round(excess, 3),
                         "excess_kwh_per_interval": round(excess * 0.25, 3), "reading_time": reading["time"],
                         "freshness": fresh["label"]}}


def room_data(db, run, key, now):
    if key not in ROOMS:
        raise HTTPException(404,"Room not found")
    room = ROOMS[key]
    n, equipment = state(db,run,key,now)
    rec = db.execute("SELECT * FROM recommendations WHERE run=? AND room=? AND status='pending'",(run,key)).fetchone()
    row = db.execute("SELECT * FROM readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 1",(run,key)).fetchone()
    reading = dict(row) if row else None
    fresh = freshness(reading, now)
    flag = waste_flag(room, reading, n, equipment, now, rec, fresh)
    if not fresh["fresh"]:
        status = 'Check meter'
    elif rec:
        status = "Review needed"
    elif all(d["essential"] for d in equipment):
        status = "Protected"
    elif n > 0 and not scheduled(room,now - STEP):
        status = "After-hours occupancy"
    elif flag:
        status = "Waste suspected"
    else:
        status = "Occupied" if n else "Unoccupied"
    today = sessions(key, now.date())
    classes = college.classes_in_room(room["timetable_room"], now.date()) if room.get("timetable_room") else []
    return {"id":key,"name":room["name"],"type":room["type"],"occupants":n,"equipment":equipment,
            "reading":reading,"kw":reading["kw"] if reading else None,"status":status,"idle_kw":room["idle_kw"],
            "freshness":fresh,"flag":flag,"source":"timetable" if room.get("timetable_room") else "scenario",
            "scenario":room.get("scenario"),"timetable_room":room.get("timetable_room"),
            "schedule":[at_minute(now,m).isoformat() for m in today[0]] if today else [],
            "sessions":[[at_minute(now,s).isoformat(),at_minute(now,e).isoformat()] for s,e in today],
            "classes":classes,
            "recommendation":explain(rec) if rec else None}


def campus_series(db, run, now, keys):
    """Past 24 h actual vs day-ahead prediction, then the next 24 h forecast, with the weekly baseline."""
    past = [now - STEP * n for n in range(95, -1, -1)]
    future = [now + STEP * n for n in range(1, 97)]
    issued = json.loads(db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run, iso(now))).fetchone()[0])
    points = [{"time": iso(t), "actual": 0.0, "predicted": 0.0, "baseline": 0.0, "kind": "past"} for t in past]
    points += [{"time": iso(t), "actual": None, "predicted": 0.0, "baseline": 0.0, "kind": "forecast"} for t in future]
    single = len(keys) == 1
    for key in keys:
        actual = {r[0]: r[1] for r in db.execute("SELECT time,kw FROM readings WHERE run=? AND room=? AND time>=? AND time<=?",
                                                  (run, key, iso(past[0]), iso(now)))}
        predicted, lags, _ = forecasting.predict(db, run, key, past)
        for i, t in enumerate(past):
            p = points[i]
            p["actual"] = None if p["actual"] is None or actual.get(iso(t)) is None else p["actual"] + actual[iso(t)]
            p["predicted"] += predicted[i]
            p["baseline"] = None if p["baseline"] is None or lags[i] is None else p["baseline"] + lags[i]
        for i, f in enumerate(issued[key]):
            p = points[96 + i]
            p["predicted"] += f["kw"]
            if single and f.get("lo_kw") is not None:
                p["lo"], p["hi"] = f["lo_kw"], f["hi_kw"]
            p["baseline"] = None if p["baseline"] is None or f["baseline_kw"] is None else p["baseline"] + f["baseline_kw"]
    for p in points:
        for k in ("actual", "predicted", "baseline"):
            if p[k] is not None:
                p[k] = round(p[k], 3)
    return points


def energy_between(db, run, key, start, end):
    row = db.execute("SELECT COALESCE(SUM(kw),0)*0.25, COUNT(*), COUNT(kw) FROM readings WHERE run=? AND room=? AND time>? AND time<=?",
                     (run, key, iso(start), iso(end))).fetchone()
    return round(row[0], 3) if row[1] == row[2] else None


def upcoming_classes(now, limit=12):
    day = now.date()
    for offset in range(0, 10):
        d = day + timedelta(days=offset)
        ctx = college.day_context(d)
        if not ctx["instructional"]:
            continue
        minute = now.hour * 60 + now.minute if offset == 0 else -1
        rows = [r for r in college.timetable() if r["weekday"] == d.weekday() and r["effective_from"] <= d.isoformat()
                and r["start_min"] >= minute and r["kind"] != "activity"]
        if rows:
            rows.sort(key=lambda r: (r["start_min"], r["department"], r["section"]))
            return {"date": d.isoformat(), "calendar": ctx, "classes": rows[:limit], "total": len(rows)}
    return {"date": None, "calendar": None, "classes": [], "total": 0,
            "message": "No verified timetable entries in the next 10 days."}


def calendar_window(now, days=21):
    events = [e for e in college.calendar()["events"]
              if e["end"] >= now.date().isoformat() and e["start"] <= (now.date() + timedelta(days=days)).isoformat()]
    return events


def avoidable_history(db, run, keys, now):
    """Average avoidable kWh per room-day in the simulated history: load above idle while the room
    was empty after its last scheduled session (or its scenario schedule) ended."""
    from .simulator import ROOMS as R, sessions as S
    total = days = 0.0
    for key in keys:
        room = R[key]
        rows = db.execute("SELECT time,kw,occupants FROM readings WHERE run=? AND room=? AND time<?",
                          (run, key, iso(at_minute(now, 0)))).fetchall()
        per_day = {}
        for t, kw_, occ in rows:
            ts = datetime.fromisoformat(t) - STEP
            spans = S(key, ts.date())
            if not spans or kw_ is None:
                continue
            per_day.setdefault(ts.date(), 0.0)
            m = ts.hour * 60 + ts.minute
            if m >= spans[-1][1] and not occ:
                per_day[ts.date()] += max(0.0, kw_ - room["idle_kw"]) * 0.25
        total += sum(per_day.values())
        days += len(per_day)
    return (total / days if days else 0.0), int(days)


_EXTRAPOLATION = {}


def campus_extrapolation(db, run, now):
    if run not in _EXTRAPOLATION:
        _EXTRAPOLATION.clear()
        _EXTRAPOLATION[run] = _campus_extrapolation(db, run, now)
    return _EXTRAPOLATION[run]


def _campus_extrapolation(db, run, now):
    term = college.calendar()["term"]
    d, teaching = date.fromisoformat(term["start"]), 0
    while d.isoformat() <= term["last_working_day"]:
        teaching += d.weekday() < 5 and college.day_context(d)["instructional"]
        d += timedelta(days=1)
    per_year = teaching * 2
    lab, lab_days = avoidable_history(db, run, ["lab-a"], now)
    room, room_days = avoidable_history(db, run, ["lab-cr-202", "eab-206", "eee-402"], now)
    lab_kwh = lab * config.CAMPUS_SIMILAR_LABS * per_year
    room_kwh = room * config.CAMPUS_SIMILAR_CLASSROOMS * per_year
    return {"teaching_days_per_semester": teaching, "teaching_days_per_year": per_year,
            "lab": {"avoidable_kwh_per_room_day": round(lab, 3), "observed_room_days": lab_days,
                    "similar_rooms": config.CAMPUS_SIMILAR_LABS, **config.impact(lab_kwh)},
            "classroom": {"avoidable_kwh_per_room_day": round(room, 3), "observed_room_days": room_days,
                          "similar_rooms": config.CAMPUS_SIMILAR_CLASSROOMS, **config.impact(room_kwh)},
            "total": config.impact(lab_kwh + room_kwh),
            "assumptions": [
                f"Teaching weekdays per semester counted from the verified B.E. V semester calendar ({teaching}); a year is assumed to have two such semesters.",
                "Avoidable energy per room-day is measured on the simulated history: load above idle while the room was empty after its last scheduled session.",
                f"Campus has {config.CAMPUS_SIMILAR_LABS:.0f} labs similar to Computer Lab A and {config.CAMPUS_SIMILAR_CLASSROOMS:.0f} classrooms similar to the timetable rooms (assumed; set WATTWISE_CAMPUS_SIMILAR_*).",
                "Classroom lighting is monitor-only in this prototype, so the classroom figure assumes shutdown permission would be granted.",
                config.SOURCES["tariff"], config.SOURCES["emission"]]}


def estimates(db, run):
    rows = db.execute("SELECT r.plans,r.status FROM recommendations r WHERE r.run=? AND r.status IN ('executed','pending')", (run,)).fetchall()
    executed = sum(json.loads(r["plans"])[0]["saving"] for r in rows if r["status"] == "executed")
    pending = sum(json.loads(r["plans"])[0]["saving"] for r in rows if r["status"] == "pending")
    return round(executed, 3), round(pending, 3)


# ---------------------------------------------------------------- dashboard

@app.get("/api/overview")
def overview(admin=Admin):
    with transaction() as db:
        row = active(db)
        run,clock = row["id"],row["clock"]
        now = datetime.fromisoformat(clock)
        rooms = [room_data(db,run,k,now) for k in ROOMS]
        midnight = at_minute(now,0)
        energy = db.execute("""SELECT CASE WHEN COUNT(*) = COUNT(kw) THEN COALESCE(SUM(kw)*0.25,0) END FROM readings WHERE run=? AND time>? AND time<=?""",
                            (run,iso(midnight),clock)).fetchone()[0]
        series = db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run,clock)).fetchone()[0]
        saved = db.execute("SELECT SUM(reference_kwh-actual_kwh) FROM savings WHERE run=?", (run,)).fetchone()[0]
        estimated, pending = estimates(db, run)
        week = timedelta(days=7)
        room_energy = [{"room": r["id"], "name": r["name"], "today_kwh": energy_between(db, run, r["id"], midnight, now),
                        "last_week_kwh": energy_between(db, run, r["id"], midnight - week, now - week)} for r in rooms]
        categories = {}
        for r in rooms:
            for d in r["equipment"]:
                categories.setdefault(d["category"], {}).setdefault(r["id"], 0)
                categories[d["category"]][r["id"]] += d["current_kw"]
        return {"run":run,"clock":clock,"timezone":"Asia/Kolkata","clock_label":"Simulation clock",
                "rooms":rooms,"demand_kw":round(sum(r["kw"] for r in rooms),3) if all(r["kw"] is not None for r in rooms) else None,
                "energy_today_kwh":round(energy,3) if energy is not None else None,"saved_kwh":round(saved or 0,3),
                "estimated_kwh":estimated,"pending_estimate_kwh":pending,
                "estimated":config.impact(estimated),"saved":config.impact(saved or 0),"pending_estimate":config.impact(pending),
                "energy_today":config.impact(energy),"factors":config.factors(),
                "extrapolation":campus_extrapolation(db, run, now),
                "flags":[r["flag"] for r in rooms if r["flag"]],
                "forecast":json.loads(series),"series":campus_series(db, run, now, list(ROOMS)),
                "room_energy":room_energy,"equipment_kw":categories,
                "upcoming":upcoming_classes(now),"calendar_today":college.day_context(now.date()),
                "calendar_events":calendar_window(now),
                "evaluation":forecasting.train()[1],"data_labels":{"meters":SIMULATED,"occupancy":SIMULATED,"weather":SIMULATED,
                "savings":SIMULATED,"timetable":"Verified (BMSIT&M published PDF)","calendar":"Verified (BMSIT&M published PDF)"}}


@app.get("/api/rooms/{key}")
def room_detail(key: str, admin=Admin):
    with transaction() as db:
        run = active(db)
        now = datetime.fromisoformat(run["clock"])
        room = room_data(db,run["id"],key,now)
        room["history"] = [dict(r) for r in db.execute(
            "SELECT time,kw,occupants,quality,temperature FROM readings WHERE run=? AND room=? ORDER BY time DESC LIMIT 96",
            (run["id"],key))][::-1]
        room["series"] = campus_series(db, run["id"], now, [key])
        return room


# ---------------------------------------------------------------- forecasting

@app.get("/api/forecasting")
def forecast_view(room: str = "all", admin=Admin):
    with transaction() as db:
        row = active(db)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        keys = list(ROOMS) if room == "all" else [room]
        if any(k not in ROOMS for k in keys):
            raise HTTPException(404, "Room not found")
        issued = json.loads(db.execute("SELECT series FROM forecasts WHERE run=? AND issue=?", (run, iso(now))).fetchone()[0])
        _, evaluation = forecasting.train()
        target_days = sorted({datetime.fromisoformat(p["time"]).date() for p in issued[keys[0]]})
        rooms = []
        for key in ROOMS:
            series = issued[key]
            rooms.append({"id": key, "name": ROOMS[key]["name"], "source": "timetable" if ROOMS[key].get("timetable_room") else "scenario",
                          "forecast_kwh": round(sum(p["kw"] for p in series) * 0.25, 3),
                          "baseline_kwh": round(sum(p["baseline_kw"] or 0 for p in series) * 0.25, 3),
                          "peak_kw": max(p["kw"] for p in series),
                          "scheduled_intervals": sum(scheduled(ROOMS[key], datetime.fromisoformat(p["time"]) - STEP) for p in series),
                          "waste": {**forecasting.predicted_waste(ROOMS[key], series),
                                    "impact": config.impact(forecasting.predicted_waste(ROOMS[key], series)["kwh"])},
                          "mae": evaluation["rooms"][key]})
        temps = [forecast_temperature(datetime.fromisoformat(p["time"]) - STEP) for p in issued[keys[0]]]
        return {"run": run, "issued": iso(now), "model": forecasting.VERSION, "evaluation": evaluation,
                "horizon": {"from": issued[keys[0]][0]["time"], "to": issued[keys[0]][-1]["time"], "intervals": len(issued[keys[0]])},
                "room": room, "series": campus_series(db, run, now, keys), "rooms": rooms,
                "per_room": {k: issued[k] for k in keys},
                "contributions": None if room == "all" else forecasting.contributions(db, run, room, now),
                "contributions_all": None if room != "all" else {k: forecasting.contributions(db, run, k, now) for k in ROOMS},
                "calendar": [college.day_context(d) for d in target_days],
                "weather": {"min_c": min(temps), "max_c": max(temps), "label": "Simulated temperature forecast"},
                "inputs": [{"name": "Timetable", "detail": "Scheduled class intervals from the verified BMSIT&M timetable (timetable rooms) or the demo scenario schedule (demo rooms)."},
                           {"name": "Academic calendar", "detail": "Weekday, instructional day (term dates and holidays) and assessment days from the verified B.E. V semester calendar."},
                           {"name": "Weather", "detail": "Temperature forecast available at issue time (simulated). Observed weather is never an input."},
                           {"name": "Past load", "detail": "Observed load in the same room at the same time one week earlier."}],
                "guardrail": "No future observed data is used: occupancy and measured weather after the issue time are excluded."}


# ---------------------------------------------------------------- optimization

@app.get("/api/optimization")
def optimization(admin=Admin):
    with transaction() as db:
        row = active(db)
        run, now = row["id"], datetime.fromisoformat(row["clock"])
        pending = []
        for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND status='pending'", (run,)).fetchall():
            data = explain(rec)
            data["room_name"] = ROOMS[rec["room"]]["name"]
            data["revalidation_preview"] = actions.revalidate(db, rec, now)[1]
            pending.append(data)
        cases = []
        for key, room in ROOMS.items():
            n, equipment = state(db, run, key, now)
            window_end = at_minute(now, 1440) if key == "server-c" else max(now + timedelta(hours=2), now)
            hours = round((window_end - now).total_seconds() / 3600, 2)
            cases.append({"room": key, "name": room["name"], "occupants": n,
                          "protected": [d["label"] for d in equipment if d["essential"]],
                          "plans": planner.assess(room, equipment, n, hours),
                          "actionable": any(p["room"] == key for p in pending)})
        estimated, pend = estimates(db, run)
        saved = db.execute("SELECT SUM(reference_kwh-actual_kwh) FROM savings WHERE run=?", (run,)).fetchone()[0]
        return {"run": run, "clock": iso(now), "pending": pending, "cases": cases,
                "estimated_kwh": estimated, "pending_estimate_kwh": pend, "measured_kwh": round(saved or 0, 3),
                "estimated": config.impact(estimated), "pending_estimate": config.impact(pend),
                "measured": config.impact(saved or 0), "factors": config.factors(),
                "history": history_rows(db, run)}


def recommendation(db, rid):
    rec = db.execute("SELECT * FROM recommendations WHERE run=? AND id=?", (active(db)["id"],rid)).fetchone()
    if not rec:
        raise HTTPException(404,"Recommendation not found in this run")
    return rec


@app.get("/api/recommendations/{rid}")
def get_recommendation(rid: str, admin=Admin):
    with transaction() as db:
        return explain(recommendation(db,rid))


@app.post("/api/recommendations/{rid}/decision")
def decide(rid: str, cmd: Decision, admin=Admin):
    with transaction(True) as db:
        return actions.decide(db,recommendation(db,rid),datetime.fromisoformat(active(db)["clock"]),cmd.decision,
                              admin["campus_id"])


def history_rows(db, run):
    events = []
    for event in db.execute("""SELECT e.*,r.room,r.equipment,r.plans FROM events e JOIN recommendations r
                               ON e.recommendation=r.id WHERE e.run=? ORDER BY e.rowid DESC""",(run,)):
        intervals = [dict(r) for r in db.execute("SELECT * FROM savings WHERE recommendation=? ORDER BY time",
                                                (event["recommendation"],))]
        for i in intervals:
            i["saved_kwh"] = round(i["reference_kwh"] - i["actual_kwh"], 3)
            i["saved_inr"] = config.impact(i["saved_kwh"])["inr"]
            i["saved_co2_kg"] = config.impact(i["saved_kwh"])["co2_kg"]
        data = {k: event[k] for k in event.keys() if k != "plans"}
        events.append({**data, "room_name": ROOMS[event["room"]]["name"], "intervals":intervals,
                       "estimated_kwh": json.loads(event["plans"])[0]["saving"],
                       "saved_kwh":round(sum(r["reference_kwh"]-r["actual_kwh"] for r in intervals),3),
                       "saved":config.impact(sum(r["reference_kwh"]-r["actual_kwh"] for r in intervals)),
                       "estimated":config.impact(json.loads(event["plans"])[0]["saving"])})
    return events


@app.get("/api/actions")
def history(admin=Admin):
    with transaction() as db:
        return history_rows(db, active(db)["id"])


# ---------------------------------------------------------------- college records

@app.get("/api/college/timetable")
def timetable(department: Optional[str] = None, semester: Optional[int] = None, section: Optional[str] = None,
              room: Optional[str] = None, weekday: Optional[int] = None, on: Optional[str] = None,
              q: Optional[str] = None, admin=Admin):
    if on:
        try:
            ctx = college.day_context(date.fromisoformat(on))
        except ValueError:
            raise HTTPException(422, "Use a YYYY-MM-DD date")
    else:
        ctx = None
    rows = college.filter_timetable(department, semester, section, room, weekday, on, q)
    message = None
    if ctx and not ctx["covered"]:
        message = "No verified published calendar is imported for this date, so the timetable may not apply."
    elif ctx and not ctx["instructional"]:
        message = "No classes are expected on this date: " + (ctx["holiday"] or "outside the term or a Sunday") + "."
    all_rows = college.timetable()
    return {"rows": rows, "count": len(rows), "date_context": ctx, "message": message,
            "facets": {"departments": sorted({r["department"] for r in all_rows}),
                       "semesters": sorted({r["semester"] for r in all_rows}),
                       "sections": sorted({r["section"] for r in all_rows}, key=lambda s: (len(s), s)),
                       "rooms": sorted({x for r in all_rows for x in r["rooms"]})},
            "sources": college.sources()}


@app.get("/api/college/calendar")
def calendar(year: int, month: Optional[int] = None, admin=Admin):
    if month:
        return {**college.month_view(year, month), "meta": college.calendar()["meta"]}
    return {"year": year, "months": [college.month_view(year, m) for m in range(1, 13)], "meta": college.calendar()["meta"],
            "events": [e for e in college.calendar()["events"] if e["start"][:4] == str(year)]}


@app.get("/api/college/sources")
def college_sources(admin=Admin):
    return college.sources()


# ---------------------------------------------------------------- simulation controls (admin only)

@app.post("/api/simulation/advance")
def advance(cmd: ClockCommand, admin=Admin):
    with transaction(True) as db:
        run,start = check_clock(db,cmd)
        end = start+STEP
        sample(db,run,start)
        actions.measure(db,run,start,end)
        actions.expire(db,run,end)
        scan(db,run,end)
        forecasting.save(db,run,end)
        return {"run":run,"clock":end.isoformat()}


@app.post("/api/simulation/occupancy")
def occupancy(cmd: OccupancyCommand, admin=Admin):
    with transaction(True) as db:
        run,now = check_clock(db,cmd)
        if cmd.room not in ROOMS or cmd.occupants > ROOMS[cmd.room]["capacity"]:
            raise HTTPException(422,"Invalid room or occupant count")
        db.execute("INSERT OR REPLACE INTO overrides VALUES (?,?,?)",(run,cmd.room,cmd.occupants))
        if cmd.occupants:
            for rec in db.execute("SELECT * FROM recommendations WHERE run=? AND room=? AND status='pending'",
                                  (run,cmd.room)).fetchall():
                actions.record(db,rec,now,"invalidate","blocked",
                               "An occupant returned before execution (simulated occupancy event). Shutdown cancelled.","system")
        return room_data(db,run,cmd.room,now)


@app.post("/api/simulation/reset")
def restart(cmd: ClockCommand, admin=Admin):
    with transaction(True) as db:
        check_clock(db,cmd)
        return reset(db)


# ---------------------------------------------------------------- ingestion (devices and admins)

@app.post("/api/ingest/readings")
async def ingest_readings(request: Request):
    device = ingestion.device_for_key(request.headers.get("X-Device-Key"))
    if device:
        source, allowed = "device:" + device["device_id"], set(device["rooms"])
    elif request.headers.get("X-Device-Key"):
        raise HTTPException(401, "Unknown or inactive device key.")
    else:
        admin = auth.require_admin(request)
        source, allowed = "admin:" + admin["campus_id"], None
    body = await request.body()
    if len(body) > 2_000_000:
        raise HTTPException(413, "Batch larger than 2 MB")
    try:
        rows = ingestion.parse(body, request.headers.get("content-type", ""))
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(422, "Body must be CSV with a header row or JSON {\"readings\": [...]}") from e
    if not isinstance(rows, list):
        raise HTTPException(422, "Expected a list of readings")
    with transaction(True) as db:
        try:
            return {"source": source, **ingestion.ingest(db, rows, source, allowed)}
        except ValueError as e:
            raise HTTPException(413, str(e)) from e


@app.get("/api/data-quality")
def data_quality(admin=Admin):
    with transaction() as db:
        run = active(db)
        sim = db.execute("""SELECT COUNT(*), SUM(kw IS NULL), SUM(quality != 'complete') FROM readings WHERE run=?""",
                         (run["id"],)).fetchone()
        return {"ingested": ingestion.quality(db),
                "simulation": {"readings": sim[0], "missing_kw": sim[1] or 0, "not_complete": sim[2] or 0,
                               "label": "Simulated readings for the current run"},
                "devices": [{"device_id": d["device_id"], "rooms": d["rooms"]} for d in ingestion.devices().values()]}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
def unknown_api(path: str):
    raise HTTPException(404, "Not found")


dist = ROOT / "frontend/dist"
if dist.is_dir():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-store"})
````

---

## FILE: backend/app/planner.py

````python
"""Expected-cost planner: compare feasible operational actions over one shared horizon.

Each plan switches eligible equipment off at a different interval (now, after one interval,
or never). Plans are scored by expected cost, not just energy:

    expected cost = E[kWh] x tariff + P(someone returns after switch-off) x comfort penalty

Returns are modelled as a constant per-interval hazard derived from the room's observed history
(Laplace-smoothed, so it is never exactly zero). If someone returns before the switch-off, the
backend blocks the action and the equipment stays on. If they return after it, the equipment is
restarted (restart energy plus a comfort penalty) and stays on for the rest of the horizon.
The enumeration is exact, so the chosen plan is the true minimum of this objective.
"""
from . import config

PLANS = [("Shut down now", 0, "Switch off eligible equipment at this interval boundary."),
         ("Defer 15 min", 1, "Switch off at the next interval boundary if the room stays empty."),
         ("Keep running", None, "Original schedule. No change to equipment.")]


def return_profile(p_return, n, early_share=None):
    """Probability that the first return happens in each interval. Constant hazard by default;
    `early_share` puts that share of the return probability in the first interval."""
    if n <= 0 or p_return <= 0:
        return [0.0] * max(n, 0)
    if early_share is not None and n > 1:
        rest = p_return * (1 - early_share) / (n - 1)
        return [p_return * early_share] + [rest] * (n - 1)
    hazard = 1 - (1 - p_return) ** (1 / n)
    return [hazard * (1 - hazard) ** j for j in range(n)]


def evaluate(total_kw, device_kw, intervals, switch_at, p_return, early_share=None):
    """Exact expected outcome of switching off at interval `switch_at` (None = never)."""
    n = intervals
    profile = return_profile(p_return, n, early_share)
    other_kwh = (total_kw - device_kw) * 0.25 * n
    if switch_at is None or switch_at >= n:
        return {"kwh": total_kw * 0.25 * n, "expected_kwh": total_kw * 0.25 * n, "p_disrupt": 0.0}
    # Deterministic case (nobody returns): device on until switch_at.
    nominal = other_kwh + device_kw * 0.25 * switch_at
    expected_device, p_disrupt, restart = 0.0, 0.0, 0.0
    for j, p_j in enumerate(profile):  # first return happens during interval j
        if j < switch_at:
            on = n  # occupied before switch-off: action blocked, device stays on
        else:
            on = switch_at + (n - j)
            p_disrupt += p_j
            restart += p_j * config.RESTART_KWH
        expected_device += p_j * on
    expected_device += (1 - sum(profile)) * switch_at
    return {"kwh": nominal, "expected_kwh": other_kwh + device_kw * 0.25 * expected_device + restart, "p_disrupt": p_disrupt}


def score(plan):
    plan["expected_cost_inr"] = round(plan["expected_kwh"] * config.TARIFF_INR_PER_KWH
                                      + plan["p_disrupt"] * config.COMFORT_PENALTY_INR, 2)
    return plan


def compare(equipment, device, hours, p_return=0.0, early_share=None):
    total_kw = sum(item["current_kw"] for item in equipment)
    n = round(hours / 0.25)
    original = total_kw * hours
    kept = [d["label"] for d in equipment if d["essential"]]
    plans = []
    for action, switch_at, note in PLANS:
        r = evaluate(total_kw, device["current_kw"], n, switch_at, p_return, early_share)
        saving = round(original - r["kwh"], 3)
        plans.append(score({
            "action": action, "kwh": round(r["kwh"], 3), "saving": saving, "hours": round(hours, 2), "feasible": True,
            "note": note, "expected_kwh": round(r["expected_kwh"], 3), "expected_saving": round(original - r["expected_kwh"], 3),
            "p_disrupt": round(r["p_disrupt"], 3), "expected_comfort_minutes": round(r["p_disrupt"] * config.RESTART_MINUTES, 2),
            "impact": config.impact(saving),
            "constraints": [f"Only {device['label']} switched; it is non-essential and permits shutdown",
                            "Protected and kept on: " + (", ".join(kept) or "none"),
                            "Room must remain unoccupied; any occupant blocks execution",
                            "Backend revalidates evidence freshness and expiry at approval"]}))
    plans.sort(key=lambda plan: (plan["expected_cost_inr"], plan["kwh"]))
    best = plans[0]
    best["selected"] = True
    best["why"] = (f"Lowest expected cost among feasible plans over the same {hours:.2f} h horizon "
                   f"(₹{best['expected_cost_inr']:.2f}, including a {best['p_disrupt']:.1%} chance that someone returns "
                   f"to switched-off equipment, valued at ₹{config.COMFORT_PENALTY_INR:.0f} each). It touches only "
                   "non-essential equipment that permits shutdown in an unoccupied room.")
    return plans


def sensitivity(equipment, device, hours, observed_p):
    """Which plan wins as the return probability changes. Shows the choice is not predetermined."""
    rows = []
    cases = [("Observed history for this room", observed_p, None, "Spread evenly over the horizon"),
             ("Students often come back for forgotten items", 0.4, 0.8, "80% of returns in the first 15 min"),
             ("Evening study group usually arrives", 0.6, None, "Spread evenly over the horizon")]
    for label, p, early, shape in cases:
        plans = compare(equipment, device, hours, p, early)
        rows.append({"case": label, "p_return": round(p, 3), "timing": shape, "selected": plans[0]["action"],
                     "costs": {pl["action"]: pl["expected_cost_inr"] for pl in plans}})
    return rows


def assess(room, equipment, occupants, hours):
    """Plan comparison for a room without an actionable case, showing why each change is infeasible."""
    total_kw = sum(d["current_kw"] for d in equipment)
    keep = round(total_kw * hours, 3)
    plans = [{"action": "Keep running", "kwh": keep, "saving": 0, "feasible": True, "hours": hours,
              "note": "Original schedule.", "constraints": [], "impact": config.impact(0)}]
    for label, delay in (("Defer 15 min", 0.25), ("Shut down now", 0)):
        reasons = []
        candidates = [d for d in equipment if not d["essential"] and d["current_kw"] > 0]
        if occupants:
            reasons.append(f"Room occupied ({occupants} people, simulated): occupied-room services are preserved")
        protected = [d["label"] for d in equipment if d["essential"]]
        if not candidates:
            reasons.append("No non-essential load is running" + (f"; protected: {', '.join(protected)}" if protected else ""))
        elif not any("shutdown" in d["permitted"] for d in candidates):
            reasons.append("Running equipment is monitor-only (no shutdown permission configured)")
        saving = 0 if reasons else round(sum(d["current_kw"] for d in candidates if "shutdown" in d["permitted"])
                                         * max(0, hours - delay), 3)
        plans.append({"action": label, "kwh": round(keep - saving, 3), "saving": saving, "impact": config.impact(saving),
                      "hours": hours, "feasible": not reasons, "note": "", "constraints": reasons})
    return plans
````

---

## FILE: backend/app/portable_model.py

````python
"""Inference for the numeric regression trees exported by deployment/prepare.py."""
from math import isnan


class Forest:
    def __init__(self, trees):
        self.trees = trees

    def predict(self, rows, *, num_threads=1):
        return [sum(self.leaf(tree, row) for tree in self.trees) for row in rows]

    @staticmethod
    def leaf(node, row):
        while isinstance(node, list):
            feature, threshold, default_left, left, right = node
            value = row[feature]
            go_left = default_left if isnan(value) else value <= threshold
            node = left if go_left else right
        return node
````

---

## FILE: backend/app/simulator.py

````python
"""Simulated meters, occupancy and equipment for the demo floor.

Schedules come from two places. The three demo rooms keep their scenario sessions. Rooms with a
`timetable_room` take their sessions from the verified BMSIT&M timetable. Both are gated by the
verified academic calendar: holidays and dates outside the term have no scheduled use.
Occupancy counts, weather, equipment telemetry and meter readings are simulated.
"""
import json
import math
import random
import zlib
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import uuid4

from . import college
from .storage import ROOT

ROOMS = {r["id"]: r for r in json.loads((ROOT / "scenarios/floor.json").read_text(encoding="utf-8-sig"))}
STEP = timedelta(minutes=15)
IST = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 12, 10, 16, tzinfo=IST)
MIDNIGHT = START.replace(hour=0)
HISTORY_START = MIDNIGHT - timedelta(weeks=7)


def minutes(t):
    return t.hour * 60 + t.minute


@lru_cache(maxsize=8192)
def sessions(key, day):
    """Scheduled (start, end) minute ranges for one room on one date."""
    room = ROOMS[key]
    ctx = college.day_context(day)
    if room.get("timetable_room"):
        spans = sorted((r["start_min"], r["end_min"]) for r in college.classes_in_room(room["timetable_room"], day))
        merged = []
        for start, end in spans:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        return tuple(merged)
    if room["session"] and day.weekday() < 5 and ctx["instructional"]:
        return (tuple(room["session"]),)
    return ()


def scheduled(room, t):
    m = minutes(t)
    return any(s <= m < e for s, e in sessions(room["id"], t.date()))


def instructional(t):
    return college.day_context(t.date())["instructional"]


def assessment(t):
    return college.day_context(t.date())["assessment"] is not None


@lru_cache(maxsize=8192)
def equipment_window(key, day):
    """Minutes during which non-essential equipment runs under the original (unoptimised) schedule."""
    room = ROOMS[key]
    if room.get("timetable_room"):
        spans = sessions(key, day)
        if not spans:
            return None
        # Simulated: staff switch lights on before the first class and often leave them on afterwards.
        # The lag is random per room and day (seeded), so it is not recoverable from model features.
        lag = rng(key, day.isoformat()).choice([0, 0, 15, 15, 30, 45, 60, 90])
        return spans[0][0] - 15, spans[-1][1] + lag
    if day.weekday() < 5 and college.day_context(day)["instructional"]:
        return 540, room["base_end"]
    return None


def rng(*parts):
    """Seeded random generator for one key, so every run reproduces the same synthetic data."""
    return random.Random(zlib.crc32("|".join(map(str, parts)).encode()))


def forecast_temperature(t):
    return round(26 + 4 * math.sin((minutes(t) - 540) * math.tau / 1440)
                 + 1.5 * math.cos(t.toordinal() / 4), 1)


def temperature(t):
    # Observed weather includes a disturbance unavailable at forecast issue time.
    return round(forecast_temperature(t) + 0.8 * math.sin(t.toordinal() * 1.7 + minutes(t) / 90), 1)


def occupancy(room, t):
    if scheduled(room, t):
        if room.get("timetable_room"):
            # Simulated attendance between 80% and 100% of the simulated headcount.
            return round(room["headcount"] * (0.8 + 0.2 * abs(math.sin(t.toordinal() + minutes(t) / 55))))
        return 18 if room["id"] == "lab-a" else 22
    if room["id"] == "class-b" and t.weekday() < 5 and instructional(t) and 960 <= minutes(t) < 1080:
        return 6
    # Simulated history: now and then a student comes back to Lab A in the evening (never on the demo day).
    if (room["id"] == "lab-a" and t.date() < START.date() and t.weekday() < 5 and instructional(t)
            and t.toordinal() % 11 == 0 and 1020 <= minutes(t) < 1050):
        return 2
    return 0


def at_minute(t, minute):
    return t.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=minute)


def devices(room, t, occupants, switched=()):
    window = equipment_window(room["id"], t.date())
    result = []
    for item in room["equipment"]:
        on = item["essential"] or occupants > 0 or bool(window and window[0] <= minutes(t) < window[1])
        if item["id"] in switched and not item["essential"] and occupants == 0:
            on = False
        result.append({**item, "state": "on" if on else "off", "current_kw": item["kw"] if on else 0})
    return result


def historical_kw(room, end):
    t = end - STEP
    load = sum(d["current_kw"] for d in devices(room, t, occupancy(room, t)))
    # Deterministic variation in class utilization, cooling and occasional evening sessions.
    day = t.toordinal()
    if room["id"] == "lab-a" and day % 4 and not scheduled(room, t) and minutes(t) >= 960:
        load = room["idle_kw"]
    if room["id"] == "server-c":
        load += 0.08 * (temperature(t) - 25)
    if scheduled(room, t):
        load += 0.3 * math.sin(day + minutes(t) / 160)
    # Unmodelled variation: meter noise plus behaviour the features cannot see (seeded, reproducible).
    r = rng(room["id"], t.isoformat())
    load += r.gauss(0, 0.03 + 0.05 * load)
    if r.random() < 0.02 and not scheduled(room, t):
        load += sum(d["kw"] for d in room["equipment"] if not d["essential"]) * 0.5
    return round(max(load, 0), 3)


def new_run(db):
    run = uuid4().hex
    db.execute("INSERT INTO runs VALUES (?,?)", (run, START.isoformat()))
    t = HISTORY_START + STEP
    rows = []
    while t <= START:
        for key, room in ROOMS.items():
            n = occupancy(room, t - STEP)
            kw = historical_kw(room, t) if t <= MIDNIGHT else sum(
                d["current_kw"] for d in devices(room, t - STEP, n))
            rows.append((run, key, t.isoformat(), kw, n, temperature(t - STEP), "complete"))
        t += STEP
    db.executemany("INSERT INTO readings VALUES (?,?,?,?,?,?,?)", rows)
    return run


def state(db, run, key, t, reference=False):
    room = ROOMS[key]
    override = db.execute("SELECT occupants FROM overrides WHERE run=? AND room=?", (run,key)).fetchone()
    n = override[0] if override else occupancy(room, t)
    switched = [] if reference else [r[0] for r in db.execute(
        "SELECT equipment FROM switches WHERE run=? AND room=? AND until_time>?", (run,key,t.isoformat()))]
    return n, devices(room, t, n, switched)


def switch_off(db, rec):
    db.execute("INSERT OR REPLACE INTO switches VALUES (?,?,?,?)",
               (rec["run"],rec["room"],rec["equipment"],rec["horizon"]))


def sample(db, run, start):
    end = (start + STEP).isoformat()
    for key in ROOMS:
        n, equipment = state(db, run, key, start)
        kw = sum(d["current_kw"] for d in equipment)
        db.execute("INSERT INTO readings VALUES (?,?,?,?,?,?,?)",
                   (run,key,end,kw,n,temperature(start),"complete"))
    db.execute("UPDATE runs SET clock=? WHERE id=?", (end,run))
````

---

## FILE: backend/app/storage.py

````python
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, clock TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS readings (
 run TEXT, room TEXT, time TEXT, kw REAL, occupants INTEGER, temperature REAL, quality TEXT,
 PRIMARY KEY(run,room,time)
);
CREATE TABLE IF NOT EXISTS overrides (
 run TEXT, room TEXT, occupants INTEGER, PRIMARY KEY(run,room)
);
CREATE TABLE IF NOT EXISTS switches (
 run TEXT, room TEXT, equipment TEXT, until_time TEXT, PRIMARY KEY(run,room,equipment)
);
CREATE TABLE IF NOT EXISTS recommendations (
 id TEXT PRIMARY KEY, run TEXT, room TEXT, issued TEXT, expiry TEXT, horizon TEXT,
 equipment TEXT, evidence TEXT, plans TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS events (
 recommendation TEXT PRIMARY KEY, run TEXT, time TEXT, actor TEXT, decision TEXT, outcome TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS savings (
 run TEXT, recommendation TEXT, time TEXT, reference_kwh REAL, actual_kwh REAL,
 PRIMARY KEY(run,recommendation,time)
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, campus_id TEXT, csrf TEXT, issued TEXT, last_seen TEXT, expires TEXT
);
CREATE TABLE IF NOT EXISTS measurements (
 room TEXT, interval_end TEXT, kw REAL, occupants INTEGER, temperature_c REAL, source TEXT, received TEXT,
 PRIMARY KEY(room, interval_end)
);
CREATE TABLE IF NOT EXISTS quarantine (
 received TEXT, source TEXT, row_index INTEGER, room TEXT, raw TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS login_attempts (
 campus_id TEXT, client TEXT, time REAL
);
CREATE INDEX IF NOT EXISTS login_attempts_id ON login_attempts(campus_id, time);
CREATE INDEX IF NOT EXISTS readings_room_time ON readings(run, room, time);
CREATE TABLE IF NOT EXISTS forecasts (
 run TEXT, issue TEXT, series TEXT NOT NULL, PRIMARY KEY(run,issue)
);
"""


@contextmanager
def transaction(write=False):
    if os.getenv("WATTWISE_HOSTED") == "1":
        from .hosted_storage import cloud_transaction
        with cloud_transaction(write) as db:
            yield db
        return
    path = Path(os.getenv("WATTWISE_DB", ROOT / "runtime" / "wattwise.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()


def active(db):
    return db.execute("SELECT * FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
````

---

## FILE: config/admins.json

````json
{
  "admins": [
    {
      "campus_id": "BMSIT-DEMO-ADMIN-01",
      "name": "Ananya Rao",
      "role": "Campus Facilities Administrator",
      "password_hash": "pbkdf2_sha256$240000$c971a92ba61459339a7356b4bbf4bf85$1275e4b482c5b450635d05526ea0669a61341e0c6ac43fb62cc98190e146dbc6",
      "active": true,
      "fictional": true
    }
  ]
}
````

---

## FILE: config/devices.json

````json
{
  "devices": [
    {
      "device_id": "ESP32-LAB-A-01",
      "rooms": [
        "lab-a"
      ],
      "key_sha256": "278b4a7b38e5b74a4c4a5a7390c89a90f75d1be51834081ee9dcc7c745cd62dd",
      "active": true,
      "fictional": true
    }
  ]
}
````

---

## FILE: deployment/prepare.py

````python
"""Stage the Vercel project from source, synthetic data and the built React frontend."""
import gzip
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import forecasting
from backend.app.main import reset
from backend.app.storage import SCHEMA
from backend.app.portable_model import Forest

DEST = ROOT / ".vercel-deploy" / "wattwise-campus-console"


def export_tree(node):
    if "leaf_value" in node:
        return node["leaf_value"]
    if node["decision_type"] != "<=" or node["missing_type"] == "Zero":
        raise ValueError("Unsupported tree split")
    return [node["split_feature"], node["threshold"], node["default_left"],
            export_tree(node["left_child"]), export_tree(node["right_child"])]


def main():
    app_dir = DEST / "backend" / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    for source in (ROOT / "backend/app").glob("*.py"):
        shutil.copy2(source, app_dir / source.name)
    shutil.copytree(ROOT / "scenarios", DEST / "scenarios", dirs_exist_ok=True)
    # Admin accounts are not bundled: set WATTWISE_ADMINS_FILE on the host to a file created with
    # `python -m backend.app.auth`.
    shutil.copytree(ROOT / "frontend/dist", DEST / "public", dirs_exist_ok=True)
    models, metrics = forecasting.train()
    trees = {key: [export_tree(tree["tree_structure"]) for tree in model.dump_model()["tree_info"]]
             for key, model in models.items()}
    (app_dir / "trained.json").write_text(json.dumps({"models": trees, "evaluation": metrics}), encoding="utf-8")
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        reset(db)
        db.commit()
        (app_dir / "seed.sqlite3.gz").write_bytes(gzip.compress(db.serialize()))
        # Compare the hosted and native predictors on the full evaluation week.
        for key, room in forecasting.ROOMS.items():
            rows = []
            for i in range(7 * 96):
                target = forecasting.MIDNIGHT - i * forecasting.STEP
                lag = forecasting.historical_kw(room, target - forecasting.WEEK)
                rows.append(forecasting.features(room, target, lag))
            native = models[key].predict(rows, num_threads=1)
            portable = Forest(trees[key]).predict(rows)
            if any(abs(a - b) > 1e-9 for a, b in zip(native, portable, strict=True)):
                raise ValueError("Model export mismatch for " + key)
    finally:
        db.close()
    (DEST / "api").mkdir(exist_ok=True)
    (DEST / "api/index.py").write_text('import os\nos.environ["WATTWISE_HOSTED"] = "1"\nfrom backend.app.main import app\n', encoding="utf-8")
    (DEST / ".python-version").write_text("3.13\n", encoding="utf-8")
    (DEST / "requirements.txt").write_text("fastapi==0.162.0\nhttpx==0.28.1\nuvicorn==0.54.0\n", encoding="utf-8")
    config = {
        "framework": None, "outputDirectory": "public", "regions": ["iad1"],
        "functions": {"api/index.py": {"includeFiles": "{backend/**,scenarios/**,config/**}", "maxDuration": 60}},
        "rewrites": [{"source": "/api/:path*", "destination": "/api/index"}],
        "headers": [{"source": "/((?!assets/).*)", "headers": [{"key": "Cache-Control", "value": "no-store"}]}],
    }
    (DEST / "vercel.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    (DEST / ".vercelignore").write_text(".env*\n__pycache__/\n*.pyc\n", encoding="utf-8")
    print(f"Staged {DEST.name}. All 2,016 exported model predictions matched.")


if __name__ == "__main__":
    main()
````

---

## FILE: docs/BENCHMARK.md

````markdown
# Benchmark

Measured by `python -m scripts.benchmark` on Linux-6.18.44-fc-v1523-x86_64-with-glibc2.39, Python 3.13.18, single thread. Synthetic rooms are clones of the 7 templates.

| Task | Rooms | Time |
| --- | ---: | ---: |
| Train LightGBM (5 weeks, 15-min) | 100 | 1.9 s |
| Forecast next 96 intervals | 100 | 14 ms |
| Forecast next 96 intervals | 1000 | 118 ms |
| Train LightGBM (5 weeks, 15-min) | 1000 | 12.6 s |

| Endpoint (7 rooms) | Median | p95 |
| --- | ---: | ---: |
| `GET /api/overview` | 21 ms | 30 ms |
| `GET /api/forecasting?room=lab-a` | 20 ms | 25 ms |
| `GET /api/optimization` | 5 ms | 6 ms |
| `GET /api/college/timetable` | 14 ms | 19 ms |

Scaling path: training is per room and embarrassingly parallel (worker queue); forecasts are cached per issue time; readings move to a partitioned time-series table (PostgreSQL/TimescaleDB) keyed by room and interval; the API is stateless apart from the session table.
````

---

## FILE: docs/DEMO_SCRIPT.md

````markdown
# Demo script and likely questions

Run the demo **locally** (`run.bat`, http://127.0.0.1:8765). The hosted build in `deployment/` is untested, so don't use it on stage. Record a backup video of this exact run (Windows: Win + Alt + R starts and stops Xbox Game Bar recording; or use OBS).

Login: `BMSIT-DEMO-ADMIN-01` / `WattWise-Demo-2026`. Press **Reset** before you start. The clock goes to Thu 10 Dec, 16:00 IST.

## The story (about 4 minutes)

1. **Welcome → Login.** "Admin-only prototype. Server-side sessions, no student accounts."
2. **Dashboard → Overview.** Point at the live demand, energy today with ₹ and CO₂, and the actual vs forecast chart. Open **Class timetable** and **Academic calendar** for a moment: "These are the real BMSIT&M V-sem timetables and calendar, with source links. They are inputs to the model."
3. **Forecasting.** Pick Computer Lab A. Show the 80% band, the model beating the same-time-last-week baseline in every fold, and the line that says the data is simulated.
4. **Advance 15 min twice** (clock reaches 16:30). Lab A has been empty for two intervals with workstations still on (2.4 kW), so a **waste flag** appears on the Dashboard.
5. **Open the evidence.** Open the room drill-down for Lab A: the scheduled session ended at 16:00, occupancy is 0, and the meter still reads 2.4 kW.
6. **Optimization → Plan comparison.** Read the banner at the top first: "Switch off Computer Lab A workstations now: save 4.0 kWh, ₹28.80, 2.9 kg CO₂." Then scroll down: three plans over the same horizon: keep running 4.8 kWh, defer 1.3 kWh, shut down now 0.8 kWh. The planner picks shutdown, which saves an estimated 4.0 kWh. Show the 11.8% return risk and the sensitivity table, where Defer or Keep running wins when the return risk is high.
7. **Approve** (the button is in the banner). Then **Advance 15 min** eight times. The measured savings climb from 0.5 kWh after the first interval to 4.0 kWh after the eighth. Show **Action history**: each saving is traced to an action and a meter interval.
8. **Returning occupant.** Press Reset, Advance twice, then **Returning occupant (Lab A)**. In Action history the shutdown is **blocked**: "An occupant returned before execution."
9. **Server Room C** (Rooms & equipment): marked essential, so it is never switched off.

## Likely questions

**Is the accuracy real?**
The meter data is simulated, and we say so on every screen. On that data the LightGBM model beats the same-time-last-week baseline in all three rolling test windows (campus MAE 0.46 vs 0.78 kW in the last one). The data is generated from the same timetable and calendar the model uses, so this shows the pipeline works, not real-world accuracy. The ingestion endpoint is ready to take real meter data; that is the next step.

**Does the ingestion endpoint change the dashboard?**
Not yet. It authenticates devices, validates, deduplicates, quarantines bad rows and stores readings, and the Data quality tab reports on them. The demo itself runs on the simulated meters (see `docs/INGESTION_TEST.md`).

**How much would a campus save?**
It is an estimate built on stated assumptions: ₹7.20/kWh (KERC HT tariff, secondary source), 0.727 kg CO₂/kWh (CEA), 40 similar labs and 150 classrooms, and teaching days from the calendar. That gives about 38,700 kWh, ₹2.78 lakh and 28 t CO₂ a year. Every assumption can be changed in `backend/app/config.py`.

**Why is the biggest load untouched?**
Server Room C is marked essential on purpose. Servers and cooling must keep running, so the planner never proposes switching them off. It saves only on non-essential loads in empty rooms.

**What stops it switching off an occupied room?**
Nothing runs without an admin's approval. Before executing, the backend checks occupancy, data freshness, permissions and expiry again, and a returning occupant blocks the action.

**Is the timetable real?**
Yes. It is transcribed from BMSIT&M's published V-sem CSE and EEE PDFs, with a source link on every record. The rows that drive the demo were checked against the PDFs by a team member (see `docs/HUMAN_SPOT_CHECK.md`). *Only say this once someone has actually filled in that sheet.*

**What about privacy?**
Only aggregate occupant counts per room are accepted. Any extra field, such as a MAC address, rejects the row. No student accounts or names are stored.

**Does the design follow the requested studio style?**
It is our own interpretation. No style reference was supplied and Superdesign was not available, so we don't claim it matches.
````

---

## FILE: docs/HUMAN_SPOT_CHECK.md

````markdown
# Human spot-check sheet (do this before the demo)

The timetable and calendar were transcribed and re-checked by the same AI. A person should tick these against the official PDFs so the team can honestly say "verified by a human". These rows are chosen because they are the ones that drive the demo rooms on demo day (Thursday).

**Sources**
- CSE V sem timetable: https://bmsit.ac.in/img/pdf/timetable/5cse.pdf
- EEE V sem timetable: https://bmsit.ac.in/img/pdf/timetable/5eee.pdf
- B.E. V sem calendar: https://bmsit.ac.in/admin/photo/announcement/197.pdf

Checked by: ______________________  Date: ____________

## Timetable rows (Thursday)

| # | PDF page | Room | Section | Periods | Time | Subject as imported | Matches? (Y/N) | Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 5cse.pdf p.1 | Lab-CR-202 | CSE A | I | 08:30–09:25 | TOC | | |
| 2 | 5cse.pdf p.1 | Lab-CR-202 | CSE A | III-IV | 10:40–12:30 | WEB LAB | | |
| 3 | 5cse.pdf p.1 | Lab-CR-202 | CSE A | V-VI | 13:25–15:15 | REMEDIAL CLASS | | |
| 4 | 5cse.pdf p.10 | EAB-206 | CSE J | II | 09:25–10:20 | SEPM | | |
| 5 | 5cse.pdf p.10 | EAB-206 | CSE J | V-VI | 13:25–15:15 | Environmental Studies Project | | |
| 6 | 5cse.pdf p.10 | EAB-206 | CSE J | VII | 15:15–16:10 | Library | | |
| 7 | 5cse.pdf p.5 | CVR 411C | CSE E | III-IV | 10:40–12:30 | Web-Lab | | |
| 8 | 5cse.pdf p.6 | CVR 411C | CSE F | I-II | 08:30–10:20 | CN-Lab | | |
| 9 | 5eee.pdf p.1 | 402 | EEE | III | 10:40–11:35 | M&E | | |
| 10 | 5eee.pdf p.1 | 402 | EEE | V-VII | 13:25–16:10 | MP | | |

Also check the period times printed at the top of each sheet: I 08:30, II 09:25, III 10:40, IV 11:35, V 13:25, VI 14:20, VII 15:15–16:10.

## Calendar events

| # | Date(s) | Event as imported | Matches? (Y/N) |
| --- | --- | --- | --- |
| 1 | 28 Aug | Commencement of V Semester Classes | |
| 2 | 16–18 Dec | Internal Assessment 2 | |
| 3 | 31 Dec | Last Working Day of V Semester classes | |

If anything does not match, edit `scenarios/bmsit/timetable_cse_5.txt`, `timetable_eee_5.txt` or `calendar_be_5.json`, restart the app, and record the change in `docs/VERIFICATION_LOG.md`.
````

---

## FILE: docs/INGESTION_TEST.md

````markdown
# Ingestion end-to-end test (11 Dec 2026)

Run against a fresh local server (`uvicorn backend.app.main:app`, empty database), logged in as the demo admin.

| Step | Result |
| --- | --- |
| `GET /api/data-quality` before | 0 measurements |
| `POST /api/ingest/readings` with `examples/readings_sample.csv` and the demo device key | `received 4, accepted 4, duplicates 0, quarantined 0` |
| Same POST again (resend) | `received 4, accepted 0, duplicates 4` (idempotent) |
| `GET /api/data-quality` after | 4 measurements for Computer Lab A, 0 gaps, 0 flatlines, 0 outliers |
| `GET /api/overview` before vs after | byte-identical |
| `GET /api/forecasting?room=lab-a` before vs after | byte-identical |

**Conclusion.** The endpoint authenticates the device, validates, deduplicates, quarantines and stores readings, and the Data quality tab reports on them. Ingested readings do **not** yet drive the dashboard, forecasts or planner. The honest claim is: "the endpoint validates and stores device data; the demo runs on simulated meters."
````

---

## FILE: docs/VERIFICATION_LOG.md

````markdown
# College data verification log

Date: 11 Dec 2026. The source PDFs were downloaded from bmsit.ac.in and rendered as page images. They are scans without a text layer. Each record was transcribed from those images. The sample below was then re-checked cell by cell against the same rendered pages. Rows were sampled with `random.seed(2026)`.

## Timetable sample (12 rows)

| Source | Section | Day | Periods | Time | Imported subject | Room | Matches PDF |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5cse.pdf p.4 | D | Wednesday | VI-VII | 14:20–16:10 | Mandatory Course-Yoga | CVR-CR-205 | Yes |
| 5cse.pdf p.4 | D | Thursday | II | 09:25–10:20 | SEPM | CVR-CR-205 | Yes |
| 5cse.pdf p.9 | 9 | Monday | IV | 11:35–12:30 | CRC | EAB 205 | Yes |
| 5cse.pdf p.9 | 9 | Wednesday | V | 13:25–14:20 | Library | EAB 205 | Yes |
| 5cse.pdf p.12 | L | Monday | II | 09:25–10:20 | SEPM | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Wednesday | II | 09:25–10:20 | SEPM | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Wednesday | III | 10:40–11:35 | TOC | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Thursday | III | 10:40–11:35 | CN | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Friday | II | 09:25–10:20 | SEPM | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Friday | V-VI | 13:25–15:15 | Proctoring | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Saturday | III-IV | 10:40–12:30 | Department Activity | EAB-209 | Yes |
| 5eee.pdf p.1 | – | Wednesday | VI-VII | 14:20–16:10 | NCMC | 402 | Yes |

## Calendar sample (10 events, 197.pdf)

| Date(s) | Event | Matches PDF |
| --- | --- | --- |
| 28 Aug | Commencement of V Semester Classes | Yes |
| 14 Sep | Ganesha Chaturthi | Yes |
| 2 Oct | Gandhi Jayanti | Yes |
| 12–13 Oct | Mini project Review I | Yes |
| 22–23 Oct | Evaluation of CCA1 | Yes |
| 29–31 Oct | Internal Assessment | Yes |
| 10 Nov | Balipadyami | Yes |
| 27 Nov | Kanakadasa Jayanti | Yes |
| 16–18 Dec | Internal Assessment 2 | Yes |
| 31 Dec | Last Working Day of V Semester classes | Yes |

## Caveats

- The same person (Claude) did both the transcription and this re-check. A human should spot-check a few rows against the PDFs before the demo.
- On the sheets, sections L and M both print Class Room EAB-209. This is imported as printed.
- Saturdays shaded red without a label on the calendar are not treated as holidays, because the sheet gives no reason for the shading.
````

---

## FILE: examples/README.md

````markdown
# Ingestion examples

Post the sample CSV with the fictional demo device key (Windows PowerShell or Command Prompt):

```
curl -X POST http://127.0.0.1:8765/api/ingest/readings -H "X-Device-Key: demo-esp32-lab-a-key-2026" -H "Content-Type: text/csv" --data-binary @examples/readings_sample.csv
```

The response counts accepted, duplicate and quarantined rows. Send it twice to see idempotency.
Open Dashboard → Data quality to see the report. `esp32_meter_client.ino` shows the device side.
Device keys are registered in `config/devices.json` as SHA-256 hashes. The demo key is fictional; issue new keys before any real deployment.
Ingested measurements are validated and stored separately from the simulation. The forecasting and planner demo still run on the simulated meters.
````

---

## FILE: examples/esp32_meter_client.ino

````cpp
// WattWise ESP32 meter client (example). Posts one aggregate reading per 15-minute interval.
// Privacy: the device sends only average kW and an aggregate occupant count. No MAC addresses,
// images or personal identifiers leave the device.
#include <WiFi.h>
#include <HTTPClient.h>
#include <time.h>

const char* WIFI_SSID   = "YOUR_SSID";
const char* WIFI_PASS   = "YOUR_PASSWORD";
const char* ENDPOINT    = "https://your-wattwise-host/api/ingest/readings";
const char* DEVICE_KEY  = "set-in-provisioning-not-in-source";   // issued per device, stored hashed on the server
const char* ROOM_ID     = "lab-a";

double energyWh = 0;            // accumulate from your CT clamp / energy IC (e.g. PZEM-004T)
int occupantCount = 0;          // from an aggregate people counter, never per-person data

void setup() {
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(500);
  configTzTime("IST-5:30", "pool.ntp.org");
}

void loop() {
  struct tm now;
  getLocalTime(&now);
  // ... sample the meter every second and add to energyWh ...
  if (now.tm_min % 15 == 0 && now.tm_sec == 0) {
    char ts[32];
    strftime(ts, sizeof ts, "%Y-%m-%dT%H:%M:00+05:30", &now);
    double avgKw = energyWh / 1000.0 / 0.25;   // average kW over the interval
    String body = String("{\"readings\":[{\"room\":\"") + ROOM_ID + "\",\"interval_end\":\"" + ts +
                  "\",\"kw\":" + String(avgKw, 3) + ",\"occupants\":" + occupantCount + "}]}";
    HTTPClient http;
    http.begin(ENDPOINT);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-Device-Key", DEVICE_KEY);
    int status = http.POST(body);   // resending the same interval is safe: the server deduplicates
    http.end();
    if (status == 200) energyWh = 0;   // keep accumulating and retry on failure
    delay(1000);
  }
  delay(200);
}
````

---

## FILE: examples/readings_sample.csv

````csv
room,interval_end,kw,occupants,temperature_c
lab-a,2026-12-01T16:15:00+05:30,2.41,0,27.8
lab-a,2026-12-01T16:30:00+05:30,2.39,0,27.6
lab-a,2026-12-01T16:45:00+05:30,0.42,0,27.4
lab-a,2026-12-01T17:00:00+05:30,0.40,0,27.1
````

---

## FILE: frontend/DESIGN.md

````markdown
---
version: v2.2
name: WattWise admin console
direction: restrained operations console (our own interpretation of the requested "Atmy Communications Studio style"; no reference was supplied and Superdesign was not available, so no match is claimed)
colors:
  paper: "#f5f6f8"
  surface: "#ffffff"
  ink: "#111827"
  accent: "#1d5fd1"
  series: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
---

## Direction

An editorial studio look: warm paper, oversized ink headlines, thin rules, rounded cards and one signal accent (orange) reserved for focus, the "now" marker and the primary action hover. The taskbar is translucent (backdrop blur) and holds exactly three primary menus: Dashboard, Forecasting and Optimization. The admin name, role and Log out are utility controls on the right. A simulation bar under the taskbar shows the simulation clock in Asia/Kolkata and the demo controls.

## Screens

Welcome → Admin Login → Dashboard (Overview, Rooms & equipment, Class timetable, Academic calendar, Room detail) → Forecasting → Optimization (Plan comparison, Action history).

## Data rules

- "Simulated" pills mark meter, occupancy, weather, telemetry and savings values. "Verified source" pills mark imported college records.
- Charts use one axis and one unit (kW or kWh, never mixed), a legend, exact value labels or tooltips, and a table nearby. Categorical colors follow the entity in a fixed order.
- Status colors are always paired with a word.
````

---

## FILE: frontend/index.html

````html
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f4f2ec"><title>WattWise · Campus energy operations</title></head>
<body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body></html>
````

---

## FILE: frontend/package.json

````json
{
  "name": "wattwise-console",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": { "build": "vite build" },
  "dependencies": { "react": "19.2.0", "react-dom": "19.2.0" },
  "devDependencies": { "vite": "7.3.0" }
}
````

---

## FILE: frontend/src/api/client.js

````javascript
let csrf = '';
export function setCsrf(token) { csrf = token || ''; }

export class AuthError extends Error {}

export async function request(path, body) {
  const options = {credentials: 'same-origin', headers: {}};
  if (body !== undefined) {
    options.method = 'POST';
    options.headers = {'Content-Type': 'application/json', 'X-CSRF-Token': csrf};
    options.body = JSON.stringify(body);
  }
  const response = await fetch('/api' + path, options);
  if (response.status === 401) {
    const problem = await response.json().catch(() => ({}));
    window.dispatchEvent(new CustomEvent('wattwise:signed-out', {detail: problem.detail}));
    throw new AuthError(problem.detail || 'Sign in required.');
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Request failed (' + response.status + ').');
  }
  return response.json();
}

const ist = (opts) => new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Kolkata', ...opts});
export const time = iso => iso ? ist({hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).format(new Date(iso)) : '–';
export const date = iso => ist({day: '2-digit', month: 'short', year: 'numeric'}).format(new Date(iso));
export const day = iso => ist({weekday: 'short', day: '2-digit', month: 'short'}).format(new Date(iso));
export const stamp = iso => iso ? day(iso) + ', ' + time(iso) + ' IST' : '–';
export const fmt = (n, digits = 2) => n == null ? 'Unavailable' : Number(n).toLocaleString('en-GB', {maximumFractionDigits: digits, minimumFractionDigits: Math.min(1, digits)});
export const kw = n => n == null ? 'Unavailable' : fmt(n) + ' kW';
export const kwh = n => n == null ? 'Unavailable' : fmt(n) + ' kWh';
export const ROOM_COLORS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
export function roomColor(rooms, id) { return ROOM_COLORS[Math.max(0, rooms.findIndex(r => (r.id || r.room) === id)) % 8]; }
export const go = path => { window.location.hash = path; };
export const inr = n => n == null ? '–' : '₹' + Number(n).toLocaleString('en-IN', {maximumFractionDigits: n >= 1000 ? 0 : 2, minimumFractionDigits: n >= 1000 ? 0 : 2});
export const co2 = n => n == null ? '–' : (n >= 1000 ? fmt(n / 1000, 2) + ' t' : fmt(n, 2) + ' kg') + ' CO₂';
export const impact = i => i ? inr(i.inr) + ' · ' + co2(i.co2_kg) : '';
export const pct = n => n == null ? '–' : fmt(100 * n, 1) + '%';
````

---

## FILE: frontend/src/components/charts.jsx

````jsx
import React, {useLayoutEffect, useRef, useState} from 'react';
import {fmt, time, day} from '../api/client';

function useWidth(initial = 640) {
  const ref = useRef(null);
  const [width, setWidth] = useState(initial);
  useLayoutEffect(() => {
    const resize = () => ref.current && setWidth(Math.max(260, ref.current.clientWidth));
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

const niceTop = max => {
  if (!(max > 0)) return 1;
  const step = Math.pow(10, Math.floor(Math.log10(max)));
  return [1, 2, 2.5, 5, 10].map(m => m * step).find(v => v >= max) ;
};

export function Legend({items}) {
  return <ul className="legend" aria-label="Legend">{items.map(item =>
    <li key={item.label}><i className={item.dash ? 'swatch dash' : 'swatch'} style={{'--c': item.color}}/>{item.label}
      {item.value != null && <b>{item.value}</b>}</li>)}</ul>;
}

/** Line chart with a crosshair tooltip. One y-axis, one unit. */
export function LineChart({points, series, unit, nowIndex, height = 260, label, band}) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const values = points.flatMap(p => [...series.map(s => p[s.key]), band ? p.hi : null]).filter(v => v != null);
  const top = niceTop(Math.max(...values, 0.1) * 1.08);
  const left = 44, right = width - 12, bottom = height - 28, plotTop = 12;
  const x = i => left + i * (right - left) / Math.max(1, points.length - 1);
  const y = v => bottom - v * (bottom - plotTop) / top;
  const path = key => points.map((p, i) => p[key] == null ? '' :
    ((i && points[i - 1][key] != null) ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(p[key]).toFixed(1)).join(' ');
  const tickEvery = width < 520 ? 48 : 24;
  const ticks = points.map((p, i) => i).filter(i => i % tickEvery === 0 || i === points.length - 1);
  function move(e) {
    const box = e.currentTarget.getBoundingClientRect();
    const i = Math.round((e.clientX - box.left - left) / (right - left) * (points.length - 1));
    setHover(i >= 0 && i < points.length ? i : null);
  }
  const hp = hover != null ? points[hover] : null;
  return <div className="chart" ref={ref}>
    <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}
      onMouseMove={move} onMouseLeave={() => setHover(null)}>
      <text x="0" y="-8" className="axis-unit">{unit}</text>
      {[0, .25, .5, .75, 1].map(f => <g key={f}><line x1={left} x2={right} y1={y(top * f)} y2={y(top * f)} className="grid"/>
        <text x={left - 6} y={y(top * f) + 4} textAnchor="end" className="tick">{fmt(top * f, 1)}</text></g>)}
      {nowIndex != null && <g><line x1={x(nowIndex)} x2={x(nowIndex)} y1={plotTop} y2={bottom} className="now-line"/>
        <text x={x(nowIndex) + 4} y={plotTop + 10} className="tick">Simulation now</text></g>}
      {band && (() => {
        const idx = points.map((p, i) => i).filter(i => points[i].lo != null);
        if (!idx.length) return null;
        const d = idx.map((i, k) => (k ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(points[i].hi).toFixed(1)).join(' ') + ' ' +
          idx.slice().reverse().map(i => 'L' + x(i).toFixed(1) + ' ' + y(points[i].lo).toFixed(1)).join(' ') + 'Z';
        return <path d={d} fill={band.color} opacity="0.18"/>;
      })()}
      {series.map(s => <path key={s.key} d={path(s.key)} fill="none" stroke={s.color} strokeWidth="2"
        strokeDasharray={s.dash ? '5 4' : undefined} strokeLinejoin="round"/>)}
      {ticks.map(i => <text key={i} x={x(i)} y={height - 8} textAnchor="middle" className="tick">{time(points[i].time)}</text>)}
      {hp && <g><line x1={x(hover)} x2={x(hover)} y1={plotTop} y2={bottom} className="crosshair"/>
        {series.map(s => hp[s.key] != null && <circle key={s.key} cx={x(hover)} cy={y(hp[s.key])} r="4" fill={s.color} stroke="var(--surface)" strokeWidth="2"/>)}</g>}
    </svg>
    {hp && <div className="tooltip" style={{left: Math.min(x(hover) + 12, width - 190)}}>
      <strong>{day(hp.time)} · interval ending {time(hp.time)} IST</strong>
      {series.map(s => <span key={s.key}><i className="swatch" style={{'--c': s.color}}/>{s.label}: {hp[s.key] == null ? 'no data' : fmt(hp[s.key], 3) + ' ' + unit}</span>)}
      {band && hp.lo != null && <span><i className="swatch" style={{'--c': band.color}}/>{band.label}: {fmt(hp.lo, 3)}–{fmt(hp.hi, 3)} {unit}</span>}
    </div>}
    <Legend items={[...series.map(s => ({label: s.label, color: s.color, dash: s.dash})), ...(band ? [{label: band.label, color: band.color}] : [])]}/>
  </div>;
}

/** Vertical grouped or stacked bars with exact value labels. */
export function BarChart({rows, series, unit, stacked = false, height = 240, label}) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const totals = rows.map(r => stacked ? series.reduce((a, s) => a + (r.values[s.key] || 0), 0) : Math.max(0, ...series.map(s => r.values[s.key] || 0)));
  const top = niceTop(Math.max(...totals, 0.1) * 1.15);
  const narrow = (width - 52) / rows.length < 80;
  const left = 44, right = width - 8, bottom = height - (narrow ? 64 : 40), plotTop = 16;
  const band = (right - left) / rows.length;
  const inner = Math.min(band * 0.72, stacked ? 46 : 28 * series.length);
  const barW = stacked ? inner : (inner - 2 * (series.length - 1)) / series.length;
  const y = v => bottom - v * (bottom - plotTop) / top;
  const dp = top <= 1 ? 2 : 1;
  return <div className="chart" ref={ref}>
    <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <text x="0" y="-8" className="axis-unit">{unit}</text>
      {[0, .5, 1].map(f => <g key={f}><line x1={left} x2={right} y1={y(top * f)} y2={y(top * f)} className="grid"/>
        <text x={left - 6} y={y(top * f) + 4} textAnchor="end" className="tick">{fmt(top * f, 1)}</text></g>)}
      {rows.map((r, ri) => {
        const x0 = left + ri * band + (band - inner) / 2;
        let acc = 0;
        return <g key={r.label} onMouseEnter={() => setHover(ri)} onMouseLeave={() => setHover(null)}>
          <rect x={left + ri * band} y={plotTop} width={band} height={bottom - plotTop} fill="transparent"/>
          {series.map((s, si) => {
            const v = r.values[s.key] || 0;
            if (stacked) {
              const y1 = y(acc + v), h = Math.max(0, y(acc) - y1 - (acc > 0 && v > 0 ? 2 : 0));
              acc += v;
              return v > 0 && <rect key={s.key} x={x0} y={y1} width={barW} height={h} fill={s.color} rx="2"/>;
            }
            const bx = x0 + si * (barW + 2);
            return <g key={s.key}><rect x={bx} y={y(v)} width={barW} height={Math.max(0, bottom - y(v))} fill={s.color} rx="2"/>
              {barW > 18 && <text x={bx + barW / 2} y={y(v) - 4} textAnchor="middle" className="bar-value">{fmt(v, dp)}</text>}</g>;
          })}
          {stacked && <text x={x0 + inner / 2} y={y(totals[ri]) - 4} textAnchor="middle" className="bar-value">{fmt(totals[ri], 2)}</text>}
          {narrow
            ? <text transform={`translate(${left + ri * band + band / 2},${bottom + 10}) rotate(-35)`} textAnchor="end" className="tick">{r.label.length > 16 ? r.label.slice(0, 15) + '…' : r.label}</text>
            : <text x={left + ri * band + band / 2} y={bottom + 16} textAnchor="middle" className="tick">{r.label.length > 14 && band < 110 ? r.label.slice(0, 12) + '…' : r.label}</text>}
        </g>;
      })}
    </svg>
    {hover != null && <div className="tooltip" style={{left: Math.min(left + hover * band + band / 2, width - 200)}}>
      <strong>{rows[hover].label}</strong>
      {series.map(s => <span key={s.key}><i className="swatch" style={{'--c': s.color}}/>{s.label}: {fmt(rows[hover].values[s.key] || 0, 3)} {unit}</span>)}
    </div>}
    <Legend items={series.map(s => ({label: s.label, color: s.color}))}/>
  </div>;
}

/** Doughnut for part-to-whole, with an exact-value legend. */
export function Doughnut({items, unit, label, center}) {
  const total = items.reduce((a, b) => a + b.value, 0);
  const [hover, setHover] = useState(null);
  let angle = -Math.PI / 2;
  const R = 80, r = 50, cx = 90, cy = 90;
  const arcs = items.map(item => {
    const sweep = total ? item.value / total * Math.PI * 2 : 0;
    const a0 = angle + 0.01, a1 = angle + sweep - 0.01;
    angle += sweep;
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const p = (rad, ang) => [cx + rad * Math.cos(ang), cy + rad * Math.sin(ang)];
    const [x0, y0] = p(R, a0), [x1, y1] = p(R, a1), [x2, y2] = p(r, a1), [x3, y3] = p(r, a0);
    return {...item, d: sweep > 0.03 ? `M${x0} ${y0}A${R} ${R} 0 ${large} 1 ${x1} ${y1}L${x2} ${y2}A${r} ${r} 0 ${large} 0 ${x3} ${y3}Z` : ''};
  });
  const shown = hover != null ? items[hover] : null;
  return <div className="doughnut">
    <svg width="180" height="180" viewBox="0 0 180 180" role="img" aria-label={label}>
      {arcs.map((a, i) => a.d && <path key={a.label} d={a.d} fill={a.color} opacity={hover == null || hover === i ? 1 : .35}
        onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}/>)}
      <text x={cx} y={cy - 4} textAnchor="middle" className="donut-value">{fmt(shown ? shown.value : total, 1)}</text>
      <text x={cx} y={cy + 14} textAnchor="middle" className="tick">{shown ? shown.label.slice(0, 16) : center || unit}</text>
    </svg>
    <ul className="legend vertical">{items.map((item, i) =>
      <li key={item.label} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
        <i className="swatch" style={{'--c': item.color}}/>{item.label}
        <b>{fmt(item.value, 2)} {unit} · {total ? fmt(100 * item.value / total, 1) : 0}%</b></li>)}</ul>
  </div>;
}
````

---

## FILE: frontend/src/components/common.jsx

````jsx
import React, {useEffect, useState} from 'react';
import {request, AuthError} from '../api/client';

export function useData(path, revision) {
  const [state, setState] = useState({data: null, error: '', loading: true});
  useEffect(() => {
    let live = true;
    setState(s => ({...s, loading: true}));
    request(path).then(data => live && setState({data, error: '', loading: false}))
      .catch(e => live && setState(s => ({...s, error: e instanceof AuthError ? '' : e.message, loading: false})));
    return () => { live = false; };
  }, [path, revision]);
  return state;
}

export function Loader({state, children}) {
  if (state.error) return <div className="message bad" role="alert">{state.error}</div>;
  if (!state.data) return <p className="loading" aria-live="polite">Loading…</p>;
  return children(state.data);
}

export function Tabs({items, current}) {
  return <nav className="tabs" aria-label="Section views">{items.map(([href, label]) =>
    <a key={href} href={'#' + href} aria-current={current === href ? 'page' : undefined}>{label}</a>)}</nav>;
}

export function Status({value}) {
  const tone = {'Review needed': 'warn', 'Check meter': 'bad', 'Waste suspected': 'warn', 'Protected': 'info',
    'After-hours occupancy': 'info', blocked: 'bad', executed: 'good', rejected: '', expired: ''}[value] ?? '';
  return <span className={'status ' + tone}>{value}</span>;
}

export const Tag = ({kind}) => kind === 'verified'
  ? <span className="pill verified">Verified source</span>
  : <span className="pill sim">Simulated</span>;

export function Card({title, aside, children, className = ''}) {
  return <section className={'card ' + className}>
    {(title || aside) && <div className="card-head"><h2>{title}</h2>{aside}</div>}
    {children}
  </section>;
}

export function Stat({label, value, unit, note, tag}) {
  return <div className="stat"><span className="stat-label">{label}{tag}</span>
    <span className="stat-value">{value}{unit && <small> {unit}</small>}</span>{note && <span className="stat-note">{note}</span>}</div>;
}
````

---

## FILE: frontend/src/main.jsx

````jsx
import React, {useCallback, useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {request, setCsrf, stamp, AuthError, go} from './api/client';
import Welcome from './pages/Welcome';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import Forecasting from './pages/Forecasting';
import Optimization from './pages/Optimization';
import './style.css';

function useHash() {
  const [hash, setHash] = useState(window.location.hash.slice(1) || '/');
  useEffect(() => {
    const on = () => setHash(window.location.hash.slice(1) || '/');
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);
  return hash;
}

const MENUS = [['/dashboard', 'Dashboard'], ['/forecasting', 'Forecasting'], ['/optimization', 'Optimization']];

function Shell({admin, signOut, path, children, sim}) {
  const section = '/' + path.split('/')[1];
  return <div className="app">
    <header className="taskbar">
      <a className="brand" href="#/dashboard" aria-label="WattWise dashboard"><span className="mark" aria-hidden="true"/>WattWise</a>
      <nav aria-label="Primary">{MENUS.map(([href, label]) =>
        <a key={href} href={'#' + href} aria-current={section === href ? 'page' : undefined}>{label}</a>)}</nav>
      <div className="utility">
        <span className="who" title={admin.role}><b>{admin.name}</b><small>{admin.role} · prototype account</small></span>
        <button className="ghost" onClick={signOut}>Log out</button>
      </div>
    </header>
    <SimulationBar sim={sim}/>
    <main className="page">{children}</main>
    <footer className="foot">Prototype for Code Red 2026 PS-09. Meter readings, occupancy, weather, equipment telemetry and savings are <b>Simulated</b>.
      Timetable and calendar records are imported from BMSIT&amp;M's published PDFs with source links. Login is a prototype and is not connected to BMSIT&amp;M's identity system.</footer>
  </div>;
}

function SimulationBar({sim}) {
  const {clock, busy, act, notice, error} = sim;
  return <div className="simbar" role="region" aria-label="Simulation controls">
    <span className="pill sim">Simulated data</span>
    <span>Simulation clock <b>{clock ? stamp(clock.clock) : 'loading…'}</b> <small>Asia/Kolkata</small></span>
    <span className="spacer"/>
    {notice && <span role="status" className="notice">{notice}</span>}
    {error && <span role="alert" className="notice bad">{error}</span>}
    <button disabled={!clock || busy} onClick={() => act('/simulation/reset', clock, 'Simulation reset to 16:00 IST, Thu 10 Dec 2026.')}>Reset</button>
    <button disabled={!clock || busy} onClick={() => act('/simulation/occupancy', {...clock, room: 'lab-a', occupants: 1}, 'Returning occupant simulated in Computer Lab A.')}>Returning occupant (Lab A)</button>
    <button className="primary" disabled={!clock || busy} onClick={() => act('/simulation/advance', clock)}>Advance 15 min</button>
  </div>;
}

function App() {
  const path = useHash();
  const [admin, setAdmin] = useState(undefined);
  const [expired, setExpired] = useState('');
  const [clock, setClock] = useState(null);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const lock = useRef(false);

  useEffect(() => {
    request('/auth/session').then(a => { setCsrf(a.csrf); setAdmin(a); }).catch(() => setAdmin(null));
    const out = e => { setAdmin(null); setCsrf(''); setExpired(e.detail || 'Sign in again.'); };
    window.addEventListener('wattwise:signed-out', out);
    return () => window.removeEventListener('wattwise:signed-out', out);
  }, []);

  const isPublic = path === '/' || path === '/login';
  useEffect(() => {
    if (admin === null && !isPublic) go('/login');
    if (admin && isPublic) go('/dashboard');
  }, [admin, isPublic]);

  const refresh = useCallback(() => setRevision(n => n + 1), []);
  useEffect(() => {
    if (!admin) return;
    request('/overview').then(o => setClock({run: o.run, clock: o.clock})).catch(e => { if (!(e instanceof AuthError)) setError(e.message); });
  }, [admin, revision]);

  async function act(api, body, message) {
    if (lock.current) return null;
    lock.current = true; setBusy(true); setNotice(''); setError('');
    try {
      const result = await request(api, body);
      if (result.reason) setNotice(result.reason); else if (message) setNotice(message);
      return result;
    } catch (e) {
      if (!(e instanceof AuthError)) setError(e.message);
      return null;
    } finally {
      lock.current = false; setBusy(false); refresh();
    }
  }

  async function signOut() {
    await request('/auth/logout', {}).catch(() => {});
    setCsrf(''); setAdmin(null); setExpired(''); go('/');
  }

  if (admin === undefined) return <p className="loading">Checking session…</p>;
  if (path === '/' && !admin) return <Welcome/>;
  if (!admin) return <Login expired={expired} onSignedIn={a => { setCsrf(a.csrf); setExpired(''); setAdmin(a); go('/dashboard'); }}/>;
  const sim = {clock, busy, act, notice, error};
  const parts = path.split('/').filter(Boolean);
  const props = {revision, act, busy, clock, path: parts};
  return <Shell admin={admin} signOut={signOut} path={path} sim={sim}>
    {parts[0] === 'forecasting' ? <Forecasting {...props}/> :
     parts[0] === 'optimization' ? <Optimization {...props}/> : <Dashboard {...props}/>}
  </Shell>;
}

createRoot(document.getElementById('root')).render(<App/>);
````

---

## FILE: frontend/src/pages/Calendar.jsx

````jsx
import React, {useState} from 'react';
import {useData, Loader, Card, Tag} from '../components/common';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function Month({m, compact}) {
  const first = new Date(Date.UTC(m.year, m.month - 1, 1)).getUTCDay();
  const pad = (first + 6) % 7;
  return <div className={'month' + (compact ? ' compact' : '')}>
    {compact && <h3>{MONTHS[m.month - 1]}</h3>}
    {!m.verified && <p className="muted small">{m.message}</p>}
    <div className="cal-grid">
      {WD.map(w => <span key={w} className="wd">{compact ? w[0] : w}</span>)}
      {Array.from({length: pad}).map((_, i) => <span key={'p' + i}/>)}
      {m.days.map(d => {
        const cls = !d.covered ? 'none' : d.holiday ? 'holiday' : d.assessment ? 'assessment' : d.instructional ? 'teach' : 'off';
        return <div key={d.date} className={'cal-day ' + cls} title={d.events.join('; ') || (d.covered ? (d.instructional ? 'Instructional day' : 'No classes') : 'No verified data')}>
          <b>{Number(d.date.slice(8))}</b>
          {!compact && d.events.map(e => <span key={e} className="cal-ev">{e}</span>)}
        </div>;
      })}
    </div>
  </div>;
}

export default function Calendar({revision}) {
  const [view, setView] = useState('month');
  const [year, setYear] = useState(2026);
  const [month, setMonth] = useState(12);
  const state = useData(view === 'month' ? `/college/calendar?year=${year}&month=${month}` : `/college/calendar?year=${year}`, revision);
  function shift(n) { let m = month + n, y = year; if (m < 1) { m = 12; y--; } if (m > 12) { m = 1; y++; } setMonth(m); setYear(y); }
  return <Card title="Academic calendar" aside={<Tag kind="verified"/>}>
    <div className="filters">
      <div className="seg"><button aria-pressed={view === 'month'} onClick={() => setView('month')}>Month</button><button aria-pressed={view === 'year'} onClick={() => setView('year')}>Year</button></div>
      {view === 'month' ? <><button onClick={() => shift(-1)} aria-label="Previous month">←</button><b>{MONTHS[month - 1]} {year}</b><button onClick={() => shift(1)} aria-label="Next month">→</button></>
        : <><button onClick={() => setYear(year - 1)}>←</button><b>{year}</b><button onClick={() => setYear(year + 1)}>→</button></>}
    </div>
    <ul className="legend"><li><i className="swatch" style={{'--c': '#cfe3f9'}}/>Instructional day</li><li><i className="swatch" style={{'--c': '#fbd3c0'}}/>Holiday</li>
      <li><i className="swatch" style={{'--c': '#fde7a6'}}/>Assessment</li><li><i className="swatch" style={{'--c': '#ececec'}}/>No classes (Sunday / outside term)</li><li><i className="swatch" style={{'--c': '#fff'}}/>No verified data</li></ul>
    <Loader state={state}>{d => view === 'month' ? <Month m={d}/> : <>
      <div className="year">{d.months.map(m => <Month key={m.month} m={m} compact/>)}</div>
      <h3>Verified events in {d.year}</h3>
      {d.events.length ? <div className="scroll"><table><thead><tr><th>Dates</th><th>Event</th><th>Type</th><th>Source</th></tr></thead><tbody>
        {d.events.map(e => <tr key={e.start + e.title}><td>{e.start}{e.end !== e.start && ' → ' + e.end}</td><td>{e.title}</td><td>{e.kind}</td><td><a href={e.source} target="_blank" rel="noreferrer">PDF</a></td></tr>)}</tbody></table></div>
        : <p>No verified published calendar information is imported for {d.year}.</p>}
    </>}</Loader>
    <Loader state={state}>{d => <p className="muted small">Source: <a href={d.meta.source} target="_blank" rel="noreferrer">{d.meta.title}</a> · approved {d.meta.approved} · {d.meta.academic_year} · {d.meta.status}. {d.meta.note} Used as forecasting inputs: instructional days, holidays and assessment days.</p>}</Loader>
  </Card>;
}
````

---

## FILE: frontend/src/pages/Dashboard.jsx

````jsx
import React, {useState} from 'react';
import {fmt, kw, kwh, stamp, time, date, roomColor, ROOM_COLORS, inr, co2, impact} from '../api/client';
import {useData, Loader, Tabs, Status, Card, Stat, Tag} from '../components/common';
import {LineChart, BarChart, Doughnut} from '../components/charts';
import Timetable from './Timetable';
import Calendar from './Calendar';
import Room from './Room';
import DataQuality from './DataQuality';

const TABS = [['/dashboard', 'Overview'], ['/dashboard/rooms', 'Rooms & equipment'], ['/dashboard/timetable', 'Class timetable'], ['/dashboard/calendar', 'Academic calendar'], ['/dashboard/data', 'Data quality']];

export default function Dashboard(props) {
  const [, sub, id] = props.path;
  const current = sub ? '/dashboard/' + sub : '/dashboard';
  return <>
    <div className="page-head"><div><p className="eyebrow">Dashboard</p><h1>{sub === 'room' ? 'Room detail' : TABS.find(t => t[0] === current)?.[1] || 'Overview'}</h1></div>
      <Tabs items={TABS} current={sub === 'room' ? '/dashboard/rooms' : current}/></div>
    {sub === 'timetable' ? <Timetable {...props}/> : sub === 'data' ? <DataQuality {...props}/> : sub === 'calendar' ? <Calendar {...props}/> :
     sub === 'room' ? <Room id={id} {...props}/> : <Overview rooms={sub === 'rooms'} {...props}/>}
  </>;
}

function Overview({revision, rooms: roomsView}) {
  const state = useData('/overview', revision);
  return <Loader state={state}>{d => roomsView ? <RoomsView d={d}/> : <Main d={d}/>}</Loader>;
}

function FlagCard({flag}) {
  const e = flag.evidence;
  return <article className={'flag ' + (flag.actionable ? 'actionable' : '')}>
    <div className="card-head"><h3><a href={'#/dashboard/room/' + flag.room}>{flag.room_name}</a></h3><Status value={flag.actionable ? 'Review needed' : 'Waste suspected'}/></div>
    <p>{flag.stage}</p>
    <dl className="evidence">
      <div><dt>Scheduled use</dt><dd>{e.scheduled_use.join(', ')} <small>({e.schedule_source})</small></dd></div>
      <div><dt>Occupancy</dt><dd>{e.occupancy} people <Tag/></dd></div>
      <div><dt>Meter</dt><dd>{kw(e.meter_kw)} vs expected idle {kw(e.expected_idle_kw)} <Tag/></dd></div>
      <div><dt>Excess</dt><dd>{kw(e.excess_kw)} = {kwh(e.excess_kwh_per_interval)} per 15-min interval</dd></div>
      <div><dt>Freshness</dt><dd>{e.freshness} · interval ending {time(e.reading_time)} IST</dd></div>
    </dl>
    {flag.actionable && <a className="button primary" href="#/optimization">Compare plans</a>}
  </article>;
}

function Main({d}) {
  const nowIndex = d.series.findIndex(p => p.time === d.clock);
  const share = d.room_energy.map((r, i) => ({label: r.name, value: r.today_kwh || 0, color: ROOM_COLORS[i]}));
  const categories = Object.keys(d.equipment_kw);
  const catColors = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17'];
  return <>
    <div className="stats">
      <Stat label="Current campus demand" value={fmt(d.demand_kw)} unit="kW" note={'Interval ending ' + time(d.clock) + ' IST'} tag={<Tag/>}/>
      <Stat label="Energy today" value={fmt(d.energy_today_kwh)} unit="kWh" note={impact(d.energy_today)} tag={<Tag/>}/>
      <Stat label="Approved savings (est.)" value={fmt(d.estimated_kwh)} unit="kWh" note={impact(d.estimated) + (d.pending_estimate_kwh ? ` · ${fmt(d.pending_estimate_kwh)} kWh pending` : '')}/>
      <Stat label="Measured savings" value={fmt(d.saved_kwh)} unit="kWh" note={impact(d.saved)} tag={<Tag/>}/>
      <Stat label="Waste flags" value={d.flags.length} note={d.flags.filter(f => f.actionable).length + ' actionable'}/>
    </div>
    <Card title="Campus demand: actual vs forecast" aside={<span className="muted">kW, 15-minute intervals · past 24 h and next 24 h</span>}>
      <LineChart points={d.series} unit="kW" nowIndex={nowIndex} label="Campus demand in kilowatts, actual against day-ahead forecast and weekly baseline"
        series={[{key: 'actual', label: 'Actual (simulated meter)', color: '#191919'},
                 {key: 'predicted', label: 'LightGBM day-ahead forecast', color: '#257de0'},
                 {key: 'baseline', label: 'Same time last week', color: '#f47230', dash: true}]}/>
      <p className="muted small">Forecast issued {stamp(d.clock)} · model {d.evaluation.model}. Left of the marker the forecast is the day-ahead prediction for intervals that have now been metered.</p>
    </Card>
    <Extrapolation ex={d.extrapolation} factors={d.factors}/>
    {d.flags.length > 0 && <Card title="Waste flags" aside={<span className="muted">Evidence recorded at the latest interval</span>}>
      <div className="flags">{d.flags.map(f => <FlagCard key={f.room} flag={f}/>)}</div></Card>}
    <div className="grid two">
      <Card title="Room energy today vs last week" aside={<span className="muted">kWh</span>}>
        <BarChart unit="kWh" label="Energy per room today compared with the same period last week"
          rows={d.room_energy.map(r => ({label: r.name, values: {today: r.today_kwh, week: r.last_week_kwh}}))}
          series={[{key: 'today', label: 'Today so far', color: '#257de0'}, {key: 'week', label: 'Same period last week', color: '#f47230'}]}/>
      </Card>
      <Card title="Energy share by room today" aside={<span className="muted">kWh</span>}>
        <Doughnut unit="kWh" items={share} label="Share of today's energy by room" center="kWh today"/>
      </Card>
    </div>
    <Card title="Equipment use now" aside={<span className="muted">kW by equipment category, interval ending {time(d.clock)} IST</span>}>
      <BarChart stacked unit="kW" label="Current equipment power by room, stacked by category"
        rows={d.rooms.map(r => ({label: r.name, values: Object.fromEntries(categories.map(c => [c, d.equipment_kw[c][r.id] || 0]))}))}
        series={categories.map((c, i) => ({key: c, label: c, color: catColors[i % catColors.length]}))}/>
    </Card>
    <RoomTable d={d}/>
    <div className="grid two">
      <Card title="Upcoming classes" aside={<Tag kind="verified"/>}>
        {d.upcoming.date ? <><p className="muted small">{date(d.upcoming.date + 'T12:00:00+05:30')} · {d.upcoming.total} verified class or lab entries from the imported timetables{d.upcoming.calendar?.events?.length ? ' · ' + d.upcoming.calendar.events.join('; ') : ''}</p>
          <div className="scroll"><table><thead><tr><th>Time</th><th>Dept · sem · section</th><th>Subject</th><th>Room</th><th>Source</th></tr></thead>
            <tbody>{d.upcoming.classes.map(c => <tr key={c.id}><td>{c.start}–{c.end}</td><td>{c.department} · {c.semester} · {c.section}</td><td>{c.subject}</td><td>{c.room}</td>
              <td><a href={c.source} target="_blank" rel="noreferrer">PDF p.{c.source_page}</a></td></tr>)}</tbody></table></div>
          <a href="#/dashboard/timetable">Open the full timetable →</a></> : <p>{d.upcoming.message}</p>}
      </Card>
      <Card title="Academic calendar" aside={<Tag kind="verified"/>}>
        <p className="muted small">Today ({date(d.clock)}): {d.calendar_today.instructional ? 'instructional day' : 'no classes'}{d.calendar_today.events.length ? ' · ' + d.calendar_today.events.join('; ') : ''}</p>
        <ul className="events">{d.calendar_events.map(e => <li key={e.start + e.title} className={'ev ' + e.kind}>
          <span className="ev-date">{e.start === e.end ? e.start.slice(5) : e.start.slice(5) + ' → ' + e.end.slice(5)}</span>
          <span>{e.title}</span><span className="pill">{e.kind}</span></li>)}</ul>
        <p className="muted small">Source: <a href={d.calendar_events[0]?.source} target="_blank" rel="noreferrer">B.E. V Semester calendar 2026-27 (Odd)</a>, marked Tentative by the college. <a href="#/dashboard/calendar">Month and year views →</a></p>
      </Card>
    </div>
  </>;
}

function Extrapolation({ex, factors}) {
  const rows = [['Labs like Computer Lab A', ex.lab], ['Classrooms like the timetable rooms', ex.classroom]];
  return <Card title="What this means campus-wide (per year)" aside={<span className="pill sim">Estimate from simulated history</span>}>
    <div className="stats compact">
      <div className="stat"><span className="stat-label">Avoidable energy</span><span className="stat-value">{fmt(ex.total.kwh, 0)}<small> kWh/yr</small></span></div>
      <div className="stat"><span className="stat-label">Cost</span><span className="stat-value">{inr(ex.total.inr)}<small> /yr</small></span></div>
      <div className="stat"><span className="stat-label">Emissions</span><span className="stat-value">{co2(ex.total.co2_kg)}<small> /yr</small></span></div>
    </div>
    <div className="scroll"><table><thead><tr><th>Room type</th><th>Avoidable per room-day</th><th>Observed room-days</th><th>Similar rooms (assumed)</th><th>Teaching days/yr</th><th>Per year</th></tr></thead><tbody>
      {rows.map(([label, r]) => <tr key={label}><td>{label}</td><td>{kwh(r.avoidable_kwh_per_room_day)}</td><td>{r.observed_room_days}</td><td>{r.similar_rooms}</td>
        <td>{ex.teaching_days_per_year}</td><td>{kwh(r.kwh)} · {inr(r.inr)} · {co2(r.co2_kg)}</td></tr>)}</tbody></table></div>
    <details><summary className="small">Assumptions</summary><ul className="small">{ex.assumptions.map(a => <li key={a}>{a}</li>)}</ul></details>
  </Card>;
}

function RoomTable({d}) {
  const [source, setSource] = useState('all');
  const [status, setStatus] = useState('all');
  const rows = d.rooms.filter(r => (source === 'all' || r.source === source) && (status === 'all' || r.status === status));
  return <Card title="Room status" aside={<div className="filters">
    <label>Source<select value={source} onChange={e => setSource(e.target.value)}><option value="all">All rooms</option><option value="scenario">Demo scenario rooms</option><option value="timetable">Timetable rooms</option></select></label>
    <label>Status<select value={status} onChange={e => setStatus(e.target.value)}><option value="all">Any status</option>{[...new Set(d.rooms.map(r => r.status))].map(s => <option key={s}>{s}</option>)}</select></label></div>}>
    <div className="scroll"><table><thead><tr><th>Room</th><th>Schedule source</th><th>Demand</th><th>People</th><th>Today's scheduled use</th><th>Reading</th><th>Status</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}>
        <th scope="row"><span className="swatch" style={{'--c': roomColor(d.rooms, r.id)}}/><a href={'#/dashboard/room/' + r.id}>{r.name}</a></th>
        <td>{r.source === 'timetable' ? <>Verified timetable · {r.timetable_room}</> : 'Demo scenario (simulated)'}</td>
        <td>{kw(r.kw)}</td><td>{r.occupants}</td>
        <td>{r.sessions.length ? r.sessions.map(s => time(s[0]) + '–' + time(s[1])).join(', ') : 'None'}</td>
        <td>{r.freshness.label}</td><td><Status value={r.status}/></td></tr>)}
        {!rows.length && <tr><td colSpan="7">No rooms match these filters.</td></tr>}</tbody></table></div>
  </Card>;
}

function RoomsView({d}) {
  const [room, setRoom] = useState('all');
  const equipment = d.rooms.filter(r => room === 'all' || r.id === room).flatMap(r => r.equipment.map(e => ({...e, room: r})));
  return <>
    <RoomTable d={d}/>
    <Card title="Equipment register" aside={<div className="filters"><label>Room<select value={room} onChange={e => setRoom(e.target.value)}>
      <option value="all">All rooms</option>{d.rooms.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div>}>
      <div className="scroll"><table><thead><tr><th>Room</th><th>Equipment</th><th>Category</th><th>State</th><th>Power now</th><th>Rated</th><th>Control</th></tr></thead>
        <tbody>{equipment.map(e => <tr key={e.room.id + e.id}><td><a href={'#/dashboard/room/' + e.room.id}>{e.room.name}</a></td><td>{e.label}</td><td>{e.category}</td>
          <td>{e.state}</td><td>{kw(e.current_kw)}</td><td>{kw(e.kw)}</td>
          <td>{e.essential ? <span className="status info">Protected (essential)</span> : e.permitted.length ? 'Shutdown permitted' : 'Monitor only'}</td></tr>)}</tbody></table></div>
      <p className="muted small">Equipment inventory and telemetry are simulated.</p>
    </Card>
  </>;
}
````

---

## FILE: frontend/src/pages/DataQuality.jsx

````jsx
import React from 'react';
import {stamp} from '../api/client';
import {useData, Loader, Card, Tag} from '../components/common';

export default function DataQuality({revision}) {
  const state = useData('/data-quality', revision);
  return <Loader state={state}>{d => <>
    <Card title="Ingested meter and occupancy data" aside={<span className="muted">{d.ingested.measurements} validated measurements</span>}>
      <p className="small">Devices post aggregate readings to <code>POST /api/ingest/readings</code> (CSV or JSON) with a per-device key. Each row is validated, resends are deduplicated, and bad rows are quarantined with a reason. Only aggregate occupant counts are accepted; any extra field such as a MAC address rejects the row. Ingested data is stored separately: the demo forecasts and planner still run on the simulated meters.</p>
      <p className="small">Registered devices: {d.devices.map(x => x.device_id + ' → ' + x.rooms.join(', ')).join('; ') || 'none'}. Checks: {d.ingested.checks.join('; ')}.</p>
      {d.ingested.rooms.length ? <div className="scroll"><table><thead><tr><th>Room</th><th>Rows</th><th>First</th><th>Last</th><th>Missing intervals</th><th>Flatlines</th><th>Outliers</th><th>No occupancy</th><th>Quarantined</th></tr></thead><tbody>
        {d.ingested.rooms.map(r => <tr key={r.room}><td>{r.name}</td><td>{r.rows}</td><td>{r.first ? stamp(r.first) : '–'}</td><td>{r.last ? stamp(r.last) : '–'}</td><td>{r.missing_intervals}</td>
          <td>{r.flatline_runs}</td><td>{r.outlier_count}</td><td>{r.missing_occupancy}</td><td>{Object.entries(r.quarantined).map(([k, v]) => v + ' × ' + k).join('; ') || '0'}</td></tr>)}</tbody></table></div>
        : <p>No device data has been ingested yet. See <code>examples/README.md</code> to post the sample CSV.</p>}
    </Card>
    {d.ingested.recent_quarantine.length > 0 && <Card title="Recently quarantined rows">
      <div className="scroll"><table><thead><tr><th>Received</th><th>Source</th><th>Row</th><th>Reason</th><th>Raw</th></tr></thead><tbody>
        {d.ingested.recent_quarantine.map((q, i) => <tr key={i}><td>{stamp(q.received)}</td><td>{q.source}</td><td>{q.row}</td><td>{q.reason}</td><td><code>{q.raw}</code></td></tr>)}</tbody></table></div>
    </Card>}
    <Card title="Simulation data" aside={<Tag/>}>
      <p className="small">{d.simulation.readings} simulated readings in the current run · {d.simulation.missing_kw} missing values · {d.simulation.not_complete} incomplete.</p>
    </Card>
  </>}</Loader>;
}
````

---

## FILE: frontend/src/pages/Forecasting.jsx

````jsx
import React, {useState} from 'react';
import {fmt, kw, kwh, stamp, time, date, inr, co2, pct} from '../api/client';
import {useData, Loader, Card, Stat, Tag, Tabs} from '../components/common';
import {LineChart, BarChart} from '../components/charts';

export default function Forecasting({revision}) {
  const [room, setRoom] = useState('lab-a');
  const state = useData('/forecasting?room=' + room, revision);
  return <>
    <div className="page-head"><div><p className="eyebrow">Forecasting</p><h1>Next-day demand forecast</h1></div>
      <Tabs items={[['/forecasting', 'Forecast and waste prediction']]} current="/forecasting"/></div>
    <Loader state={state}>{d => <Body d={d} room={room} setRoom={setRoom}/>}</Loader>
  </>;
}

function Body({d, room, setRoom}) {
  const nowIndex = d.series.findIndex(p => p.time === d.issued);
  const ev = d.evaluation;
  const selected = d.rooms.find(r => r.id === room);
  const contributions = d.contributions;
  return <>
    <div className="stats">
      <Stat label="Forecast issued" value={time(d.issued)} unit="IST" note={date(d.issued) + ' · simulation clock'}/>
      <Stat label="Model version" value="LightGBM v2" note={d.model + ' · one model per room'}/>
      <Stat label="Horizon" value={d.horizon.intervals} unit="× 15 min" note={stamp(d.horizon.from) + ' → ' + time(d.horizon.to)}/>
      <Stat label="Training period" value={dm(ev.train_from) + ' – ' + dm(ev.train_through)} note={ev.train_from.slice(0, 4) + ' · simulated readings'}/>
      <Stat label="Held-out evaluation" value={dm(ev.test_from) + ' – ' + dm(ev.test_through)} note="Final week, never used in training"/>
    </div>
    <Card title="Actual vs forecast vs weekly baseline" aside={<div className="filters"><label>Room<select value={room} onChange={e => setRoom(e.target.value)}>
      <option value="all">Campus total (all rooms)</option>{d.rooms.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div>}>
      <LineChart points={d.series} unit="kW" nowIndex={nowIndex} label="Demand in kilowatts: actual, forecast and same-room same-time weekly baseline"
        band={room !== 'all' ? {label: '80% prediction interval', color: '#257de0'} : null}
        series={[{key: 'actual', label: 'Actual (simulated meter)', color: '#191919'}, {key: 'predicted', label: 'LightGBM forecast', color: '#257de0'},
                 {key: 'baseline', label: 'Weekly baseline (same room, same time)', color: '#f47230', dash: true}]}/>
      <p className="muted small">{room === 'all' ? 'Select a single room to see its 80% prediction interval. ' : ''}{d.guardrail} Right of the marker: the 96 predictions issued at {time(d.issued)} IST. Left: the model's day-ahead predictions for intervals that have since been metered.</p>
    </Card>
    <div className="grid two">
      <Card title="Held-out error (MAE)" aside={<span className="muted">kW, lower is better</span>}>
        <BarChart unit="kW" label="Mean absolute error per room for LightGBM and the weekly baseline"
          rows={d.rooms.map(r => ({label: r.name, values: {model: r.mae.model_mae_kw, base: r.mae.baseline_mae_kw}}))}
          series={[{key: 'model', label: 'LightGBM MAE', color: '#257de0'}, {key: 'base', label: 'Weekly baseline MAE', color: '#f47230'}]}/>
        <div className="scroll"><table><thead><tr><th>Room</th><th>MAE model / base</th><th>RMSE model / base</th><th>CV-RMSE model / base</th><th>sMAPE model</th><th>80% interval coverage</th><th>3-fold CV MAE model / base</th></tr></thead><tbody>
          {d.rooms.map(r => <tr key={r.id}><td>{r.name}</td><td>{fmt(r.mae.model_mae_kw, 3)} / {fmt(r.mae.baseline_mae_kw, 3)} kW</td>
            <td>{fmt(r.mae.model_rmse_kw, 3)} / {fmt(r.mae.baseline_rmse_kw, 3)} kW</td><td>{pct(r.mae.model_cv_rmse)} / {pct(r.mae.baseline_cv_rmse)}</td>
            <td>{pct(r.mae.model_smape)}</td><td>{pct(r.mae.interval_coverage_80)}</td>
            <td>{fmt(r.mae.cv_mean.model_mae_kw, 3)} / {fmt(r.mae.cv_mean.baseline_mae_kw, 3)} kW</td></tr>)}</tbody></table></div>
        <h3>Rolling-origin evaluation, campus total</h3>
        <table><thead><tr><th>Fold (test week)</th><th>Model MAE</th><th>Baseline MAE</th><th>Model CV-RMSE</th><th>Baseline CV-RMSE</th></tr></thead><tbody>
          {ev.campus_folds.map((f, i) => <tr key={f.fold}><td>{f.fold}: {dm(ev.rooms[d.rooms[0].id].folds[i].test_from)} – {dm(ev.rooms[d.rooms[0].id].folds[i].test_through)}</td>
            <td>{fmt(f.model.mae_kw, 3)} kW</td><td>{fmt(f.baseline.mae_kw, 3)} kW</td><td>{pct(f.model.cv_rmse)}</td><td>{pct(f.baseline.cv_rmse)}</td></tr>)}</tbody></table>
        <p className="message small"><b>Read this before quoting the numbers.</b> {ev.data_note}</p>
      </Card>
      <Card title={'What drives the forecast' + (selected ? ': ' + selected.name : '')} aside={<span className="muted">kW, average over 96 intervals</span>}>
        {contributions ? <>
          <BarChart unit="kW" label="Average absolute contribution of each input group" height={210}
            rows={contributions.groups.map(g => ({label: g.group.replace(' (same time last week)', ''), values: {abs: g.mean_abs_kw}}))}
            series={[{key: 'abs', label: 'Average absolute contribution', color: '#6a4ce2'}]}/>
          <table><thead><tr><th>Input group</th><th>Net effect</th><th>Typical size</th></tr></thead><tbody>
            {contributions.groups.map(g => <tr key={g.group}><td>{g.group}</td><td>{g.mean_kw >= 0 ? '+' : ''}{fmt(g.mean_kw, 3)} kW</td><td>{fmt(g.mean_abs_kw, 3)} kW</td></tr>)}
            <tr><td>Model base value</td><td colSpan="2">{fmt(contributions.base_kw, 3)} kW</td></tr></tbody></table>
          <p className="muted small">{contributions.method}.</p></>
          : <p>Select a single room to see TreeSHAP contributions for its forecast.</p>}
      </Card>
    </div>
    <Card title="Forecast inputs and calendar assumptions">
      <div className="grid two inner">
        <ul className="inputs">{d.inputs.map(i => <li key={i.name}><b>{i.name}.</b> {i.detail}</li>)}</ul>
        <div>
          <table><thead><tr><th>Target date</th><th>Calendar</th><th>Events</th></tr></thead><tbody>
            {d.calendar.map(c => <tr key={c.date}><td>{c.date}</td><td>{!c.covered ? 'No verified calendar' : c.holiday ? 'Holiday: ' + c.holiday : c.instructional ? (c.assessment ? 'Instructional, assessment day' : 'Instructional day') : 'No classes'}</td>
              <td>{c.events.join('; ') || '–'}</td></tr>)}</tbody></table>
          <p className="small">Weather: {d.weather.label}, {fmt(d.weather.min_c, 1)}–{fmt(d.weather.max_c, 1)} °C.</p>
        </div>
      </div>
    </Card>
    <Card title="Predicted waste in the next 24 hours" aside={<span className="muted">kWh above expected idle load while no class is scheduled</span>}>
      <BarChart unit="kWh" label="Forecast energy, baseline energy and predicted waste per room for the next 24 hours"
        rows={d.rooms.map(r => ({label: r.name, values: {f: r.forecast_kwh, b: r.baseline_kwh, w: r.waste.kwh}}))}
        series={[{key: 'f', label: 'Forecast energy', color: '#257de0'}, {key: 'b', label: 'Weekly baseline energy', color: '#f47230'}, {key: 'w', label: 'Predicted waste', color: '#ec4647'}]}/>
      <div className="scroll"><table><thead><tr><th>Room</th><th>Schedule source</th><th>Scheduled intervals</th><th>Forecast energy</th><th>Peak</th><th>Predicted waste</th><th>Cost · CO₂</th><th>Likely waste windows (IST)</th></tr></thead><tbody>
        {d.rooms.map(r => <tr key={r.id}><td>{r.name}</td><td>{r.source === 'timetable' ? 'Verified timetable' : 'Demo scenario'}</td><td>{r.scheduled_intervals} of 96</td>
          <td>{kwh(r.forecast_kwh)}</td><td>{kw(r.peak_kw)}</td><td><b>{kwh(r.waste.kwh)}</b></td><td>{inr(r.waste.impact.inr)} · {co2(r.waste.impact.co2_kg)}</td>
          <td>{r.waste.windows.length ? r.waste.windows.slice(0, 3).map(w => time(w.start) + '–' + time(w.end) + ' (' + fmt(w.kwh) + ' kWh)').join(', ') + (r.waste.windows.length > 3 ? ` +${r.waste.windows.length - 3} more` : '')
            : r.id === 'server-c' ? 'Essential load, not waste' : 'None predicted'}</td></tr>)}</tbody></table></div>
      <p className="muted small">A predicted waste window is a forecast interval whose load exceeds the room's expected idle load by more than 0.15 kW when the timetable and calendar schedule no use. It is a prediction: the detector confirms waste only with metered readings and simulated occupancy.</p>
    </Card>
    <details className="card"><summary>All 96 predictions{selected ? ' for ' + selected.name : ' per room'}</summary>
      {Object.entries(d.per_room).map(([key, series]) => <div key={key} className="scroll tall"><h3>{d.rooms.find(r => r.id === key).name}</h3>
        <table><thead><tr><th>#</th><th>Interval end (IST)</th><th>Forecast</th><th>Weekly baseline</th></tr></thead><tbody>
          {series.map((p, i) => <tr key={p.time}><td>{i + 1}</td><td>{stamp(p.time)}</td><td>{kw(p.kw)}</td><td>{kw(p.baseline_kw)}</td></tr>)}</tbody></table></div>)}
    </details>
  </>;
}

const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function dm(iso) { return +iso.slice(8, 10) + ' ' + MON[+iso.slice(5, 7) - 1]; }
````

---

## FILE: frontend/src/pages/Login.jsx

````jsx
import React, {useState} from 'react';
import {request, go} from '../api/client';

export default function Login({onSignedIn, expired}) {
  const [campusId, setCampusId] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      onSignedIn(await request('/auth/login', {campus_id: campusId, password}));
    } catch (err) {
      setError(err.message);
    } finally { setBusy(false); }
  }
  return <div className="welcome">
    <form className="welcome-card login" onSubmit={submit} aria-labelledby="login-title">
      <button type="button" className="link back" onClick={() => go('/')}>← Back</button>
      <span className="brand"><span className="mark" aria-hidden="true"/>WattWise</span>
      <h1 id="login-title">Admin login</h1>
      {expired && <p className="message" role="status">{expired}</p>}
      <label>Campus ID<input autoComplete="username" value={campusId} onChange={e => setCampusId(e.target.value)} required placeholder="e.g. BMSIT-DEMO-ADMIN-01"/></label>
      <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required/></label>
      {error && <p className="message bad" role="alert">{error}</p>}
      <button className="primary big" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      <p className="fine">Prototype authentication, not connected to BMSIT&amp;M's identity system. Administrator accounts only.</p>
    </form>
  </div>;
}
````

---

## FILE: frontend/src/pages/Optimization.jsx

````jsx
import React from 'react';
import {fmt, kw, kwh, stamp, time, inr, co2, impact, pct} from '../api/client';
import {useData, Loader, Card, Stat, Status, Tag, Tabs} from '../components/common';
import {BarChart} from '../components/charts';

export default function Optimization(props) {
  const history = props.path[1] === 'history';
  const state = useData('/optimization', props.revision);
  return <>
    <div className="page-head"><div><p className="eyebrow">Optimization</p><h1>{history ? 'Action history' : 'Plan comparison'}</h1></div>
      <Tabs items={[['/optimization', 'Plan comparison'], ['/optimization/history', 'Action history']]} current={history ? '/optimization/history' : '/optimization'}/></div>
    <Loader state={state}>{d => <>
      {!history && <Headline d={d} act={props.act} busy={props.busy}/>}
      <div className="stats">
        <Stat label="Approved savings (est.)" value={fmt(d.estimated_kwh)} unit="kWh" note={impact(d.estimated)}/>
        <Stat label="Awaiting decision" value={fmt(d.pending_estimate_kwh)} unit="kWh" note={impact(d.pending_estimate) + ' · ' + d.pending.length + ' pending'}/>
        <Stat label="Measured savings" value={fmt(d.measured_kwh)} unit="kWh" note={impact(d.measured)} tag={<Tag/>}/>
      </div>
      {history ? <History d={d}/> : <Plans d={d} {...props}/>}
    </>}</Loader>
  </>;
}

function Plans({d, act, busy}) {
  return <>
    {d.pending.length ? d.pending.map(rec => <Recommendation key={rec.id} rec={rec} act={act} busy={busy}/>) :
      <Card title="No action awaiting approval">
        <p>A recommendation appears after the detector sees two consecutive complete intervals with zero occupancy and load above the idle threshold after scheduled use. From a reset at 16:00 IST, advance the simulation twice to reach Computer Lab A's actionable case at 16:30.</p>
        {d.history[0] && <p>Latest decision: <b>{d.history[0].room_name}</b> · <Status value={d.history[0].outcome}/> · {d.history[0].reason} <a href="#/optimization/history">Open action history →</a></p>}
      </Card>}
    <Card title="Rooms the planner will not switch off" aside={<span className="muted">Checked against every room right now</span>}>
      <div className="scroll"><table className="readable"><thead><tr><th>Room</th><th>People</th><th>Protected loads</th><th>Decision</th><th>Why</th></tr></thead><tbody>
        {d.cases.filter(c => !c.actionable).map(c => {
          const why = [...new Set(c.plans.flatMap(p => p.constraints))];
          return <tr key={c.room}><td><a href={'#/dashboard/room/' + c.room}>{c.name}</a></td><td>{c.occupants}</td><td>{c.protected.join(', ') || 'None'}</td>
            <td><span className="status good">Keep running</span></td><td>{why.join('; ') || 'Nothing to save right now'}</td></tr>;
        })}
      </tbody></table></div>
      <p className="muted small">For each room the planner compared keep running, defer 15 min and shut down now. Only "keep running" was feasible. Occupied rooms keep their services, and essential equipment (servers, cooling, networking, room services) is never switched.</p>
    </Card>
  </>;
}

function Recommendation({rec, act, busy}) {
  const decide = decision => act('/recommendations/' + rec.id + '/decision', {decision});
  return <Card title={rec.room_name + ': ' + rec.selected_action} className="rec" aside={<span className="status warn">Expires {time(rec.expiry)} IST</span>}>
    <p className="lede-sm">{rec.explanation}</p>
    <div className="grid two inner">
      <div>
        <h3>Evidence</h3>
        <ol className="reasoning">{rec.reasoning.map(s => <li key={s.step}><b>{s.step}</b> {s.value}</li>)}</ol>
        <table><thead><tr><th>Interval end</th><th>Meter</th><th>People</th><th>Quality</th></tr></thead><tbody>
          {rec.evidence.readings.map(r => <tr key={r.time}><td>{time(r.time)} IST</td><td>{kw(r.kw)}</td><td>{r.occupants}</td><td>{r.quality}</td></tr>)}</tbody></table>
        <p className="muted small">Meter, occupancy and telemetry are <b>Simulated</b>. Issued {stamp(rec.issued)}.</p>
      </div>
      <div>
        <h3>Plans to {time(rec.horizon)} IST</h3>
        <BarChart unit="kWh" height={210} label="Energy used and estimated saving for each plan over the same horizon"
          rows={rec.plans.map(p => ({label: p.action, values: {kwh: p.kwh, saving: p.saving}}))}
          series={[{key: 'kwh', label: 'Predicted energy', color: '#257de0'}, {key: 'saving', label: 'Estimated saving', color: '#00b894'}]}/>
      </div>
    </div>
    <div className="scroll"><table><thead><tr><th>Plan</th><th>Predicted energy (nobody returns)</th><th>Estimated saving</th><th>Saving in ₹ · CO₂</th><th>Expected energy (with return risk)</th><th>P(someone returns to switched-off kit)</th><th>Expected comfort cost</th><th>Expected total cost</th><th>What happens</th></tr></thead><tbody>
      {rec.plans.slice().sort((a, b) => b.kwh - a.kwh).map(p => <tr key={p.action} className={p.selected ? 'selected' : ''}>
        <td>{p.action}{p.selected && <span className="pill verified">Selected</span>}</td><td>{kwh(p.kwh)}</td><td>{kwh(p.saving)}</td><td>{impact(p.impact)}</td>
        <td>{kwh(p.expected_kwh)}</td><td>{pct(p.p_disrupt)}</td><td>{fmt(p.expected_comfort_minutes)} min wait</td><td><b>{inr(p.expected_cost_inr)}</b></td><td>{p.note}</td></tr>)}</tbody></table></div>
    <div className="grid two inner">
      <div><h3>Return risk from history</h3>
        <p className="small">Someone came back after the room had emptied on {rec.return_history.returns} of {rec.return_history.days} past scheduled days, so P(return before {time(rec.horizon)}) ≈ {pct(rec.return_history.p_return)} (Laplace-smoothed). Expected total cost = expected kWh × ₹{fmt(rec.factors.tariff_inr_per_kwh)}/kWh + P(return after switch-off) × ₹{fmt(rec.factors.comfort_penalty_inr, 0)}.</p>
        <p className="muted small">{rec.factors.sources.tariff}. {rec.factors.sources.emission}. {rec.factors.sources.comfort}.</p></div>
      <div><h3>When would a different plan win?</h3>
        <table><thead><tr><th>Situation</th><th>P(return)</th><th>Timing</th><th>Winner</th></tr></thead><tbody>
          {rec.sensitivity.map(r => <tr key={r.case}><td>{r.case}</td><td>{pct(r.p_return)}</td><td>{r.timing}</td><td><b>{r.selected}</b> <small className="muted">{Object.entries(r.costs).map(([k, v]) => k.split(' ')[0] + ' ' + inr(v)).join(' · ')}</small></td></tr>)}</tbody></table>
        <p className="muted small">Same equipment, horizon and cost model; only the return behaviour changes. The planner picks the minimum expected cost exactly by enumeration.</p></div>
    </div>
    <div className="grid two inner">
      <div><h3>Why the selected plan is feasible</h3><p>{rec.plans[0].why}</p>
        <ul className="small">{rec.plans[0].constraints.map(c => <li key={c}>{c}</li>)}</ul></div>
      <div><h3>Backend checks at decision time</h3>
        <ul className="checks">{rec.revalidation_preview.map(c => <li key={c.check} className={c.passed ? 'ok' : 'no'}>{c.passed ? '✓' : '✕'} {c.check} <small>{c.detail}</small></li>)}</ul>
        <p className="muted small">These are re-run on the server when you approve. Any failure blocks execution and is recorded.</p></div>
    </div>
    <div className="decide">
      <button className="primary big" disabled={busy} onClick={() => decide('approve')}>Approve: {rec.selected_action.toLowerCase()}</button>
      <button className="big" disabled={busy} onClick={() => decide('reject')}>Reject and keep running</button>
    </div>
  </Card>;
}

function History({d}) {
  if (!d.history.length) return <Card title="No decisions yet"><p>Approvals, rejections, expiries and blocked actions for the current run appear here, each with its interval-level savings.</p></Card>;
  return d.history.map(e => <Card key={e.recommendation} title={e.room_name + ' · ' + e.equipment} aside={<Status value={e.outcome}/>}>
    <p>{e.reason}</p>
    <p className="muted small">{stamp(e.time)} · actor {e.actor} · decision {e.decision} · action ID <code>{e.recommendation.slice(0, 8)}</code></p>
    {e.outcome === 'executed' && <>
      <div className="stats compact">
        <Stat label="Estimated (up front)" value={fmt(e.estimated_kwh)} unit="kWh" note={impact(e.estimated)}/>
        <Stat label="Measured so far" value={fmt(e.saved_kwh)} unit="kWh" tag={<Tag/>} note={impact(e.saved) + ' · ' + e.intervals.length + ' of 8 intervals'}/>
      </div>
      {e.intervals.length ? <>
        <BarChart unit="kWh" height={200} label="Reference and post-action energy per measured interval"
          rows={e.intervals.map(i => ({label: time(i.time), values: {ref: i.reference_kwh, act: i.actual_kwh}}))}
          series={[{key: 'ref', label: 'Reference schedule', color: '#f47230'}, {key: 'act', label: 'After action (metered)', color: '#257de0'}]}/>
        <div className="scroll"><table><thead><tr><th>Action</th><th>Interval end (IST)</th><th>Reference</th><th>After action</th><th>Saved</th><th>₹ · CO₂</th><th>Running total</th></tr></thead><tbody>
          {e.intervals.map((i, n) => <tr key={i.time}><td><code>{i.recommendation.slice(0, 8)}</code></td><td>{stamp(i.time)}</td><td>{kwh(i.reference_kwh)}</td><td>{kwh(i.actual_kwh)}</td>
            <td>{kwh(i.saved_kwh)}</td><td>{inr(i.saved_inr)} · {co2(i.saved_co2_kg)}</td><td>{kwh(e.intervals.slice(0, n + 1).reduce((a, x) => a + x.saved_kwh, 0))}</td></tr>)}</tbody></table></div>
      </> : <p>Advance one interval to measure the first saving.</p>}
    </>}
  </Card>);
}


const VERB = {'Shut down now': ['Switch off', 'now'], 'Defer 15 min': ['Switch off', 'in 15 min'], 'Keep running': ['Keep', 'running']};

function Headline({d, act, busy}) {
  const rec = d.pending[0];
  if (!rec) {
    const last = d.history[0];
    return <section className="headline calm" aria-label="Current recommendation">
      <h2 className="headline-text">No action required. Every room is in use, protected or already at idle load.</h2>
      {last && <p className="headline-sub">Last decision: {last.room_name}, {last.equipment} <Status value={last.outcome}/></p>}
    </section>;
  }
  const plan = rec.plans.find(p => p.selected) || rec.plans[0];
  const equip = (rec.evidence.equipment.find(e => e.id === rec.equipment) || {}).label || rec.equipment;
  const [verb, when] = VERB[plan.action] || [plan.action, ''];
  const readings = rec.evidence.readings;
  const meter = readings.length ? readings[readings.length - 1].kw : null;
  const decide = decision => act('/recommendations/' + rec.id + '/decision', {decision});
  return <section className="headline" aria-label="Recommended action">
    <p className="eyebrow"><span className="status info">Awaiting approval</span> Expires {time(rec.expiry)} IST</p>
    <h2 className="headline-text">{verb} {equip.toLowerCase()} in {rec.room_name} {when}</h2>
    <dl className="headline-nums">
      <div><dt>Energy saved</dt><dd>{fmt(plan.saving, 1)} <small>kWh</small></dd></div>
      <div><dt>Cost saved</dt><dd>{inr(plan.impact.inr)}</dd></div>
      <div><dt>Emissions avoided</dt><dd>{fmt(plan.impact.co2_kg, 1)} <small>kg CO₂</small></dd></div>
      <div><dt>Horizon</dt><dd>{time(rec.horizon)} <small>IST</small></dd></div>
    </dl>
    <div className="decide">
      <button className="primary big" disabled={busy} onClick={() => decide('approve')}>Approve</button>
      <button className="big" disabled={busy} onClick={() => decide('reject')}>Reject</button>
    </div>
    <p className="headline-sub">Room empty after its scheduled session; meter {kw(meter)} against {kw(rec.evidence.idle_kw)} idle. Return risk {pct(rec.return_history.p_return)}.{d.pending.length > 1 ? ' ' + (d.pending.length - 1) + ' further recommendation(s) below.' : ''}</p>
  </section>;
}
````

---

## FILE: frontend/src/pages/Room.jsx

````jsx
import React from 'react';
import {kw, kwh, fmt, time, stamp} from '../api/client';
import {useData, Loader, Card, Status, Stat, Tag} from '../components/common';
import {LineChart, BarChart} from '../components/charts';

export default function Room({id, revision}) {
  const state = useData('/rooms/' + id, revision);
  return <Loader state={state}>{r => {
    const nowIndex = r.series.findIndex(p => p.time === r.reading?.time);
    return <>
      <div className="room-head"><h2>{r.name}</h2><Status value={r.status}/><span className="muted">{r.type}</span>
        <a href="#/dashboard/rooms" className="muted">← All rooms</a></div>
      <p className="muted small">{r.scenario}{r.source === 'timetable' ? ' · schedule from the verified BMSIT&M timetable; equipment and meters simulated.' : ' · demo scenario room, all values simulated.'}</p>
      <div className="stats">
        <Stat label="Meter reading" value={fmt(r.kw)} unit="kW" note={'Interval ending ' + (r.reading ? time(r.reading.time) : '–') + ' IST'} tag={<Tag/>}/>
        <Stat label="Occupancy" value={r.occupants} unit="people" tag={<Tag/>}/>
        <Stat label="Expected idle load" value={fmt(r.idle_kw)} unit="kW" note="Essential equipment only"/>
        <Stat label="Data freshness" value={r.freshness.label} note={r.reading ? r.reading.quality + ' reading · ' + r.reading.temperature + ' °C (simulated)' : ''}/>
      </div>
      {r.flag && <Card title="Waste flag evidence" className="warn-card"><p>{r.flag.stage}</p>
        <dl className="evidence">{Object.entries(r.flag.evidence).map(([k, v]) => <div key={k}><dt>{(EV[k] || [k.replaceAll('_', ' ')])[0]}</dt><dd>{Array.isArray(v) ? v.join(', ') : typeof v === 'string' && /^\d{4}-\d\d-\d\dT/.test(v) ? stamp(v) : String(v)}{EV[k]?.[1] || ''}</dd></div>)}</dl>
        {r.recommendation && <a className="button primary" href="#/optimization">Compare plans and decide</a>}</Card>}
      {r.recommendation && !r.flag && <Card title="Pending recommendation"><p>{r.recommendation.explanation}</p><a className="button primary" href="#/optimization">Compare plans and decide</a></Card>}
      <Card title="Demand: actual vs forecast" aside={<span className="muted">kW</span>}>
        <LineChart points={r.series} unit="kW" nowIndex={nowIndex} label={'Demand for ' + r.name}
          series={[{key: 'actual', label: 'Actual (simulated meter)', color: '#191919'}, {key: 'predicted', label: 'LightGBM forecast', color: '#257de0'},
                   {key: 'baseline', label: 'Same time last week', color: '#f47230', dash: true}]}/>
      </Card>
      <div className="grid two">
        <Card title="Scheduled use today" aside={r.source === 'timetable' ? <Tag kind="verified"/> : <Tag/>}>
          {r.sessions.length ? <p>{r.sessions.map(s => time(s[0]) + '–' + time(s[1])).join(', ')} IST</p> : <p>No scheduled use today.</p>}
          {r.classes.length > 0 && <div className="scroll"><table><thead><tr><th>Time</th><th>Section</th><th>Subject</th><th>Source</th></tr></thead><tbody>
            {r.classes.map(c => <tr key={c.id}><td>{c.start}–{c.end}</td><td>{c.department} {c.semester}{c.section}</td><td>{c.subject}</td><td><a href={c.source} target="_blank" rel="noreferrer">PDF p.{c.source_page}</a></td></tr>)}</tbody></table></div>}
        </Card>
        <Card title="Equipment use now" aside={<span className="muted">kW</span>}>
          <BarChart unit="kW" label="Equipment power now versus rated" rows={r.equipment.map(e => ({label: e.label, values: {now: e.current_kw, rated: e.kw}}))}
            series={[{key: 'now', label: 'Power now', color: '#257de0'}, {key: 'rated', label: 'Rated power', color: '#f47230'}]} height={200}/>
        </Card>
      </div>
      <Card title="Equipment telemetry" aside={<Tag/>}>
        <div className="scroll"><table><thead><tr><th>Equipment</th><th>Category</th><th>State</th><th>Power</th><th>Control</th></tr></thead><tbody>
          {r.equipment.map(d => <tr key={d.id}><td>{d.label}</td><td>{d.category}</td><td>{d.state}</td><td>{kw(d.current_kw)}</td>
            <td>{d.essential ? <span className="status info">Protected (essential)</span> : d.permitted.length ? 'Shutdown permitted' : 'Monitor only'}</td></tr>)}</tbody></table></div>
      </Card>
      <details className="card"><summary>Interval readings (last 24 h)</summary>
        <div className="scroll tall"><table><thead><tr><th>Interval end (IST)</th><th>Demand</th><th>Energy</th><th>People</th><th>Quality</th></tr></thead><tbody>
          {r.history.slice().reverse().map(h => <tr key={h.time}><td>{stamp(h.time)}</td><td>{kw(h.kw)}</td><td>{h.kw == null ? '–' : kwh(h.kw * 0.25)}</td><td>{h.occupants}</td><td>{h.quality}</td></tr>)}</tbody></table></div>
      </details>
    </>;
  }}</Loader>;
}

const EV = {scheduled_use: ['Scheduled use'], schedule_source: ['Schedule source'], last_scheduled_end: ['Last scheduled end'],
  occupancy: ['Occupancy', ' people'], occupancy_source: ['Occupancy source'], meter_kw: ['Meter', ' kW'], expected_idle_kw: ['Expected idle', ' kW'],
  excess_kw: ['Excess load', ' kW'], excess_kwh_per_interval: ['Excess per interval', ' kWh'], reading_time: ['Reading time'], freshness: ['Freshness']};
````

---

## FILE: frontend/src/pages/Timetable.jsx

````jsx
import React, {useState} from 'react';
import {useData, Loader, Card, Tag} from '../components/common';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

export default function Timetable({revision}) {
  const [f, setF] = useState({department: '', semester: '', section: '', room: '', weekday: '', on: '', q: ''});
  const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v !== '')).toString();
  const state = useData('/college/timetable' + (query ? '?' + query : ''), revision);
  const set = key => e => setF({...f, [key]: e.target.value, ...(key === 'on' && e.target.value ? {weekday: ''} : {})});
  return <Loader state={state}>{d => <>
    <Card title="Searchable class timetable" aside={<Tag kind="verified"/>}>
      <div className="filters wrap">
        <label>Search<input value={f.q} onChange={set('q')} placeholder="Subject, room or section"/></label>
        <label>Department<select value={f.department} onChange={set('department')}><option value="">All</option>{d.facets.departments.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Semester<select value={f.semester} onChange={set('semester')}><option value="">All</option>{d.facets.semesters.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Section<select value={f.section} onChange={set('section')}><option value="">All</option>{d.facets.sections.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Room<select value={f.room} onChange={set('room')}><option value="">All</option>{d.facets.rooms.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Weekday<select value={f.weekday} onChange={set('weekday')} disabled={!!f.on}><option value="">All</option>{DAYS.map((x, i) => <option key={x} value={i}>{x}</option>)}</select></label>
        <label>Date<input type="date" value={f.on} onChange={set('on')}/></label>
        <button onClick={() => setF({department: '', semester: '', section: '', room: '', weekday: '', on: '', q: ''})}>Clear</button>
      </div>
      {d.message && <p className="message" role="status">{d.message}</p>}
      {d.date_context && d.date_context.events.length > 0 && <p className="muted small">Calendar on {d.date_context.date}: {d.date_context.events.join('; ')}</p>}
      <p className="muted small">{d.count} entries. Activities that do not state a location on the sheet (placements, library, sports, projects, IIC) are listed but are not counted as room occupancy.</p>
      <div className="scroll tall"><table><thead><tr><th>Day</th><th>Time</th><th>Periods</th><th>Dept</th><th>Sem</th><th>Section</th><th>Subject</th><th>Room</th><th>Type</th><th>Academic year</th><th>Effective</th><th>Source</th><th>Status</th></tr></thead>
        <tbody>{d.rows.map(r => <tr key={r.id}><td>{r.weekday_name}</td><td>{r.start}–{r.end}</td><td>{r.periods}</td><td>{r.department}</td><td>{r.semester}</td><td>{r.section}</td>
          <td>{r.subject}</td><td>{r.room}</td><td>{r.kind === 'activity' ? 'Activity (location not stated)' : r.kind}</td><td>{r.academic_year}</td><td>{r.effective_from}</td>
          <td><a href={r.source} target="_blank" rel="noreferrer">PDF p.{r.source_page}</a></td><td><span className="pill verified">{r.status}</span></td></tr>)}
          {!d.rows.length && <tr><td colSpan="13">No verified published timetable entries match these filters. WattWise does not invent schedules.</td></tr>}</tbody></table></div>
    </Card>
    <Card title="Sources and coverage">
      <p className="small">{d.sources.verification_method} Retrieved {d.sources.retrieved}.</p>
      <ul className="small">{d.sources.timetables.map(t => <li key={t.source}><b>{t.department_name}, semester {t.semester}</b> ({t.academic_year}): <a href={t.source} target="_blank" rel="noreferrer">{t.source}</a> · {t.status}. {t.note}</li>)}</ul>
      <p className="small"><b>Not imported:</b></p>
      <ul className="small">{d.sources.not_imported.map(t => <li key={t.title}>{t.title}: {t.reason} <a href={t.source} target="_blank" rel="noreferrer">Index</a></li>)}</ul>
    </Card>
  </>}</Loader>;
}
````

---

## FILE: frontend/src/pages/Welcome.jsx

````jsx
import React from 'react';
import {go} from '../api/client';

export default function Welcome() {
  return <div className="welcome">
    <div className="welcome-card">
      <span className="brand"><span className="mark" aria-hidden="true"/>WattWise</span>
      <h1>Campus energy operations</h1>
      <p className="lede">Forecast demand, find avoidable load and approve savings across campus rooms.</p>
      <button className="primary big" onClick={() => go('/login')}>Login with Campus ID</button>
      <p className="fine">Prototype for Code Red 2026 · PS-09. Administrator access only.</p>
    </div>
  </div>;
}
````

---

## FILE: frontend/src/style.css

````css
/* WattWise · operations console. Neutral surfaces, one blue accent, status colour only for state. */
:root {
  --paper: #f5f6f8; --surface: #ffffff; --ink: #111827; --ink-2: #5b6472; --ink-3: #8a929e;
  --rule: #dfe3e8; --rule-soft: #eceff3; --hover: #f2f4f7;
  --accent: #1d5fd1; --accent-ink: #174ea6; --accent-soft: #eaf1fd;
  --good: #1a7f37; --warn: #9a5b00; --bad: #c0262d; --info: #1d5fd1;
  --display: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
  --body: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
  --radius: 8px;
  color-scheme: light;
}
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--paper); color: var(--ink); font: 14.5px/1.55 var(--body); font-variant-numeric: tabular-nums; -webkit-font-smoothing: antialiased; }
a { color: var(--accent-ink); text-decoration: none; }
a:hover { text-decoration: underline; text-underline-offset: 3px; }
h1, h2, h3 { font-family: var(--display); margin: 0; letter-spacing: -0.01em; }
h1 { font-size: 24px; font-weight: 650; line-height: 1.2; }
h2 { font-size: 15.5px; font-weight: 600; }
h3 { font-size: 14.5px; font-weight: 600; margin: 14px 0 6px; }
code { font: 12.5px ui-monospace, "Cascadia Mono", Consolas, monospace; background: var(--hover); padding: 1px 5px; border-radius: 4px; color: var(--ink-2); }
button, .button { font: 500 14px var(--body); border: 1px solid var(--rule); background: var(--surface); color: var(--ink);
  padding: 7px 14px; border-radius: 6px; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; line-height: 1.3; }
button:hover:not(:disabled), .button:hover { background: var(--hover); border-color: #c9ced6; text-decoration: none; }
button.primary, .button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
button.primary:hover:not(:disabled), .button.primary:hover { background: var(--accent-ink); border-color: var(--accent-ink); }
button.big { padding: 10px 18px; font-size: 14.5px; font-weight: 600; }
button.ghost { border-color: transparent; background: transparent; color: var(--ink-2); }
button.link { border: 0; background: none; padding: 0; color: var(--accent-ink); }
button:disabled { opacity: .5; cursor: not-allowed; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
input, select { font: inherit; padding: 8px 10px; border: 1px solid var(--rule); border-radius: 6px; background: var(--surface); color: var(--ink); }
input:focus, select:focus { border-color: var(--accent); outline: 2px solid var(--accent-soft); }
label { display: grid; gap: 5px; font-size: 13px; font-weight: 500; color: var(--ink-2); }
label input, label select { font-weight: 400; color: var(--ink); }

/* Welcome and login */
.welcome { min-height: 100vh; display: grid; place-items: center; padding: 24px; background: var(--paper); }
.welcome-card { width: min(420px, 100%); background: var(--surface); border: 1px solid var(--rule); border-radius: 12px; padding: 36px 32px; display: grid; gap: 16px;
  box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 8px 24px -12px rgba(16,24,40,.12); }
.welcome-card h1 { font-size: 28px; font-weight: 700; }
.welcome-card .brand { font-size: 18px; }
.welcome-card button.big { justify-content: center; width: 100%; }
.login h1 { font-size: 22px; }
.eyebrow { margin: 0; font-size: 13px; font-weight: 500; color: var(--ink-3); }
.lede { font-size: 15.5px; margin: 0; color: var(--ink-2); }
.lede-sm { font-size: 15px; color: var(--ink); margin: 0 0 4px; }
.fine { font-size: 12.5px; color: var(--ink-3); margin: 0; }
.back { justify-self: start; font-size: 13px; }

/* Shell: translucent taskbar with three menus */
.taskbar { position: sticky; top: 0; z-index: 20; display: flex; align-items: center; gap: 28px; padding: 0 clamp(12px, 3vw, 32px); height: 56px;
  background: rgba(255,255,255,.82); backdrop-filter: saturate(1.6) blur(14px); -webkit-backdrop-filter: saturate(1.6) blur(14px); border-bottom: 1px solid var(--rule); }
.brand { font: 700 16.5px var(--display); letter-spacing: -0.01em; color: var(--ink); text-decoration: none; display: flex; align-items: center; gap: 9px; }
.brand:hover { text-decoration: none; }
.mark { width: 22px; height: 22px; border-radius: 5px; background: var(--accent); position: relative; flex: none; }
.mark::after { content: ""; position: absolute; left: 6px; top: 4px; width: 9px; height: 14px; background: #fff;
  clip-path: polygon(60% 0, 0 58%, 45% 58%, 30% 100%, 100% 38%, 55% 38%); }
.taskbar nav { display: flex; gap: 4px; align-self: stretch; }
.taskbar nav a { text-decoration: none; padding: 0 12px; display: flex; align-items: center; font-weight: 500; color: var(--ink-2); border-bottom: 2px solid transparent; margin-bottom: -1px; }
.taskbar nav a:hover { color: var(--ink); }
.taskbar nav a[aria-current="page"] { color: var(--ink); border-bottom-color: var(--accent); font-weight: 600; }
.utility { margin-left: auto; display: flex; align-items: center; gap: 12px; }
.who { display: grid; text-align: right; line-height: 1.25; font-size: 13.5px; }
.who b { font-weight: 600; }
.who small { color: var(--ink-3); font-size: 12px; }
.simbar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 8px clamp(12px, 3vw, 32px); border-bottom: 1px solid var(--rule); background: var(--surface); font-size: 13.5px; color: var(--ink-2); }
.simbar b { color: var(--ink); font-weight: 600; }
.simbar button { padding: 5px 12px; font-size: 13px; }
.simbar .spacer { flex: 1; }
.notice { max-width: 520px; font-size: 13px; padding: 4px 10px; border-radius: 6px; background: #fff7e6; color: var(--warn); border: 1px solid #f3dba8; }
.notice.bad { background: #fdecec; color: var(--bad); border-color: #f2c2c4; }
.page { padding: 24px clamp(12px, 3vw, 32px) 48px; max-width: 1360px; margin: 0 auto; display: grid; gap: 16px; }
.page-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: end; gap: 12px 16px; padding-bottom: 4px; }
.page-head .eyebrow { margin-bottom: 2px; }
.tabs { display: flex; flex-wrap: wrap; gap: 2px; background: var(--hover); border: 1px solid var(--rule); border-radius: 8px; padding: 3px; }
.tabs a { text-decoration: none; padding: 5px 12px; border-radius: 6px; font-weight: 500; font-size: 13.5px; color: var(--ink-2); }
.tabs a:hover { color: var(--ink); text-decoration: none; }
.tabs a[aria-current="page"] { color: var(--ink); background: var(--surface); box-shadow: 0 1px 2px rgba(16,24,40,.08); font-weight: 600; }
.foot { font-size: 12.5px; color: var(--ink-3); padding: 16px clamp(12px, 3vw, 32px) 32px; max-width: 1360px; margin: 0 auto; }
.foot b { color: var(--ink-2); font-weight: 600; }
.loading { padding: 24px; color: var(--ink-2); }

/* Cards, stats, tables */
.card { background: var(--surface); border: 1px solid var(--rule); border-radius: var(--radius); padding: 18px 20px; min-width: 0; }
.card > summary { cursor: pointer; font: 600 15px var(--display); }
.card-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 8px 12px; margin-bottom: 12px; }
.card-head .muted { font-size: 13px; }
.grid { display: grid; gap: 16px; }
.grid.two { grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); }
.grid.inner { gap: 28px; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0; background: var(--surface); border: 1px solid var(--rule); border-radius: var(--radius); overflow: hidden; }
.stats .stat { border: 0; border-radius: 0; border-right: 1px solid var(--rule-soft); }
.stats .stat:last-child { border-right: 0; }
.stats.compact { grid-template-columns: repeat(auto-fit, minmax(170px, 230px)); margin: 10px 0; background: none; border: 0; gap: 12px; }
.stats.compact .stat { border: 1px solid var(--rule); border-radius: var(--radius); }
.stat { background: var(--surface); padding: 16px 18px; display: grid; gap: 4px; align-content: start; }
.stat-label { font-size: 13px; font-weight: 500; color: var(--ink-2); display: flex; gap: 6px; align-items: center; justify-content: space-between; }
.stat-label .pill { margin-left: auto; }
.stat-value { font: 650 30px/1.15 var(--display); letter-spacing: -0.02em; }
.stat-value small { font: 500 14px var(--body); color: var(--ink-2); letter-spacing: 0; }
.stat-note { font-size: 13px; color: var(--ink-2); }
.scroll { overflow-x: auto; }
.scroll.tall { max-height: 460px; overflow-y: auto; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 9px 12px 9px 0; border-bottom: 1px solid var(--rule-soft); vertical-align: top; }
thead th { font-size: 12.5px; font-weight: 600; color: var(--ink-2); border-bottom: 1px solid var(--rule); position: sticky; top: 0; background: var(--surface); white-space: nowrap; }
tbody tr:hover td { background: #fafbfc; }
tr.selected td { background: var(--accent-soft); }
tr.selected:hover td { background: var(--accent-soft); }
.muted { color: var(--ink-2); }
.small { font-size: 13.5px; }
.message { padding: 10px 14px; border-radius: 6px; background: #fff7e6; border: 1px solid #f3dba8; margin: 0; }
.message.bad { background: #fdecec; border-color: #f2c2c4; color: var(--bad); }
.filters { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; }
.filters.wrap { margin-bottom: 12px; }
.seg { display: inline-flex; border: 1px solid var(--rule); border-radius: 6px; overflow: hidden; }
.seg button { border: 0; border-radius: 0; border-right: 1px solid var(--rule); }
.seg button:last-child { border-right: 0; }
.seg button[aria-pressed="true"] { background: var(--accent-soft); color: var(--accent-ink); font-weight: 600; }

/* Status labels (colour always paired with words) */
.status { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 500; padding: 1px 8px; border-radius: 4px; background: var(--hover); color: var(--ink-2); white-space: nowrap; }
.status::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; flex: none; }
.status.warn { color: var(--warn); background: #fff4e0; }
.status.bad { color: var(--bad); background: #fdecec; }
.status.good { color: var(--good); background: #e9f6ec; }
.status.info { color: var(--info); background: var(--accent-soft); }
.pill { display: inline-block; font-size: 11.5px; font-weight: 500; padding: 0 6px; border-radius: 4px; border: 1px solid var(--rule); color: var(--ink-2); margin-left: 4px; line-height: 1.6; background: var(--surface); }
.pill.sim { color: var(--ink-3); }
.pill.verified { color: var(--good); border-color: #bfe0c7; }

/* Flags and evidence */
.flags { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }
.flag { border: 1px solid var(--rule); border-left: 3px solid var(--warn); border-radius: 6px; padding: 12px 14px; }
.flag.actionable { border-left-color: var(--accent); }
.flag h3 { margin: 0; }
.evidence { display: grid; gap: 4px; margin: 8px 0; font-size: 14px; }
.evidence div { display: grid; grid-template-columns: 170px 1fr; gap: 8px; }
.evidence dt { color: var(--ink-2); font-weight: 500; }
.evidence dt::first-letter { text-transform: uppercase; }
.evidence div { padding: 3px 0; border-bottom: 1px solid var(--rule-soft); }
.evidence { max-width: 560px; }
.evidence dd { margin: 0; }
.warn-card { border-left: 3px solid var(--warn); }
.reasoning { padding-left: 18px; display: grid; gap: 6px; font-size: 14px; margin: 0; }
.reasoning b { font-weight: 600; }
.checks { list-style: none; padding: 0; display: grid; gap: 6px; font-size: 14px; margin: 0; }
.checks li.ok { color: var(--ink); } .checks li.no { color: var(--bad); }
.checks li.ok::first-letter { color: var(--good); }
.checks small { color: var(--ink-2); margin-left: 6px; font-size: 13px; }
.decide { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 16px; padding-top: 16px; border-top: 1px solid var(--rule-soft); }
.rec { border-color: var(--rule); }
.room-head { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
.room-head h2 { font-size: 22px; }
.inputs { display: grid; gap: 8px; padding-left: 18px; margin: 0; }
.events { list-style: none; padding: 0; margin: 0; display: grid; gap: 0; font-size: 14px; }
.ev { display: grid; grid-template-columns: 110px 1fr auto; gap: 8px; padding: 7px 0; border-bottom: 1px solid var(--rule-soft); }
.ev-date { font-weight: 600; }
.ev.holiday .ev-date { color: var(--bad); } .ev.assessment .ev-date { color: var(--warn); }

/* Charts */
.chart { position: relative; padding-top: 16px; }
.chart svg { display: block; overflow: visible; }
.grid { } line.grid { stroke: var(--rule-soft); stroke-width: 1; }
.tick, .axis-unit { font-size: 12px; fill: var(--ink-2); }
.axis-unit { font-weight: 600; }
.bar-value { font-size: 12px; fill: var(--ink); font-weight: 500; }
.now-line { stroke: var(--ink-3); stroke-width: 1; stroke-dasharray: 3 3; }
.crosshair { stroke: var(--ink-2); stroke-width: 1; }
.tooltip { position: absolute; top: 8px; z-index: 5; pointer-events: none; background: var(--surface); color: var(--ink); border: 1px solid var(--rule); border-radius: 6px;
  padding: 8px 10px; font-size: 12.5px; display: grid; gap: 2px; min-width: 180px; box-shadow: 0 6px 20px -8px rgba(16,24,40,.25); }
.tooltip .swatch { border: 0; }
.legend { list-style: none; display: flex; flex-wrap: wrap; gap: 6px 18px; padding: 0; margin: 10px 0 0; font-size: 13.5px; color: var(--ink-2); }
.legend li { display: flex; align-items: center; gap: 6px; }
.legend b { font-weight: 600; margin-left: 4px; color: var(--ink); }
.legend.vertical { flex-direction: column; gap: 6px; margin: 0; }
.swatch { display: inline-block; width: 10px; height: 10px; border-radius: 2px; background: var(--c); flex: none; margin-right: 6px; vertical-align: -1px; }
.swatch.dash { height: 0; width: 16px; border-top: 2px dashed var(--c); background: none; border-radius: 0; }
.doughnut { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; }
.donut-value { font: 650 20px var(--display); fill: var(--ink); }

/* Calendar */
.cal-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; margin-top: 8px; }
.wd { font-size: 12px; font-weight: 500; color: var(--ink-2); text-align: center; }
.cal-day { min-height: 84px; border-radius: 6px; padding: 6px; font-size: 12.5px; border: 1px solid var(--rule-soft); display: grid; align-content: start; gap: 3px; }
.cal-day.teach { background: #edf3fc; } .cal-day.holiday { background: #fdeeee; } .cal-day.assessment { background: #fff5e0; }
.cal-day.off { background: #f3f4f6; } .cal-day.none { background: #fff; color: var(--ink-3); }
.cal-ev { font-size: 11.5px; line-height: 1.3; color: var(--ink-2); }
.year { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 16px; }
.month.compact .cal-day { min-height: 26px; padding: 3px; text-align: center; }
.month.compact h3 { margin: 0; }

/* Optimization summary: the decision in one line */
.headline { background: var(--surface); border: 1px solid var(--rule); border-left: 4px solid var(--accent); border-radius: var(--radius); padding: 18px 22px;
  display: grid; grid-template-columns: 1fr auto; gap: 14px 28px; align-items: center; }
.headline .eyebrow { grid-column: 1 / -1; color: var(--ink-2); display: flex; gap: 10px; align-items: center; }
.headline-text { font: 650 21px/1.3 var(--display); margin: 0; grid-column: 1 / -1; }
.headline-nums { display: flex; flex-wrap: wrap; gap: 10px 0; margin: 0; }
.headline-nums > div { display: grid; padding: 0 28px 0 0; margin-right: 28px; border-right: 1px solid var(--rule-soft); }
.headline-nums > div:last-child { border-right: 0; margin-right: 0; }
.headline-nums dt { font-size: 13px; color: var(--ink-2); }
.headline-nums dd { margin: 0; font: 650 26px/1.2 var(--display); letter-spacing: -0.02em; }
.headline-nums dd small { font: 500 14px var(--body); color: var(--ink-2); letter-spacing: 0; }
.headline-sub { margin: 0; font-size: 14px; color: var(--ink-2); grid-column: 1 / -1; }
.headline .decide { margin: 0; padding: 0; border: 0; align-self: end; }
.headline.calm { border-left-color: var(--good); grid-template-columns: 1fr; }
.headline.calm .headline-text { font-size: 17px; }

@media (max-width: 760px) {
  .taskbar { flex-wrap: wrap; gap: 6px 10px; height: auto; padding-top: 10px; }
  .taskbar nav { order: 3; width: 100%; justify-content: space-between; height: 40px; }
  .who small { display: none; }
  .grid.two { grid-template-columns: 1fr; }
  .stats .stat { border-right: 0; border-bottom: 1px solid var(--rule-soft); }
  .evidence div { grid-template-columns: 1fr; }
  .cal-day { min-height: 54px; }
  .cal-ev { display: none; }
  .headline { grid-template-columns: 1fr; }
  .headline-nums > div { padding-right: 18px; margin-right: 18px; }
  .headline-nums dd { font-size: 22px; }
}
````

---

## FILE: requirements.txt

````text
fastapi==0.162.0
uvicorn==0.54.0
lightgbm==4.6.0
numpy>=2,<3
httpx==0.28.1
````

---

## FILE: run.bat

````bat
@echo off
title WattWise
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  python -m venv .venv
)
echo Installing requirements...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo Install failed. See the error above.
  pause
  exit /b 1
)
echo.
echo WattWise is starting at http://127.0.0.1:8765
echo Login: BMSIT-DEMO-ADMIN-01 / WattWise-Demo-2026
echo Close this window or press Ctrl+C to stop.
start "" cmd /c "timeout /t 6 >nul & start http://127.0.0.1:8765"
".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
pause
````

---

## FILE: scenarios/bmsit/calendar_be_5.json

````json
{
  "term": {"start": "2026-08-28", "last_working_day": "2026-12-31"},
  "events": [
    {"start": "2026-08-17", "end": "2026-08-22", "title": "PAC Meeting to discuss delivery methods, assessment methods, learning activities and rubrics", "kind": "administrative"},
    {"start": "2026-08-24", "end": "2026-08-27", "title": "Course Registration of BE V Semester", "kind": "administrative"},
    {"start": "2026-08-26", "end": "2026-08-26", "title": "Ed Milad", "kind": "holiday"},
    {"start": "2026-08-28", "end": "2026-08-28", "title": "Commencement of V Semester Classes", "kind": "term"},
    {"start": "2026-09-03", "end": "2026-09-07", "title": "Mini project group formation and allotment of guides", "kind": "academic"},
    {"start": "2026-09-11", "end": "2026-09-11", "title": "Mini project synopsis submission", "kind": "academic"},
    {"start": "2026-09-12", "end": "2026-09-12", "title": "Announcement of Continuous Comprehensive Assessment (CCA) - CCA1 and CCA2", "kind": "academic"},
    {"start": "2026-09-14", "end": "2026-09-14", "title": "Ganesha Chaturthi", "kind": "holiday"},
    {"start": "2026-09-15", "end": "2026-09-15", "title": "Faculty Feedback-1 by students", "kind": "academic"},
    {"start": "2026-09-18", "end": "2026-09-18", "title": "Mini project synopsis approval by the Review Committee", "kind": "academic"},
    {"start": "2026-10-02", "end": "2026-10-02", "title": "Gandhi Jayanti", "kind": "holiday"},
    {"start": "2026-10-10", "end": "2026-10-10", "title": "Mahalaya Amavasya", "kind": "holiday"},
    {"start": "2026-10-12", "end": "2026-10-13", "title": "Mini project Review I", "kind": "academic"},
    {"start": "2026-10-15", "end": "2026-10-15", "title": "IA1 question papers scrutiny", "kind": "academic"},
    {"start": "2026-10-20", "end": "2026-10-20", "title": "Mahanavami", "kind": "holiday"},
    {"start": "2026-10-21", "end": "2026-10-21", "title": "Vijayadashami", "kind": "holiday"},
    {"start": "2026-10-22", "end": "2026-10-23", "title": "Evaluation of CCA1", "kind": "assessment"},
    {"start": "2026-10-26", "end": "2026-10-26", "title": "Valmiki Jayanthi", "kind": "holiday"},
    {"start": "2026-10-29", "end": "2026-10-31", "title": "Internal Assessment (IA1)", "kind": "assessment"},
    {"start": "2026-11-02", "end": "2026-11-02", "title": "Finalization of CCA1", "kind": "academic"},
    {"start": "2026-11-03", "end": "2026-11-04", "title": "Dropping of the courses", "kind": "administrative"},
    {"start": "2026-11-09", "end": "2026-11-09", "title": "Last date to enter IA1 marks in Contineo portal", "kind": "administrative"},
    {"start": "2026-11-10", "end": "2026-11-10", "title": "Balipadyami", "kind": "holiday"},
    {"start": "2026-11-14", "end": "2026-11-14", "title": "Parents Teachers Meeting", "kind": "academic"},
    {"start": "2026-11-27", "end": "2026-11-27", "title": "Kanakadasa Jayanti", "kind": "holiday"},
    {"start": "2026-12-07", "end": "2026-12-08", "title": "Mini project Review II", "kind": "academic"},
    {"start": "2026-12-10", "end": "2026-12-10", "title": "IA2 question papers scrutiny", "kind": "academic"},
    {"start": "2026-12-11", "end": "2026-12-12", "title": "Evaluation of CCA2", "kind": "assessment"},
    {"start": "2026-12-14", "end": "2026-12-14", "title": "Finalization of CCA2", "kind": "academic"},
    {"start": "2026-12-16", "end": "2026-12-18", "title": "Internal Assessment 2", "kind": "assessment"},
    {"start": "2026-12-23", "end": "2026-12-23", "title": "Withdrawal of the courses", "kind": "administrative"},
    {"start": "2026-12-25", "end": "2026-12-25", "title": "Date highlighted red on the calendar (no event text printed)", "kind": "highlighted"},
    {"start": "2026-12-26", "end": "2026-12-26", "title": "Last date to enter IA2 marks in Contineo portal", "kind": "administrative"},
    {"start": "2026-12-28", "end": "2026-12-28", "title": "Faculty Feedback-2 by students", "kind": "academic"},
    {"start": "2026-12-30", "end": "2026-12-30", "title": "Freezing of CIE marks and attendance in Contineo portal", "kind": "administrative"},
    {"start": "2026-12-31", "end": "2026-12-31", "title": "Last Working Day of V Semester classes", "kind": "term"}
  ]
}
````

---

## FILE: scenarios/bmsit/sources.json

````json
{
  "college": "BMS Institute of Technology & Management (BMSIT&M), Yelahanka, Bengaluru",
  "retrieved": "2026-12-11",
  "index_pages": {
    "timetables": "https://bmsit.ac.in/timetables.php",
    "calendars": "https://bmsit.ac.in/announcement.php"
  },
  "verification_method": "Each imported row was transcribed by reading the rendered page image of the published PDF (the PDFs are scans without a text layer). Faculty names printed on the sheets are deliberately not imported.",
  "timetables": [
    {"file": "timetable_cse_5.txt", "department": "CSE", "department_name": "Computer Science and Engineering", "semester": 5,
     "academic_year": "2026-27 (Odd)", "source": "https://bmsit.ac.in/img/pdf/timetable/5cse.pdf", "pages": 15,
     "status": "verified", "note": "All 15 section sheets imported. Sections D, E and F carry VERSION-IV w.e.f. 29-09-2026; the others w.e.f. 28-08-2026. Sections L and M both print Class Room EAB-209 on the published sheets."},
    {"file": "timetable_eee_5.txt", "department": "EEE", "department_name": "Electrical and Electronics Engineering", "semester": 5,
     "academic_year": "2026-27 (Odd)", "source": "https://bmsit.ac.in/img/pdf/timetable/5eee.pdf", "pages": 1,
     "status": "verified", "note": "Wednesday period V reads 'SP' as a handwritten entry on the published sheet."}
  ],
  "subjects": {
    "CSE": {"SE": "Software Engineering and Project Management (BCS501)", "SEPM": "Software Engineering and Project Management (BCS501)",
            "CN": "Computer Networks (BCS502)", "TOC": "Theory of Computation (BCS503)", "WEB LAB": "Web Technology Laboratory (BCSL504)",
            "CN LAB": "Computer Networks laboratory (BCS502 IPCC)", "PE-1": "Professional Elective I: Artificial Intelligence / Cybersecurity (BCS505B/BCS505E)",
            "PE": "Professional Elective Course I (BCS505X)", "PE.I": "Professional Elective Course I (BCS505B/BCS505E)", "AI/CySec": "Artificial Intelligence / Cybersecurity (BCS505B/BCS505E)",
            "PE-2": "Printed as PE-2 on the sheet; not listed in that sheet's subject table",
            "RMIPR": "Research Methodology and IPR (BRMK507)", "EVS": "Environmental Studies / Science Project (BESK508, BESKP508 or 1BCSP508 as printed)",
            "YOGA": "Yoga (NCMC, BYOK509)", "MINI PROJECT": "Mini Project (BCS506)", "CRC": "Career Readiness Class"},
    "EEE": {"M&E": "Management and Electrical Economics (BEE501)", "SP": "Signal Processing (BEE502)", "PE": "Power Electronics (BEE503)",
            "PE Lab": "Power Electronics Laboratory (BEEL504)", "SP Lab": "Signal Processing laboratory (BEE502 practical)",
            "PEC-I": "PE Course I: High Voltage Engineering / Sensors and Transducers (BEE505A/BEE505C)", "MP": "Mini Project (BEE506)",
            "RMIPR": "Research Methodology and IPR (BRMK507)", "ESP": "Environmental Science Project (1BEEP508)", "NCMC": "Physical Education (BPEK509)"}
  },
  "calendars": [
    {"file": "calendar_be_5.json", "title": "Tentative Calendar of Events (CoE) of B.E. V Semester 2026-27 (ODD)",
     "source": "https://bmsit.ac.in/admin/photo/announcement/197.pdf", "academic_year": "2026-27 (Odd)", "semester": 5,
     "approved": "2026-10-06", "status": "verified", "note": "The calendar is marked Tentative by the college. Semester-end examination dates are not printed."}
  ],
  "not_imported": [
    {"title": "Other department and semester timetables (36 PDFs)", "source": "https://bmsit.ac.in/timetables.php", "reason": "Published as scanned PDFs; not transcribed for this prototype. The app reports them as unavailable rather than inventing schedules."},
    {"title": "Calendar - B.E - 1st, 3rd and 7th Semester 2026-27 (Odd), Summer semester calendars, PG calendars", "source": "https://bmsit.ac.in/announcement.php", "reason": "Not imported for this prototype. Only the B.E. V Semester calendar, which matches the imported V semester timetables, is used."}
  ]
}
````

---

## FILE: scenarios/bmsit/timetable_cse_5.txt

````text
# Source: https://bmsit.ac.in/img/pdf/timetable/5cse.pdf  (Dept of CSE, V Semester B.E., AY 2026-2027 ODD)
# Format: @section|division|version|wef|room|pdf_page
# then DAY: PERIODS=SUBJECT[@ROOM]; ...   periods I..VII
@A|Division-1|Version-2|2026-08-28|Lab-CR-202|1
MON: I-II=CN LAB; III=CN; IV=PE-1; V=TOC (TUT); VI-VII=EVS (PROJECT)
TUE: I=PE-1; II=TOC; III=CN; IV=SE; V-VI=MINI PROJECT
WED: I=CN; II=SE; III-IV=PLACEMENTS; VI-VII=YOGA (NCMC)
THU: I=TOC; II=RMIPR; III-IV=WEB LAB; V-VI=REMEDIAL CLASS
FRI: I=SE; II=TOC; III=RMIPR; IV=PE-1; V=PROCTORING
SAT: I-II=IIC Activities; III-IV=Departmental Activities
@B|Division-1|Version-3|2026-08-28|Lab-CR-203|2
MON: I=SE; II=TOC; III=CN; IV=PE-1; V=PE-2; VI=MINI PROJECT; VII=PROCTORING
TUE: I=PE-1; II=RMIPR; III=TOC; IV=PE-2; V-VI=WEB LAB
WED: I=CN; II=TOC; III-IV=CN LAB; VI-VII=YOGA (NCMC)
THU: I=RMIPR; II=CN; III=SE; IV=MINI PROJECT
FRI: I=TOC; II=SE; III=PE-2; IV=PE-1; V-VI=PLACEMENTS; VII=EVS (PROJECTS)
SAT: I-II=IIC Activities; III-IV=Departmental Activities
@C|Division-1|Version-3|2026-08-28|Lab-CR-204|3
MON: I=TOC; II=RMIPR; III=CN; IV=PE-1; V=PE-2
TUE: I=PE-1; II=SE; III=SE; IV=PE-2; V=TOC; VI-VII=PLACEMENTS
WED: I-II=WEB LAB; III=TOC (TUT); IV=RMIPR; V=EVS (Project); VI-VII=YOGA (NCMC)
THU: I=SE; II=CN; III=TOC; IV=CN
FRI: I-II=CN LAB; III=PE-2; IV=PE-1
SAT: I-II=IIC Activities; III-IV=Departmental Activities
@D|Division-2|Version-IV|2026-09-29|CVR-CR-205|4
MON: I=TOC; II=SEPM; III=CN; IV=CRC; V-VI=EVS project
TUE: I=RMIPR; II=PE.I; III-IV=CN-Lab@CVR 411C; V-VI=Mini-Project
WED: I-II=Web-Lab@CVR 411C; III=TOC; IV=PE.I; V=Proctoring; VI-VII=Mandatory Course-Yoga
THU: I=CN; II=SEPM; III=CN; IV=TOC; V=CRC
FRI: I=PE.I; II=SEPM; III=TOC; IV=RMIPR
SAT: I-II=IIC Activities; III-IV=Department Activities
@E|Division-2|Version-IV|2026-09-29|EAB-201|5
MON: I-II=CN-Lab@CVR 411C; III=TOC; IV=SEPM; V-VI=EVS Project
TUE: I=CN; II=PE.I; III=TOC; IV=RMIPR; V-VI=Mini-Project
WED: I=TOC; II=CN; III=SEPM; IV=PE.I; V=Proctoring; VI-VII=Mandatory Course-Yoga
THU: I=RMIPR; II=SEPM; III-IV=Web-Lab@CVR 411C
FRI: I=PE.I; II=CN; III=TOC; IV=CRC; V=CRC
SAT: I-II=IIC Activities; III-IV=Department Activities
@F|Division-2|Version-IV|2026-09-29|EAB-202|6
MON: I=SEPM; II=TOC; III-IV=Web-Lab@CVR 411C; V-VI=EVS Project
TUE: I=CN; II=PE.I; III=SEPM; IV=TOC; V-VI=Mini-Project
WED: I=CRC; II=SEPM; III=RMIPR; IV=PE.I; V=Proctoring; VI-VII=Mandatory Course-Yoga
THU: I-II=CN-Lab@CVR 411C; III=CN; IV=RMIPR; V=CRC
FRI: I=PE.I; II=TOC; III=CN; IV=TOC
SAT: I-II=IIC Activities; III-IV=Department Activities
@7|Division-3|(none printed)|2026-08-28|EAB 203|7
MON: I=TOC; II=AI/CySec; III=SEPM; IV=RMIPR; V-VI=CN LAB@LB-511A; VII=Library
TUE: I=AI/CySec; II=CN; III=TOC; IV=SEPM; V-VII=Mini Project
WED: I=SEPM; II=CRC; III=CN; IV=AI/CySec; V=Library; VI-VII=NCMC
THU: I-II=Web Tech LAB@LB-511B; III=CN; IV=TOC; V-VI=Env Studies; VII=Library
FRI: I=TOC; II=CRC; III=RMIPR; IV=Proctoring; V-VII=Mini Project
@8|Division-3|(none printed)|2026-08-28|EAB 204|8
MON: I=TOC; II=AI/CySec; III=TOC; IV=SEPM; V-VI=Web Tech LAB@LB-511B; VII=Library
TUE: I=AI/CySec; II=RMIPR; III=CN; IV=Proctoring; V-VII=Mini Project
WED: I=CN; II=SEPM; III=TOC; IV=AI/CySec; V=Library; VI-VII=NCMC
THU: I=RMIPR; II=CN; III-IV=CN LAB@LB-511A; V-VI=Env Studies; VII=Library
FRI: I=SEPM; II=TOC; III=CRC; IV=CRC; V-VII=Mini Project
@9|Division-3|(none printed)|2026-08-28|EAB 205|9
MON: I=TOC; II=AI/CySec; III=CN; IV=CRC; V-VII=Mini Project
TUE: I=AI/CySec; II=SEPM; III=RMIPR; IV=TOC; V-VI=Web Tech LAB@LB-511B; VII=Library
WED: I=CN; II=TOC; III=SEPM; IV=AI/CySec; V=Library; VI-VII=NCMC
THU: I=RMIPR; II=CN; III-IV=CN LAB@LB-511B; V-VI=Env Studies; VII=Library
FRI: I=SEPM; II=CRC; III=TOC; IV=Proctoring; V-VII=Mini Project
@J|Division-4|(none printed)|2026-08-28|EAB-206|10
MON: I=SEPM; II=TOC; III=CN; IV=Library; V-VII=Mini Project
TUE: I=CN; II=PE; III=TOC; IV=Placement; V-VI=WEB LAB (J1) / CN LAB (J2)@ATLAB / 307; VII=Sports
WED: I=PE; II=CN; III-IV=WEB LAB (J2) / CN LAB (J1)@BSN306 / 308; V=Library; VI-VII=CULTURAL
THU: I=RMIPR; II=SEPM; III=TOC; IV=PE; V-VI=Environmental Studies Project; VII=Library
FRI: I=TOC; II=RMIPR; III=SEPM; IV=Placement; V-VI=Proctoring; VII=Sports
SAT: I-II=IIC Activity; III-IV=Department Activity; V-VII=IIC Activity
@K|Division-4|(none printed)|2026-08-28|EAB-207|11
MON: I-II=WEB LAB (K1) / CN LAB (K2)@306 / 308; III=SEPM; IV=TOC; V-VI=MINI PROJECT; VII=Library
TUE: I=SEPM; II=PE; III-IV=WEB LAB (K2) / CN LAB (K1)@306 / 308; V-VI=Environmental Studies Project; VII=Sports
WED: I=PE; II=TOC; III=CN; IV=PLACEMENT; V=Placement; VI-VII=CULTURAL
THU: I=RMIPR; II=CN; III=TOC; IV=PE; V=Library; VI-VII=Department Activity
FRI: I=TOC; II=RMIPR; III=CN; IV=SEPM; V-VI=Proctoring; VII=Department Activity
SAT: I-II=IIC Activity; III-IV=Department Activity; V-VII=IIC Activity
@L|Cluster-5|(none printed)|2026-08-28|EAB-209|12
MON: I=CN; II=SEPM; III=TOC; IV=Placement; V-VI=WEB LAB (L1) / CN LAB (L2)@306 / 308; VII=Sports
TUE: I=TOC; II=PE; III-IV=WEB LAB (L2) / CN LAB (L1)@BSN-602 / BSN-612; V-VI=Environmental Studies Project; VII=Department Activity
WED: I=PE; II=SEPM; III=TOC; IV=Placement; V=Library; VI-VII=CULTURAL
THU: I=RMIPR; II=TOC; III=CN; IV=PE; V-VI=MINI PROJECT; VII=Sports
FRI: I=CN; II=SEPM; III=RMIPR; IV=Library; V-VI=Proctoring; VII=Department Activity
SAT: I-II=IIC Activity; III-IV=Department Activity; V-VII=IIC Activity
@M|Division-5|(none printed)|2026-08-28|EAB-209|13
MON: I=PE; II=CN; III=SEPM; IV=TOC; V-VI=MINI PROJECT; VII=SPORTS
TUE: I-II=WEB LAB (M1) / CN LAB (M2)@306 / 308; III=CN; IV=PE; V-VI=ENVIRONMENTAL STUDIES PROJECT; VII=SPORTS
WED: I=RMIPR; II=TOC; III=SEPM; IV=PLACEMENT; V=PROCTORING; VI-VII=CULTURAL
THU: I=TOC; II=CN; III=RMIPR; IV=PLACEMENT; V-VII=MINI PROJECT
FRI: I=SEPM; II=TOC; III=PE; IV=LIBRARY; V-VI=WEB LAB (M2) / CN LAB (M1)@306 / 308; VII=SPORTS
SAT: I-II=IIC Activity; III-IV=IIC Activity; V-VII=IIC Activity
@N|Division-5|(none printed)|2026-08-28|BSN-CR-101|14
MON: I=PE; II=CN; III=TOC; IV=PLACEMENT; V-VI=WEB LAB (N2) / CN LAB (N1)@ATLAB / 307; VII=SPORTS
TUE: I=CN; II=TOC; III=SEPM; IV=PE; V-VII=MINI PROJECT
WED: I=SEPM; II=TOC; III-IV=WEB LAB (N1) / CN LAB (N2)@ATLAB / 307; V=PROCTORING; VI-VII=CULTURAL
THU: I=TOC; II=SEPM; III=RMIPR; IV=PLACEMENT; V-VII=MINI PROJECT
FRI: I=RMIPR; II=CN; III=PE; IV=LIBRARY; V-VI=ENVIRONMENTAL STUDIES PROJECT; VII=SPORTS
SAT: I-II=IIC Activity; III-IV=IIC Activity; V-VII=IIC Activity
@O|Division-5|(none printed)|2026-08-28|BSN-CR-102|15
MON: I=PE; II=TOC; III=CN; IV=RMIPR; V-VI=ENVIRONMENTAL STUDIES PROJECT; VII=SPORTS
TUE: I=SEPM; II=CN; III=TOC; IV=PE; V-VI=WEB LAB (O1) / CN LAB (O2)@BSN 602 / BSN 308; VII=SPORTS
WED: I=RMIPR; II=TOC; III=SEPM; IV=PLACEMENT; V=PROCTORING; VI-VII=CULTURAL
THU: I=CN; II=SEPM; III=TOC; IV=PLACEMENT; V-VII=MINI PROJECT
FRI: I-II=WEB LAB (O2) / CN LAB (O1)@BSN 307 / BSN 308; III=PE; IV=LIBRARY; V-VII=MINI PROJECT
SAT: I-II=IIC Activity; III-IV=IIC Activity; V-VII=IIC Activity
````

---

## FILE: scenarios/bmsit/timetable_eee_5.txt

````text
# Source: https://bmsit.ac.in/img/pdf/timetable/5eee.pdf  (Dept of EEE, V Semester, "Revised Time Table", WEF 28-08-2026)
# The sheet prints no section letter; it is recorded as section "-" (single section on the sheet).
# Lab cells are split by batch (B1/B2/B3); faculty initials printed on the sheet are omitted.
@-|(not printed)|Revised Time Table|2026-08-28|402|1
MON: I=SP; II=PE; III=PEC-I; IV=Proctoring; V-VII=MP
TUE: I=PE; II=SP; III=M&E; IV=ESP; V=ESP; VI-VII=PE Lab (B1) / SP Lab (B2)
WED: I=PEC-I; II=PE; III=RMIPR; IV=M&E; V=SP; VI-VII=NCMC
THU: I-II=PE Lab (B2) / SP Lab (B3); III=M&E; IV=PEC-I; V-VII=MP
FRI: I-II=PE Lab (B2) / SP Lab (B1); III=PE; IV=RMIPR
SAT: I-II=IIC ACTIVITIES; III-IV=DEPT ACTIVITIES
````

---

## FILE: scenarios/floor.json

````json
[
  {"id":"lab-a","name":"Computer Lab A","type":"Teaching lab","capacity":24,"idle_kw":0.4,"session":[540,960],"base_end":1110,"scenario":"Demo scenario: workstations stay on after scheduled use","equipment":[{"id":"workstations","label":"Workstations","category":"Computing","kw":2.0,"essential":false,"permitted":["shutdown"]},{"id":"network","label":"Networking","category":"Network","kw":0.4,"essential":true,"permitted":[]}]},
  {"id":"class-b","name":"Classroom B","type":"Classroom","capacity":30,"idle_kw":0.15,"session":[540,960],"base_end":1080,"scenario":"Demo scenario: occupants stay after the timetable ends","equipment":[{"id":"lighting","label":"Lighting and ventilation","category":"Lighting & HVAC","kw":1.15,"essential":false,"permitted":[]},{"id":"standby","label":"Room services","category":"Room services","kw":0.15,"essential":true,"permitted":[]}]},
  {"id":"server-c","name":"Server Room C","type":"Infrastructure","capacity":2,"idle_kw":3.6,"session":null,"base_end":1440,"scenario":"Demo scenario: essential servers and cooling run overnight","equipment":[{"id":"servers","label":"Server racks","category":"Computing","kw":2.8,"essential":true,"permitted":[]},{"id":"cooling","label":"Rack cooling","category":"Lighting & HVAC","kw":0.8,"essential":true,"permitted":[]}]},
  {"id":"lab-cr-202","name":"Lab-CR-202","type":"Classroom (BMSIT&M timetable)","capacity":66,"idle_kw":0.1,"session":null,"timetable_room":"Lab-CR-202","headcount":60,"base_end":0,"scenario":"Verified timetable: CSE V sem section A home room","equipment":[{"id":"lights-fans","label":"Lights and fans","category":"Lighting & HVAC","kw":1.2,"essential":false,"permitted":[]},{"id":"projector","label":"Projector","category":"AV","kw":0.3,"essential":false,"permitted":[]},{"id":"standby","label":"Room services","category":"Room services","kw":0.1,"essential":true,"permitted":[]}]},
  {"id":"eab-206","name":"EAB-206","type":"Classroom (BMSIT&M timetable)","capacity":66,"idle_kw":0.1,"session":null,"timetable_room":"EAB-206","headcount":60,"base_end":0,"scenario":"Verified timetable: CSE V sem section J home room","equipment":[{"id":"lights-fans","label":"Lights and fans","category":"Lighting & HVAC","kw":1.2,"essential":false,"permitted":[]},{"id":"projector","label":"Projector","category":"AV","kw":0.3,"essential":false,"permitted":[]},{"id":"standby","label":"Room services","category":"Room services","kw":0.1,"essential":true,"permitted":[]}]},
  {"id":"cvr-411c","name":"CVR 411C","type":"Computer lab (BMSIT&M timetable)","capacity":36,"idle_kw":0.4,"session":null,"timetable_room":"CVR 411C","headcount":30,"base_end":0,"scenario":"Verified timetable: CN and Web labs for CSE V sem sections D, E and F","equipment":[{"id":"workstations","label":"Workstations","category":"Computing","kw":2.6,"essential":false,"permitted":[]},{"id":"lights-fans","label":"Lights and fans","category":"Lighting & HVAC","kw":0.9,"essential":false,"permitted":[]},{"id":"network","label":"Networking","category":"Network","kw":0.4,"essential":true,"permitted":[]}]},
  {"id":"eee-402","name":"Room 402 (EEE)","type":"Classroom (BMSIT&M timetable)","capacity":66,"idle_kw":0.1,"session":null,"timetable_room":"402","headcount":55,"base_end":0,"scenario":"Verified timetable: EEE V sem room","equipment":[{"id":"lights-fans","label":"Lights and fans","category":"Lighting & HVAC","kw":1.1,"essential":false,"permitted":[]},{"id":"projector","label":"Projector","category":"AV","kw":0.3,"essential":false,"permitted":[]},{"id":"standby","label":"Room services","category":"Room services","kw":0.1,"essential":true,"permitted":[]}]}
]
````

---

## FILE: scripts/__init__.py

````python

````

---

## FILE: scripts/benchmark.py

````python
"""Measure training, forecasting and API latency at 100 and 1,000 rooms. Writes docs/BENCHMARK.md.

Run: python -m scripts.benchmark   (from the project folder)
Synthetic rooms are clones of the 7 room templates with their own seeded noise.
"""
import os
import platform
import statistics
import tempfile
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np

from backend.app import forecasting
from backend.app.simulator import ROOMS

ROOT = Path(__file__).resolve().parents[1]


def room_matrix(n_rooms):
    templates = list(ROOMS.values())
    base = {r["id"]: forecasting.dataset(r) for r in templates}
    rng = np.random.default_rng(42)
    for i in range(n_rooms):
        x, y, _, _ = base[templates[i % len(templates)]["id"]]
        x = np.asarray(x, float)
        yield x, np.asarray(y, float) + rng.normal(0, 0.05, len(y))


def time_training(n_rooms):
    start = time.perf_counter()
    models = []
    for x, y in room_matrix(n_rooms):
        cut = len(y) - 7 * 96
        models.append(lgb.train(forecasting.PARAMS, lgb.Dataset(x[:cut], label=y[:cut]), num_boost_round=forecasting.ROUNDS))
    return time.perf_counter() - start, models


def time_forecast(models, n_rooms):
    x96 = [np.asarray(forecasting.dataset(r)[0][-96:], float) for r in ROOMS.values()]
    start = time.perf_counter()
    for i in range(n_rooms):
        models[i % len(models)].predict(x96[i % len(x96)], num_threads=1)
    return time.perf_counter() - start


def api_latency(samples=40):
    os.environ["WATTWISE_DB"] = str(Path(tempfile.mkdtemp()) / "bench.db")
    from fastapi.testclient import TestClient
    from backend.app.main import app
    out = {}
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"})
        for path in ("/api/overview", "/api/forecasting?room=lab-a", "/api/optimization", "/api/college/timetable"):
            c.get(path)
            times = []
            for _ in range(samples):
                t = time.perf_counter()
                c.get(path)
                times.append((time.perf_counter() - t) * 1000)
            out[path] = (statistics.median(times), sorted(times)[int(0.95 * len(times)) - 1])
    return out


def main():
    lines = ["# Benchmark", "", f"Measured by `python -m scripts.benchmark` on {platform.platform()}, "
             f"Python {platform.python_version()}, single thread. Synthetic rooms are clones of the 7 templates.", ""]
    t100, models = time_training(100)
    lines += ["| Task | Rooms | Time |", "| --- | ---: | ---: |", f"| Train LightGBM (5 weeks, 15-min) | 100 | {t100:.1f} s |"]
    for n in (100, 1000):
        lines.append(f"| Forecast next 96 intervals | {n} | {time_forecast(models, n) * 1000:.0f} ms |")
    t1000, _ = time_training(1000)
    lines.append(f"| Train LightGBM (5 weeks, 15-min) | 1000 | {t1000:.1f} s |")
    lines += ["", "| Endpoint (7 rooms) | Median | p95 |", "| --- | ---: | ---: |"]
    for path, (med, p95) in api_latency().items():
        lines.append(f"| `GET {path}` | {med:.0f} ms | {p95:.0f} ms |")
    lines += ["", "Scaling path: training is per room and embarrassingly parallel (worker queue); forecasts are cached per issue time; "
              "readings move to a partitioned time-series table (PostgreSQL/TimescaleDB) keyed by room and interval; the API is stateless apart from the session table."]
    out = ROOT / "docs" / "BENCHMARK.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
````

---

## FILE: tests/test_improvements.py

````python
"""Tests for the review fixes: cost and CO2, planner trade-offs, forecast evaluation, ingestion, hardening."""
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import config, planner
from backend.app.main import app

ADMIN = {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"}
DEVICE = {"X-Device-Key": "demo-esp32-lab-a-key-2026"}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "demo.db")
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=self.db))
        self.api = self.enterContext(TestClient(app))

    def login(self):
        r = self.api.post("/api/auth/login", json=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.api.headers["X-CSRF-Token"] = r.json()["csrf"]


class Planner(unittest.TestCase):
    EQUIPMENT = [{"label": "Workstations", "current_kw": 2.0, "essential": False},
                 {"label": "Networking", "current_kw": 0.4, "essential": True}]

    def test_worked_numbers_unchanged(self):
        plans = planner.compare(self.EQUIPMENT, self.EQUIPMENT[0], 2.0, 0.03)
        self.assertEqual({p["action"]: p["kwh"] for p in plans}, {"Shut down now": 0.8, "Defer 15 min": 1.3, "Keep running": 4.8})
        self.assertEqual(plans[0]["action"], "Shut down now")
        self.assertEqual(plans[0]["impact"], config.impact(4.0))

    def test_every_plan_can_win(self):
        winners = {row["selected"] for row in planner.sensitivity(self.EQUIPMENT, self.EQUIPMENT[0], 2.0, 0.03)}
        self.assertEqual(winners, {"Shut down now", "Defer 15 min", "Keep running"})

    def test_property_selection_is_minimum_and_savings_non_negative(self):
        rng = random.Random(7)
        for _ in range(300):
            device_kw, other = rng.uniform(0.1, 6), rng.uniform(0, 4)
            equipment = [{"label": "D", "current_kw": device_kw, "essential": False},
                         {"label": "E", "current_kw": other, "essential": True}]
            hours = rng.choice([0.5, 1, 1.5, 2, 3])
            plans = planner.compare(equipment, equipment[0], hours, rng.random(), rng.choice([None, rng.random()]))
            self.assertTrue(all(p["saving"] >= 0 for p in plans))
            self.assertTrue(all(p["expected_kwh"] >= other * hours - 1e-3 for p in plans))  # essential load always kept
            self.assertEqual(plans[0]["expected_cost_inr"], min(p["expected_cost_inr"] for p in plans))
            keep = next(p for p in plans if p["action"] == "Keep running")
            self.assertEqual(keep["p_disrupt"], 0)


class Api(Base):
    def setUp(self):
        super().setUp()
        self.login()

    def test_cost_and_co2_everywhere(self):
        o = self.api.get("/api/overview").json()
        for key in ("estimated", "saved", "energy_today"):
            self.assertEqual(set(o[key]), {"kwh", "inr", "co2_kg"})
        ex = o["extrapolation"]
        self.assertGreater(ex["teaching_days_per_semester"], 50)
        self.assertGreater(ex["total"]["inr"], 0)
        self.assertTrue(ex["assumptions"])

    def test_forecast_evaluation_reports_cv_and_intervals(self):
        f = self.api.get("/api/forecasting?room=lab-a").json()
        room = f["evaluation"]["rooms"]["lab-a"]
        self.assertEqual(len(room["folds"]), 3)
        for fold in room["folds"]:
            self.assertLess(fold["test_from"], fold["test_through"])
        self.assertIsNotNone(room["model_cv_rmse"])
        self.assertTrue(0.5 < room["interval_coverage_80"] <= 1)
        band = [p for p in f["series"] if "lo" in p]
        self.assertEqual(len(band), 96)
        self.assertTrue(all(p["lo"] <= p["predicted"] <= p["hi"] for p in band))
        self.assertIn("synthetic", f["evaluation"]["data_note"])

    def test_no_leakage_from_observed_data(self):
        """Observed occupancy and weather, and any reading after the issue time, must not change the forecast."""
        from datetime import datetime, timedelta
        from backend.app import forecasting
        from backend.app.storage import transaction
        o = self.api.get("/api/overview").json()
        now = datetime.fromisoformat(o["clock"])
        targets = [now + forecasting.STEP * n for n in range(1, 97)]
        with transaction(True) as db:
            before, _, _ = forecasting.predict(db, o["run"], "lab-a", targets)
            db.execute("UPDATE readings SET occupants=99, temperature=99 WHERE run=?", (o["run"],))
            for t in targets:  # pretend the future has already been metered, with absurd values
                db.execute("INSERT INTO readings VALUES (?,?,?,?,?,?,?)", (o["run"], "lab-a", t.isoformat(), 50.0, 30, 45.0, "complete"))
            after, _, _ = forecasting.predict(db, o["run"], "lab-a", targets)
        self.assertEqual(before, after)

    def test_security_headers(self):
        r = self.api.get("/api/overview")
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertEqual(r.headers["cache-control"], "no-store")


class Ingestion(Base):
    ROW = {"room": "lab-a", "interval_end": "2026-12-01T17:15:00+05:30", "kw": 2.41, "occupants": 0, "temperature_c": 26.5}

    def post(self, rows, headers=DEVICE):
        return self.api.post("/api/ingest/readings", json={"readings": rows}, headers=headers)

    def test_device_ingest_is_idempotent_and_validated(self):
        first = self.post([self.ROW]).json()
        self.assertEqual((first["accepted"], first["duplicates"]), (1, 0))
        again = self.post([self.ROW]).json()
        self.assertEqual((again["accepted"], again["duplicates"]), (0, 1))
        conflict = self.post([{**self.ROW, "kw": 1.0}]).json()
        self.assertEqual(conflict["quarantined"], 1)
        bad = self.post([{**self.ROW, "interval_end": "2026-12-01T17:10:00+05:30"},
                         {**self.ROW, "interval_end": "2026-12-01T17:30:00"},
                         {**self.ROW, "kw": -1}, {**self.ROW, "room": "server-c"},
                         {**self.ROW, "mac_address": "aa:bb:cc:dd:ee:ff"}]).json()
        self.assertEqual(bad["quarantined"], 5)
        self.assertTrue(any("aggregate" in r for r in bad["reasons"]))
        self.assertTrue(any("registered" in r for r in bad["reasons"]))

    def test_csv_and_auth(self):
        csv = "room,interval_end,kw,occupants\nlab-a,2026-12-01T17:30:00+05:30,2.4,0\nlab-a,2026-12-01T17:45:00+05:30,0.4,0\n"
        r = self.api.post("/api/ingest/readings", content=csv, headers={**DEVICE, "Content-Type": "text/csv"})
        self.assertEqual(r.json()["accepted"], 2)
        self.assertEqual(self.post([self.ROW], headers={}).status_code, 401)
        self.assertEqual(self.post([self.ROW], headers={"X-Device-Key": "wrong"}).status_code, 401)
        self.login()
        report = self.api.get("/api/data-quality").json()
        self.assertEqual(report["ingested"]["measurements"], 2)

    def test_throttle_survives_restart(self):
        for _ in range(5):
            self.api.post("/api/auth/login", json={**ADMIN, "password": "nope"})
        with TestClient(app) as restarted:
            self.assertEqual(restarted.post("/api/auth/login", json=ADMIN).status_code, 429)


if __name__ == "__main__":
    unittest.main()
````

---

## FILE: tests/test_security_and_demo.py

````python
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.main import app
from backend.app.storage import transaction

ADMIN = {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "WattWise-Demo-2026"}
GETS = ["/api/overview", "/api/rooms/lab-a", "/api/forecasting", "/api/forecasting?room=lab-a", "/api/optimization",
        "/api/actions", "/api/recommendations/x", "/api/college/timetable", "/api/college/calendar?year=2026&month=12",
        "/api/college/sources", "/api/auth/session"]
POSTS = ["/api/simulation/advance", "/api/simulation/reset", "/api/simulation/occupancy", "/api/recommendations/x/decision"]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name) / "demo.db")))
        self.api = self.enterContext(TestClient(app))

    def login(self, client=None):
        client = client or self.api
        response = client.post("/api/auth/login", json=ADMIN)
        self.assertEqual(response.status_code, 200, response.text)
        client.headers["X-CSRF-Token"] = response.json()["csrf"]
        return response.json()


class Unauthenticated(Base):
    def test_no_campus_data_without_session(self):
        for path in GETS:
            response = self.api.get(path)
            self.assertEqual(response.status_code, 401, path)
            self.assertEqual(set(response.json()), {"detail"}, path)

    def test_no_actions_without_session(self):
        self.login(TestClient(app))  # a session elsewhere must not help this client
        with transaction() as db:
            before = db.execute("SELECT id, clock FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
        for path in POSTS:
            response = self.api.post(path, json={"run": before["id"], "clock": before["clock"], "room": "lab-a",
                                                 "occupants": 1, "decision": "approve"})
            self.assertEqual(response.status_code, 401, path)
        with transaction() as db:
            after = db.execute("SELECT id, clock FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
            self.assertEqual(tuple(before), tuple(after))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM overrides").fetchone()[0], 0)

    def test_forged_cookie_rejected(self):
        self.api.cookies.set(auth.COOKIE, "forged-token")
        self.assertEqual(self.api.get("/api/overview").status_code, 401)

    def test_docs_and_schema_hidden(self):
        for path in ("/docs", "/openapi.json", "/redoc"):
            response = self.api.get(path)
            self.assertNotIn("recommendations", response.text)


class Login(Base):
    def test_student_unknown_and_id_only_logins_fail(self):
        attempts = [
            {"campus_id": "BMSIT-STUDENT-01", "password": "WattWise-Demo-2026"},
            {"campus_id": "1BY23CS001", "password": "anything"},
            {"campus_id": "UNKNOWN", "password": ""},
            {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": ""},
            {"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "wrong-password"},
        ]
        for body in attempts:
            response = self.api.post("/api/auth/login", json=body)
            self.assertEqual(response.status_code, 401, body)
            self.assertNotIn(auth.COOKIE, response.cookies)
        self.assertEqual(self.api.get("/api/overview").status_code, 401)

    def test_admin_login_session_and_logout(self):
        data = self.login()
        self.assertEqual((data["name"], data["role"]), ("Ananya Rao", "Campus Facilities Administrator"))
        self.assertTrue(data["prototype"])
        self.assertEqual(self.api.get("/api/overview").status_code, 200)
        self.api.post("/api/auth/logout")
        self.assertEqual(self.api.get("/api/overview").status_code, 401)

    def test_controls_require_csrf_token(self):
        self.login()
        overview = self.api.get("/api/overview").json()
        del self.api.headers["X-CSRF-Token"]
        response = self.api.post("/api/simulation/advance", json={"run": overview["run"], "clock": overview["clock"]})
        self.assertEqual(response.status_code, 403)

    def test_session_expires(self):
        self.login()
        old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with transaction(True) as db:
            db.execute("UPDATE sessions SET last_seen=?", (old,))
        response = self.api.get("/api/overview")
        self.assertEqual(response.status_code, 401)
        self.assertIn("expired", response.json()["detail"])

    def test_repeated_failures_are_throttled(self):
        for _ in range(5):
            self.api.post("/api/auth/login", json={"campus_id": "BMSIT-DEMO-ADMIN-01", "password": "nope"})
        self.assertEqual(self.api.post("/api/auth/login", json=ADMIN).status_code, 429)


class Demonstrations(Base):
    def setUp(self):
        super().setUp()
        self.login()
        overview = self.api.get("/api/overview").json()
        self.clock = {"run": overview["run"], "clock": overview["clock"]}

    def advance(self, n=1):
        for _ in range(n):
            response = self.api.post("/api/simulation/advance", json=self.clock)
            self.assertEqual(response.status_code, 200, response.text)
            self.clock = response.json()

    def test_forecasting_demo(self):
        data = self.api.get("/api/forecasting?room=lab-a").json()
        self.assertEqual(data["horizon"]["intervals"], 96)
        self.assertEqual(len(data["per_room"]["lab-a"]), 96)
        self.assertEqual(len(data["series"]), 192)
        self.assertLess(data["evaluation"]["train_through"], data["evaluation"]["test_from"])
        self.assertLessEqual(data["evaluation"]["test_through"], data["issued"])
        groups = {g["group"] for g in data["contributions"]["groups"]}
        self.assertTrue({"Timetable", "Academic calendar", "Weather forecast", "Past load (same time last week)"} <= groups)
        self.assertGreater(next(r for r in data["rooms"] if r["id"] == "lab-a")["waste"]["kwh"], 0)
        self.assertGreater(data["per_room"]["lab-a"][0]["time"], data["issued"])

    def test_savings_demo(self):
        self.advance(2)
        opt = self.api.get("/api/optimization").json()
        rec = opt["pending"][0]
        self.assertEqual({p["action"]: p["kwh"] for p in rec["plans"]},
                         {"Keep running": 4.8, "Defer 15 min": 1.3, "Shut down now": 0.8})
        self.assertEqual(rec["estimated_kwh"], 4.0)
        self.assertTrue(all(c["passed"] for c in rec["revalidation_preview"]))
        protected = {c["room"]: c for c in opt["cases"]}
        self.assertFalse(any(p["feasible"] for p in protected["server-c"]["plans"][1:]))
        event = self.api.post(f"/api/recommendations/{rec['id']}/decision", json={"decision": "approve"}).json()
        self.assertEqual((event["outcome"], event["actor"]), ("executed", "BMSIT-DEMO-ADMIN-01"))
        overview = self.api.get("/api/overview").json()
        self.assertEqual((overview["estimated_kwh"], overview["saved_kwh"]), (4.0, 0))
        self.advance()
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"], 0.5)
        self.advance(7)
        history = self.api.get("/api/actions").json()[0]
        self.assertEqual((len(history["intervals"]), history["saved_kwh"]), (8, 4.0))
        self.assertTrue(all(i["recommendation"] == rec["id"] for i in history["intervals"]))

    def test_returning_occupant_blocks(self):
        self.api.post("/api/simulation/reset", json=self.clock).raise_for_status()
        self.clock = {k: self.api.get("/api/overview").json()[k] for k in ("run", "clock")}
        self.advance(2)
        rec = self.api.get("/api/optimization").json()["pending"][0]
        self.api.post("/api/simulation/occupancy", json={**self.clock, "room": "lab-a", "occupants": 1}).raise_for_status()
        event = self.api.post(f"/api/recommendations/{rec['id']}/decision", json={"decision": "approve"}).json()
        self.assertEqual(event["outcome"], "blocked")
        self.assertIn("occupant returned", event["reason"])

    def test_college_records_are_sourced(self):
        data = self.api.get("/api/college/timetable?department=CSE&section=A&weekday=3").json()
        self.assertTrue(data["rows"])
        for row in data["rows"]:
            self.assertTrue(row["source"].startswith("https://bmsit.ac.in/"))
            self.assertEqual(row["status"], "verified")
            self.assertTrue(row["academic_year"] and row["effective_from"])
        holiday = self.api.get("/api/college/timetable?on=2026-11-27").json()
        self.assertIn("Kanakadasa Jayanti", holiday["message"])
        empty = self.api.get("/api/college/calendar?year=2027&month=3").json()
        self.assertFalse(empty["verified"])
        self.assertIn("No verified", empty["message"])
        dec = self.api.get("/api/college/calendar?year=2026&month=12").json()
        self.assertTrue(any("Internal Assessment 2" in e for d in dec["days"] for e in d["events"]))

    def test_timetable_drives_occupancy(self):
        room = self.api.get("/api/rooms/cvr-411c").json()
        # Thursday 10 Dec 2026: sections E and F have verified lab periods in CVR 411C.
        self.assertTrue(room["classes"])
        self.assertTrue(all("CVR 411C" in c["rooms"] for c in room["classes"]))
        self.assertTrue(room["sessions"])


if __name__ == "__main__":
    unittest.main()
````

---

## FILE: tests/test_walkthrough.py

````python
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.storage import transaction


class Walkthrough(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, WATTWISE_DB=str(Path(tmp.name)/"demo.db")))
        self.api = self.enterContext(TestClient(app))
        login = self.api.post("/api/auth/login",json={"campus_id":"BMSIT-DEMO-ADMIN-01","password":"WattWise-Demo-2026"})
        self.assertEqual(login.status_code,200,login.text)
        self.api.headers["X-CSRF-Token"] = login.json()["csrf"]
        self.overview = self.api.get("/api/overview").json()
        self.clock = {key:self.overview[key] for key in ("run","clock")}

    def advance(self):
        response = self.api.post("/api/simulation/advance",json=self.clock)
        self.assertEqual(response.status_code,200,response.text)
        self.clock = response.json()

    def pending(self):
        self.advance()
        self.assertIsNone(self.api.get("/api/rooms/lab-a").json()["recommendation"])
        self.advance()
        return self.api.get("/api/rooms/lab-a").json()["recommendation"]

    def decide(self,rec,decision="approve"):
        return self.api.post("/api/recommendations/"+rec["id"]+"/decision",json={"decision":decision}).json()

    def test_replay_and_persistence(self):
        rec = self.pending()
        self.assertEqual([p["kwh"] for p in rec["plans"]],[0.8,1.3,4.8])
        self.assertEqual(rec["estimated_kwh"],4)
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _:self.decide(rec),range(2)))
        self.assertEqual(outcomes[0],outcomes[1])
        self.assertEqual(outcomes[0]["outcome"],"executed")
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"],0)
        devices = self.api.get("/api/rooms/lab-a").json()["equipment"]
        self.assertEqual([d["state"] for d in devices],["off","on"])
        old = dict(self.clock)
        self.advance()
        self.assertEqual(self.api.post("/api/simulation/advance",json=old).status_code,409)
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"],0.5)
        for _ in range(8):
            self.advance()
        with TestClient(app, cookies=self.api.cookies) as reopened:
            events = reopened.get("/api/actions").json()
        self.assertEqual(len(events),1)
        self.assertEqual(len(events[0]["intervals"]),8)
        self.assertEqual(events[0]["saved_kwh"],4)

    def test_occupancy_and_reset(self):
        rec = self.pending()
        response = self.api.post("/api/simulation/occupancy",json={**self.clock,"room":"lab-a","occupants":1})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.decide(rec)["outcome"],"blocked")
        self.advance()
        self.assertEqual(self.api.get("/api/overview").json()["saved_kwh"],0)
        self.api.post("/api/simulation/reset",json=self.clock).raise_for_status()
        fresh = self.api.get("/api/overview").json()
        self.assertNotEqual(fresh["run"],self.clock["run"])
        self.assertEqual(fresh["forecast"],self.overview["forecast"])
        self.assertEqual(fresh["demand_kw"],self.overview["demand_kw"])
        self.assertEqual(self.api.get("/api/actions").json(),[])
        self.assertEqual(self.api.get("/api/recommendations/"+rec["id"]).status_code,404)

    def test_rejection_and_protected_rooms(self):
        rec = self.pending()
        self.assertEqual(self.decide(rec,"reject")["outcome"],"rejected")
        self.advance()
        for key in ("lab-a","class-b","server-c"):
            room=self.api.get("/api/rooms/"+key).json()
            self.assertIsNone(room["recommendation"])
            self.assertTrue(all(d["state"] == "on" for d in room["equipment"]))
        self.assertEqual(self.api.get("/api/rooms/class-b").json()["status"],"After-hours occupancy")
        self.assertEqual(self.api.get("/api/rooms/server-c").json()["status"],"Protected")

    def test_expiry_and_missing_evidence(self):
        old = self.pending()
        self.advance()
        self.assertEqual(self.decide(old)["outcome"],"expired")
        rec = self.api.get("/api/rooms/lab-a").json()["recommendation"]
        with transaction(True) as db:
            db.execute("UPDATE readings SET kw=NULL, quality='missing' WHERE run=? AND room='lab-a' AND time=?",
                       (self.clock["run"],self.clock["clock"]))
        self.assertIsNone(self.api.get("/api/overview").json()["demand_kw"])
        self.assertEqual(self.decide(rec)["outcome"],"blocked")
        self.advance()
        self.assertIsNone(self.api.get("/api/rooms/lab-a").json()["recommendation"])

    def test_forecast(self):
        data = self.overview
        self.assertEqual(len(data["forecast"]),7)
        self.assertLess(data["evaluation"]["train_through"],data["evaluation"]["test_from"])
        for key, series in data["forecast"].items():
            self.assertEqual(len(series),96)
            self.assertEqual(len({p["time"] for p in series}),96)
            self.assertGreater(series[0]["time"],data["clock"])
            self.assertIn("baseline_mae_kw",data["evaluation"]["rooms"][key])
````
