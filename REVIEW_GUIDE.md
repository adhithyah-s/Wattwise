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
