# WattWise Phase 1 implementation and test report

13 December 2026 · Local working copy based on v3.0 at `d35b304`

**Result** — All 111 automated tests passed, including 28 new regression tests. The local frontend build passed. Two browser sessions verified the demo and analyst workflows using temporary databases. The existing CSS and icon match the original files byte for byte.

All changes remain in this working folder. Nothing was staged, committed, pushed, deployed or posted to the live site during implementation. The tests used disposable data. Both local test servers were stopped and their temporary databases removed. The existing application database was left untouched.

## What changed and why

| Area | Problem addressed | Local behavior and evidence |
| --- | --- | --- |
| 1. Plan execution | Approval could apply a different action from the one the planner selected. | Immediate shutdown, a 15-minute delay and keep-running each follow their own path. Deferred approvals retain their approval and due times. The server rechecks occupancy, meter evidence, equipment permission and remaining time before execution. A returning occupant or missing evidence blocks the switch. A keep-running or zero-benefit plan generates no new shutdown request. |
| 2. Savings | Partial readings, overlapping decisions and increases in consumption could inflate the total. | Each complete 15-minute follow-up contributes (pre-action kW − observed kW) × 0.25. The window ends at the next class, another switch-off in the room or four hours, whichever comes first. Missing intervals are reported and omitted. The demo compares its simulated reference schedule and metered use only after execution. |
| 3. Rejected data | Rejected fields and identifiers could survive in quarantine and reach the quality report. | New rejections retain a recognized room, source, time, row number and safe reason. The raw column stays empty. Legacy payloads are hidden from the report and redacted at the next initialization or applicable write. |
| 4. Analyst decisions | A stale page could record a decision against newer evidence. | The server checks the original interval, evidence revision and allowed equipment inside the write transaction. It rejects duplicate decisions and changes to occupancy, inventory, meter power or setup. Rooms with no eligible devices allow review and dismissal only. |
| 5. Timetable and search | A closed date could still show recurring classes. Room filters also matched substrings. | Christmas 2026, Sunday and an uncovered date returned zero entries. A regular Monday returned 86. Clearing filters restored 445. Room filters use exact room identifiers, and text searches accept spacing and hyphen variants. |
| 6. Forecast caching | A replacement profile could keep the same total, row count and latest timestamp, causing reuse of an old forecast. | Each room’s cache key includes its timestamped power series and schedule. With equal totals and different profiles, only the changed room was retrained. Its predictions matched a fresh model. |
| 7. Forecast coverage | Sparse history could count as two days, or a partial week could be added to a full-day total. | LightGBM requires 192 consecutive quarter hours through the campus issue time. The weekly fallback needs all 96 matching targets. A mixed fixture produced 72 kWh with both rooms covered and 24 kWh when a single weekly slot was removed from the second room. |
| 8. Decision status | Rejected rooms could look pending and a quiet approval queue could obscure a room still being monitored. | The dashboard, room view and optimization page distinguish monitoring, deferral, rejection and other decisions. The browser retained the rejection after the next interval. |
| 9. Estimates and observed results | Potential savings could look like realized savings, and reconstructed historical estimates could look like previously issued forecasts. | Existing labels distinguish the initial estimate, simulated measurements and analyst net estimates. A dash appears until a full follow-up reading exists. The dashboard and forecast page explain the reconstructed portion of the chart. |
| 10. Regression coverage | The previous suite did not exercise these cases together. | [28 regression tests](../tests/test_phase1.py) cover these cases. The [guided setup tests](../tests/test_guided_setup.py) also submit the evidence required by the revised action endpoint. |

## Verification

| Check | Result |
| --- | --- |
| Automated suite | 111 passed in 95.269 seconds on the final run. The existing 83 tests also passed in the initial run. |
| Independent savings calculation | 4,800 generated windows with different start offsets and lengths matched a separate interval-by-interval calculation. The check covered 26,224 readings and 7,451 missing intervals. |
| Batch ingestion and replay | Of 5,000 synthetic rows, 2,500 were accepted and 2,500 were quarantined. Replaying the batch inserted zero new measurements and identified 2,500 duplicates. The rejected test identifier was absent from both the SQL dump and the quality report. |
| Demo browser checks | Christmas showed 0 entries. A search for “CN-lab” with surrounding spaces returned 21. The sample batch displayed four valid readings and three safe rejection reasons. The 4.0 kWh proposal showed 0.5 kWh measured after one of eight intervals. A separate rejection remained visible after advancing the clock. |
| Analyst browser checks | Verified a permitted switch-off, a disabled control for a room with no eligible equipment, dismissal, an empty measurement state, sparse history and a forecast covering one of two rooms. Two open tabs tried opposite decisions on one interval. The second tab showed a conflict and refreshed to the first decision. |
| Frontend and files | Vite built 46 modules. All three referenced assets exist. The compiled JavaScript filename and index changed. The CSS and icon are byte-identical to the original version. No layout, navigation or styling changes were made. |

The 4,800-window sweep and batch replay were additional local checks outside the 111-test count. The delayed and keep-running cases used controlled planner inputs to make those choices win. The browser checks used the ordinary demo scenario and a synthetic analyst fixture.

## Compatibility and limits

- **Action API.** Clients posting to `/api/account/actions` must send `interval_end` from the flag’s `interval_end_utc` and the current `reading_revision`. A switch-off also requires the complete suggested equipment list. Missing evidence returns HTTP 422. A stale or duplicate decision returns HTTP 409. The rebuilt browser client handles this contract and refreshes after a conflict.
- **Database upgrade.** The next startup using the updated local code creates the deferred-action table if needed and permanently removes raw legacy rejection details from the active quarantine table. Previously stored backups and exports are outside that cleanup. The equivalent hosted code would run on a write only after a future deployment. No hosted migration was run.
- **Related validation.** Manual, sensor and CSV counts above room capacity are rejected. Account deletion also clears that account’s recovery record, linked session confirmations, login attempts and local forecast cache. The implementation retained the pre-existing local changes to planner tie-breaking and deferred-action storage.
- **Model and savings scope.** Forecasts use LightGBM. The decision engine compares costs, and explanations are generated from recorded evidence using templates. No LLM was added. Meter comparisons can reflect unrelated changes in demand, so analyst savings remain estimates. Analyst actions record a human decision and do not operate physical devices.
- **Test boundaries.** These results cover local code and synthetic fixtures. They do not establish production capacity, real-device performance, live forecast accuracy or realized financial savings. Live hosting, third-party weather and physical equipment were outside the verification run. The test runner reported a non-blocking Starlette warning about its HTTP test client dependency.

The local implementation is ready for review. GitHub and the public deployment remain unchanged.
