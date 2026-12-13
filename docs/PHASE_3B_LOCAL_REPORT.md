# WattWise Phase 3B local implementation report

13 December 2026 · Follow-up to [Phase 3A](PHASE_3A_LOCAL_REPORT.md)

**Decision.** Keep the current operational forecast and SQLite application. Local testing now covers prospective forecast collection, campus sharing, paired savings analysis, setup measurement, scan quality and full-schema recovery. Production cutover, institutional single sign-on, real-world measurements and human review remain open.

[Open the new local preview](http://127.0.0.1:8767/). This instance uses a fresh local database with weather network calls disabled. The previous servers on ports 8765 and 8766 were left running. No account data was moved into the preview. New functions are available through the backend and local tools. The existing console has no new controls.

## 1. Forecast reliability and weather

The [trial service](../backend/app/prospective.py) records 28 consecutive campus dates for an enrolled room. Enrollment begins the following local midnight. The model uses measurements through the issue time, the weekly comparison, a median peak estimate when there are enough comparable days, and archived forecast temperatures when available. The service stores the rules and candidate outputs with the trial. Training happens outside the database write lock.

- A forecast must be stored before the first 15-minute interval ends. The exact capture time is recorded. It may be a few minutes after midnight, so the first interval can have less than a full quarter hour of lead time.
- The worker retries missing inputs only during that window. It records missed issues and nonstandard local days. No retrospective forecasts fill gaps.
- Settlement is one hour after the forecast day ends. Only device power readings received by that cutoff count. Manual readings and late arrivals cannot fill missing target slots. Once stored, the outcome is frozen.
- Changing the campus revision ends remaining trial days. Stopping a trial preserves prior observations. Account deletion clears its trial data. Keep the local app running through the trial, with an independent live meter source. No real campus was enrolled in this work.

| Local analyst operation | Request |
| --- | --- |
| Start after password confirmation | `POST /api/impact/trials` with `{"room":"R001"}` |
| List this account's trials | `GET /api/impact/trials` |
| Inspect predictions, outcomes, exclusions and scores | `GET /api/impact/trials/{id}` |
| Stop future work and retain trial history | `DELETE /api/impact/trials/{id}` |

A complete synthetic run scored 28 days and 2,688 quarter-hour outcomes. A separate run whose archived forecasts ended one hour too early got zero eligible weather days and retained all 28 peak comparisons. This confirms the coverage check. Neither run supplies evidence about a real campus.

| Synthetic comparison | Current | Candidate | Decision |
| --- | ---: | ---: | --- |
| Peak timing error | 86.79 min | 7.50 min | Timing improved on this generated pattern |
| Peak magnitude error | 0.128 kW | 0.259 kW | Median candidate failed magnitude target |
| Mean absolute load error | 0.179 kW | 0.183 kW | Weather candidate failed improvement target |

Peak eligibility requires all 28 paired days, at least 30% lower timing error and 10% lower magnitude error, and more hits within 15 minutes than both comparators. Weather eligibility requires all 28 pairs, at least 3% lower mean absolute load error and at most 2% worse peak error. Automatic promotion is disabled even if thresholds pass.

## 2. Multi-campus access and identity

The [membership service](../backend/app/memberships.py) uses existing analyst logins. A recipient creates a local public reference with `POST /api/impact/memberships/identity`. An owner who has recently confirmed their password can grant access with `POST /api/impact/memberships` and a body containing `public_id` and `role`. The parties must confirm the intended recipient separately. The reference does not establish university affiliation.

- `summary` returns aggregate figures only. `report` returns a detailed read-only report, including rooms, rates and recorded decisions. Neither role can modify another campus.
- `GET /api/impact/memberships` lists incoming and outgoing memberships. `GET /api/impact/memberships/{id}/report` selects one campus per request. Switching campuses leaves the viewer's own workspace unchanged.
- `DELETE /api/impact/memberships/{id}` revokes access. The service rechecks access after calculating a report. Deletion of either account removes the grant. No automatic sharing was enabled. Previously downloaded files remain with their recipients.
- State-changing requests use the existing request token. Membership and trial endpoints are restricted to local mode. An institutional tenant, verified identity-provider configuration and an approved role map are still needed for actual single sign-on.

## 3. Data transfer and recovery

The [PostgreSQL rehearsal](../scripts/rehearse_postgres.py) now also exercises the [full-schema return path](../scripts/storage_roundtrip.py). A disposable PostgreSQL 18.3 cluster ran on loopback and was shut down afterward.

| Test | Observed result |
| --- | --- |
| Normalized reporting transfer | Two campuses, 20 rooms, 7,674 intervals, four rate periods and four decisions. Replay, rollback, scoped reads, totals and restored reading checksum passed. |
| Complete local table inventory | 33 tables with 39 synthetic rows in a separate typed copy. The fixture includes nulls, zeroes, Unicode, binary report data and inert identity placeholders. |
| Concurrent revision change | One of eight competing writes committed. Seven stale writes affected no rows. An interrupted subsequent transaction preserved the prior state. |
| Recovery | PostgreSQL restore took 790.9 ms. Recovery through SQLite reconstruction, record comparison, integrity checking and application report verification took 1,117.6 ms total. |
| Recovered report | Snapshot `8a2dfb188cc9bd3cd55e5b96` matched the source. The shared demo-history view and campus membership join were also checked. |

These timings describe a small synthetic fixture. The typed copy preserves data and key mappings for recovery. It does not implement all SQLite triggers, authorization policies or application operations natively on PostgreSQL. The running application was not migrated. A full adapter, operational load test, approved retention rules and an actual cutover exercise remain open.

## 4. Independent savings review

[Paired pilot scoring](../scripts/score_pilot.py) starts with the existing meter reconciliation. It compares each switched room's load change against an untreated room at the same times. Both must be empty and outside class with recorded intervention status. It blocks missing evidence, self-comparisons, reusing the same control interval and incomplete windows.

Run `python -m scripts.score_pilot report.json meter.csv pairs.csv` from the project root. Use a full impact JSON, interval CSV columns `room,interval_end,kw,occupants,scheduled,intervention` and pair CSV columns `room,decision_time,control`. Times need offsets. Use 0 or 1 for scheduled and intervention flags and include the baseline. For a real pilot, choose comparison rooms before the event and independently verify the operator log, meter source, baseline comparability and parallel trends.

In one synthetic case the switched room dropped 6 kWh while the comparison room dropped 3 kWh. The adjusted estimate was 3 kWh. A larger decline in the comparison room reversed the estimate to −3 kWh. The tool always leaves verification to a reviewer. No real savings or financial payback is claimed.

## 5. Timetable and operator study

Windows OCR read three two-page synthetic raster PDFs. Before the change, 64 of 150 rows matched exactly, including zero in one layout because all end times were lost. The [importer](../scripts/import_timetable.py) now compares two image widths and chooses a complete row set based on valid fields. It flags differences for review. The second run recovered every time field and matched 40 of 50 rows in each layout.

**80% exact precision and recall fall below the 95% precision and 90% recall goals.** All 30 remaining errors were ambiguous room identifiers. Export remained blocked for those rows. Each had the correct room among the suggestions. These are development fixtures. Fresh independently transcribed scans are needed to assess generalization. The 6,154 text PDF rows in Phase 3A measured a different task.

[Study scoring](../scripts/score_study.py) accepts a reference timetable CSV with `--pdf` to measure precision and recall. It refuses already transcribed known scans. For the productivity study use the [blank timing sheet](../output/phase3-study/timings.csv) with [20 rooms](../output/phase3-study/rooms.csv), [timetable](../output/phase3-study/timetable.csv), [equipment](../output/phase3-study/equipment.csv) and [3,837 readings](../output/phase3-study/readings.csv).

Five first-time operators should each attempt both workflows in the order shown. Use the same start and finish criteria, record actual elapsed seconds, completion as 0 or 1, corrections and help requests. Run `python -m scripts.score_study output/phase3-study/timings.csv` after the observations. The scorer requires four paired completions, four independent revised completions and a 30% median improvement. The timing sheet is deliberately blank. Physical phone checks, assistive-technology review and human productivity results are still pending.

## 6. Final checks and remaining limits

- **212 Python tests passed in 140.944 seconds.** The new [trial and membership tests](../tests/test_phase3b.py) and [field checks](../tests/test_field_checks.py) added 17 cases. No new packages were installed. Starlette still emits the existing test-client deprecation warning.
- The Node companion checks passed. Vite rebuilt 46 modules in a temporary directory. The distribution matched byte for byte. The source, public and distribution fingerprint matched the pre-work value.
- The new preview returned HTTP 200 at the root. The two new endpoint groups returned 401 before sign-in. No trial, campus membership, external connection or production data change was initiated on the user's behalf.
- Local read-only Git checks found nothing staged. The whitespace check passed with existing line-ending warnings. Earlier local work is still present. No push, deployment or live database migration occurred.

**Next decision.** Prioritize the independent meter and weather pilot, using rooms with reliable device records. Keep manual timetable review and the current operational model in place. Treat the five-person study, new scans, institutional identity integration, physical accessibility checks and the production database adapter as outstanding until each has direct evidence.
