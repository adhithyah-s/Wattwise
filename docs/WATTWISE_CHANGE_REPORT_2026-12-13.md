# WattWise change report and verification procedure

**13 December 2026 · Campus energy console · Local changes awaiting release**

The supplied [Vercel URL](https://wattwise-campus-console.vercel.app/) and repository identify this project as WattWise. The public site was used for the initial checks. The corrections are in the local working tree and rebuilt frontend. No commit, push or deployment was made. The live test account remains signed out with its synthetic records.

## 1. What needed attention

The most consequential defects were a blank calendar screen, a false empty-room recommendation, dismissed waste remaining in weekly reports, and a partial forecast presented as a campus total. The original suite passed 59 tests even with those defects. Browser checks and additional regression cases exposed them.

| Priority | Meaning in this report |
| --- | --- |
| High | A page stopped working, an action could be inappropriate, or a reported total could be materially misleading. |
| Medium | Setup could produce confusing or inconsistent data, or a user could have trouble completing a task. |
| Supporting | Documentation, terminology, maintenance or evidence for repeating the checks. |

These priorities are my assessment. They are not measurements of how often each problem occurs.

## 2. Procedure and controls

1. **Establish the baseline.** I checked the working tree, existing tests and deployed product. I preserved pre-existing edits. I ran the original Python suite using temporary data. All 59 tests passed.
2. **Use the public signup flow.** I registered `ww.qa.mxl8sbsv@example.com` under a fictional campus. I entered QA Lab with 30 seats and QA Hall with 40, a weekday 09:00–16:00 timetable, one closure on 25 December, and lights and fans in each room. I kept Asia/Kolkata, ₹8/kWh and 0.71 kg CO₂/kWh. I selected sensor mode and unchecked automatic creation of live room keys.
3. **Try invalid and valid inputs.** I tried an email mismatch, a blank room, duplicate room names, reversed class times, latitude 91, a missing longitude and a meter reading ending at 14:03. I then corrected the inputs. Several validations already worked. Duplicate names and the weather edit flow needed changes.
4. **Exercise the live account.** I fetched weather, entered two manual readings, marked the lab alert as non-waste, imported 288 historical rows in the editor, checked the forecast, signed out and signed back in to check persistence. I signed out again. I also used the public demo to view the dashboard and calendar without changing its simulation.
5. **Reproduce and correct defects locally.** I added regression cases, confirmed failures on the earlier logic, changed the affected code and repeated the checks against an isolated database. Local tests used controlled clocks and simulated sensor and weather inputs where real equipment or provider access was unnecessary.
6. **Rebuild and retest the interface.** I ran the Vite production build, opened the rebuilt app, repeated both account paths, tested the file chooser, changed screen widths, and ran the simulated approval workflow locally. I checked the final build references, CSV arithmetic and documentation links.

## 3. High-priority changes

### A. Academic calendar stopped rendering

**Before.** After a year had loaded on Vercel, selecting Month left a blank screen. Locally I also reproduced the opposite direction. The browser reported an attempt to call `map` on an undefined value.

**Cause and change.** The month response contains days and the year response contains months. The old screen could render the previous response while the next request was pending. I gave each calendar request its own loading state and used the shape of the returned data to select the view. I added accessible names to the year navigation controls.

**Retest.** Month → Year → Month worked locally. I checked all twelve months in 2026, the no-data message for 2027 and the December–January boundary in both directions. The calendar remained usable after repeated transitions.

[Calendar implementation](../frontend/src/pages/Calendar.jsx)

### B. A newer meter value could override evidence that a room was occupied

**Before.** A counter reporting four people at 18:05 could be ignored when a meter reported power at 18:15. The timetable could then imply an empty room. Conversely, an expired count could still appear in the current room summary.

**Cause and change.** Counts and meters arrive independently. I made the current count depend on its own 30-minute freshness window, retained the actual time of a manually entered count and kept the completed meter interval separate. Weekly calculations now consider earlier count-only events. A room without a timetable no longer gets an invented zero-person estimate. The alert logic also checks whether a class has started since the measured interval.

**Retest.** With four people followed by a 2.2 kW reading ten minutes later, the room showed “In use” and produced no waste flag. With a one-hour-old count in sensor mode, the current count was unknown and the historical signal remained available. A 09:02 check after a 09:00 class start produced no switch-off suggestion.

[Measurement merging](../backend/app/live.py) · [Room and waste logic](../backend/app/accounts.py)

### C. Dismissed waste and overlapping savings

**Before.** A lab using 2.3 kW against a 0.3 kW idle level produced 0.5 kWh of excess over 15 minutes. Marking it “Not waste” cleared the open-alert counter but left ₹4 and 0.5 kWh in the weekly total. The room still said “Wasting power.” Two successive switch-offs could also claim the same later reading.

**Change.** I linked each decision to the exact room and meter interval. A dismissal removes that interval from weekly waste while preserving its energy consumption and decision history. The dashboard shows the reviewed status. A repeat decision for that interval is rejected. For switch-offs, a later switch-off ends the previous measurement window. Expired windows without readings are identified separately. Account deletion now also includes that account’s action history.

**Storage impact.** The application adds an interval-end field to older action tables when a new decision is recorded. Older records without that field are matched to the latest eligible prior reading within 30 minutes. That historical match is inferred. It cannot recover an exact association when the original reading is missing.

**Retest.** In the single-interval browser case, weekly waste fell to 0 kWh and ₹0. The duplicate-decision test returned 409. A later interval could be flagged independently. In the two-switch-off test, two intervals were counted once each for 0.5 kWh total. Legacy production history was not migrated or inspected.

[Decision and savings code](../backend/app/accounts.py) · [Dashboard and action views](../frontend/src/pages/Workspace.jsx)

### D. Forecast totals and coverage

**Before.** Only QA Lab had enough history. The chart said “all rooms,” QA Hall showed 0 kWh and ₹0, and a weekly comparison appeared in the legend without a usable series. The single forecast row showed ₹67.75 while the headline showed ₹67.74.

**Change.** The summary now uses the underlying energy values for its cost calculation. Missing forecasts display dashes. The header identifies coverage. A weekly fallback needs 96 matching quarter-hours, and comparison points require the same represented rooms. The chart uses the campus timezone. It explains that the 24-hour period starts after the latest meter reading and warns when that period has ended.

**Retest.** With the same live-style sample recreated locally, the lab showed 8.47 kWh and both costs showed ₹67.75. The page stated that 1 of 2 rooms was covered. The hall showed no estimate. A lone matching reading from last week did not generate a daily forecast.

**Interpretation.** These checks establish coverage and arithmetic. They do not measure real-campus prediction accuracy. I did not retrain the product on real campus data or add weather to the analyst model.

[Forecast aggregation](../backend/app/accounts.py) · [Analyst forecast](../frontend/src/pages/Workspace.jsx) · [Chart labels](../frontend/src/components/charts.jsx)

### E. Hosted read conflicts

**Before.** The live demo displayed “The simulation changed in another window” twice while I was viewing the calendar. That was a separate failure from the blank calendar screen.

**Change.** I incorporated existing project changes from the tracked remote branch. Routine reads avoid rewriting a fresh session. Idle-time updates are limited to about once a minute. A conflict during session housekeeping or weather caching can fall back without interrupting ordinary page use. Actual conflicting data edits still require resolution. I also grouped workspace reads and guarded against older browser responses overwriting newer data.

**Retest.** Three local tests passed for unchanged fresh sessions, normal idle refresh and a simulated write conflict. The production cause was not proven from server logs. Concurrent Vercel traffic still needs a post-release check.

[Session handling](../backend/app/auth.py) · [Weather cache](../backend/app/live.py) · [Conflict tests](../tests/test_hosted_concurrency.py)

## 4. Setup, API and interface changes

| Area | What I changed and why | Result and evidence |
| --- | --- | --- |
| Weather | A changed location could leave the previous temperature visible. The form now asks users to fetch the changed coordinates or clear them, blocks submission during lookup and includes the chosen weather source in Review. | The live lookup already worked at 12.97, 77.59. It returned 18.2 °C and overcast conditions at the displayed time. Locally I checked zero coordinates, clearing, manual 26 °C and an API outage response. |
| Occupancy | I explained room-key creation, periodic sensor updates and manual overrides. I kept the connection panel open while a generated key is displayed. | Sensor mode initially showed unknown counts. Manual and CSV paths worked. Local API tests supplied device readings. No production keys or physical sensors were used. |
| Signup | I added duplicate-name checks, duplicate uploaded room-ID checks and ID length validation. Partial key creation now preserves the successful account result with instructions to finish setup. | The local wizard rejected “QA Lab” and “qa lab” together. A repeated signup showed the existing-account message. The key-generation interruption path was reviewed in code without inducing a live outage. |
| CSV and schedule | Future meter times, zero capacities, oversized room IDs and timezone-bearing class times can distort calculations or block later edits. I added validation and clarified that importing replaces the previous CSV. | Automated tests covered future readings and zero capacity. I uploaded the sample files using the local file chooser. The live editor already rejected off-grid readings. |
| Public claims | The landing page confused demo simulations, analyst forecasts and current weather. I corrected explanatory text, clarified that tariff and emissions defaults are examples and marked activities with no stated venue accordingly. | The analyst model uses schedules, calendar and historical demand. The demo uses simulated weather inputs in its forecast. Open-Meteo supplies current conditions separately. |
| Mobile | I adjusted the public header and title, allowed long review text to wrap, constrained the demo selector and placed wide evaluation tables inside scrolling containers. | At 320 pixels the review page previously occupied 347 pixels for 305 usable pixels. After the fix both measured 305. The landing page fit at 320, 360, 390, 520, 768 and 1280 pixels. |
| Demo history | The action history used a fixed eight-interval denominator. I incorporated the project’s calculation based on the actual recommendation horizon and added full dates at both ends of the forecast. | The demo showed 4.0 kWh estimated, 0.5 kWh measured after one step and 1 of 8 intervals for the two-hour example. |
| Maintenance | I closed configuration file handles properly, updated the README, rebuilt the frontend and added reusable test files. | The final build succeeded. All referenced assets were present. The Python test client still emitted a dependency deprecation warning. |

### Exactly what the APIs require

- **Weather** — The browser’s preview request is `GET /api/account/weather?latitude=12.97&longitude=77.59`. The analyst supplies only coordinates. The backend adds the requested weather fields and time format when it calls Open-Meteo. The saved-location refresh also selects hourly temperatures. An operator can configure a provider key on the server. No personal weather key is requested from the analyst. The hosted refresh uses a 15-minute success cache and depends on app activity.
- **Occupancy** — A connected counter sends readings to `POST /api/campus/readings` using a WattWise-issued key for that room in the `X-Device-Key` header. Counts can be submitted separately from power. An unchanged count needs refreshing at least every 30 minutes to remain current. The alternatives are timetable estimates, manual counts and CSV imports. Signup does not require an external occupancy provider.

[Weather form](../frontend/src/pages/OutdoorWeather.jsx) · [Signup wizard](../frontend/src/pages/SetupWizard.jsx) · [Editor](../frontend/src/pages/Accounts.jsx) · [Device connection panel](../frontend/src/pages/DeviceConnections.jsx)

## 5. How to reproduce the numerical checks

1. Use [rooms.csv](../examples/analyst-qa/rooms.csv) in the Rooms step. Keep the default weekday schedule and choose CSV occupancy.
2. Upload [readings.csv](../examples/analyst-qa/readings.csv). The file covers 10–12 December 2026 and deliberately gives the lab 288 intervals and the hall none. Keep the tariff at ₹8 and the emissions factor at 0.71.
3. Check the dashboard before entering any other readings. Historical values should be marked stale once the freshness window has passed.
4. To reproduce the live-style consumption total, enter 2.3 kW with zero people for the lab and 1.2 kW with 12 people for the hall, using the same completed quarter-hour outside class. Review the lab flag and dismiss it. Recorded consumption must remain unchanged.
5. Check forecast coverage and agreement between the headline and the only covered room. The numerical forecast can change with the latest timestamp. The saved CSV alone and the CSV plus manual readings have different forecast start times.

| Quantity | Calculation | Expected result |
| --- | --- | --- |
| CSV energy | (56 × 2.4 + 232 × 0.3) × 0.25 | 51 kWh |
| CSV cost | 51 × ₹8 | ₹408 |
| CSV emissions | 51 × 0.71 | 36.21 kg CO₂ |
| Extra energy from two manual readings | (2.3 + 1.2) × 0.25 | 0.875 kWh |
| Total with manual readings | 51.875 × ₹8 | ₹415 |
| Lab excess before dismissal | (2.3 − 0.3) × 0.25 | 0.5 kWh, worth ₹4 |
| Lab excess counted after dismissal | Exclude that reviewed interval only | 0 kWh for this case |

## 6. Automated verification and release status

| Stage | Result |
| --- | --- |
| Original suite | 59 passed |
| Eight new guided-setup and reporting tests plus one new weather test | 68 passed in the expanded suite |
| Three existing hosted-concurrency tests incorporated from the tracked branch | **71 passed in 66.169 seconds** |
| Vite production build and local browser retest | Passed for the flows described above |

The count is the number of tests run. Several cases reuse the same setup through inheritance. It is not a percentage of all possible website behaviors.

From the project root, the test command was `.\.venv\Scripts\python.exe -m unittest discover -s tests -q`. The production build used `npm.cmd --prefix frontend run build` with a temporary output directory so the earlier local assets could be preserved. I copied the current build into the served directory and verified the files referenced by [index.html](../frontend/dist/index.html).

[Guided setup tests](../tests/test_guided_setup.py) · [Weather and device tests](../tests/test_live_campus.py) · [Original QA notes](CAMPUS_QA_2026-12-13.md)

**Scope of the edits.** The checkout already contained changes to hosting, deployment preparation, branding, frontend startup, styling and generated assets. I preserved them. I integrated selected changes from the tracked branch for session and weather conflicts and the action-history interval count. I did not merge the branch. At report time local main was ea9967d and the tracked origin/main was 11233aa, three commits ahead.

**Remaining checks.** Reconcile the other remote changes with the working tree before release. After deployment, repeat the calendar switches, parallel page loads, signup, weather refresh, CSV import, dismissal and forecast comparison on Vercel. Physical sensor behavior, browser location permission, a complete automatic refresh cycle and production load were not verified. The December assessment dates and last teaching day matched the [published tentative calendar](https://bmsit.ac.in/admin/photo/announcement/197.pdf). The [college timetable index](https://bmsit.ac.in/timetables.php) was reachable. The scans could not be independently checked row by row.
