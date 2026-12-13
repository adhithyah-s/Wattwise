# WattWise Phase 3C local implementation and test report

13 December 2026 · Follow-up to [Phase 3B](PHASE_3B_LOCAL_REPORT.md) · [Integration and verification guide](PHASE_3C_INTEGRATIONS.md)

**Decision** — Keep the current operational forecast, SQLite database and local login active. The optional integrations passed local checks. Phase 3 is still open for campus validation and production approval. The project UI and deployed website were left unchanged.

| Workstream | Completed locally | Pending evidence or decision |
| --- | --- | --- |
| Campus data | Added and ran a read-only check for historical meter and weather coverage. | One sample available out of 2,688 expected. No archived forecast issues. A prospective campus trial is still needed. |
| Institutional sign-in | Added optional OpenID Connect for explicitly linked analyst accounts. Verified the flow with locally signed test responses. | University registration, real-browser testing, approved role mapping and account lifecycle policy. |
| PostgreSQL | Ran the existing application against a new versioned PostgreSQL schema on a disposable server. Tested backup and recovery. | Real data migration, representative load and operational approval. No live connection or cutover. |
| Scanned timetable import | 937 of 960 held-out synthetic rows matched exactly with the room inventory. Precision and recall both reached 97.60%. | 23 incorrect rows. Six documents fell below 95% precision individually. Real scan accuracy remains unmeasured. |
| Forecasting | Repeated the 64-day historical evaluation and 28-day simulated trial. The experimental models missed acceptance criteria. | Independent campus evidence before any proposed model change. |

## 1. Campus meter and weather validation

The [coverage service](../backend/app/field_validation.py) checks the most recent 28 settled campus dates. A room normally needs 96 readings per day, one every 15 minutes. For each date, the service checks the meter timestamp, receipt time, historical readings, previous-week comparison, weather archive and time at which the forecast could first have been known. The response lists individual gaps and late arrivals. It never fills missing device data with manual entries.

I opened the existing local SQLite file read-only and checked the one room with a device sample, using 13 December 2026 at noon in India as the reference time. Its location was configured. I found one device power sample in the window and no archive of previously captured forecast issues. The sample's physical origin is unverified. **Zero complete meter days, zero complete weather days and zero paired days** were available. Current weather cache entries cannot establish what was predicted in the past. The two earlier preview databases also had no device readings.

The [repeatable local trial](../scripts/check_room_trial.py) used eight days of simulated device history, a separate warm-up day, 937 synthetic hourly forecast captures and 28 scored dates. All 2,688 outcomes were scored. Removing one input from the temporary database reduced input coverage to 27 dates. The issued forecasts and frozen scores were unchanged. [Full synthetic results](evaluation/phase3/synthetic_room_trial.json).

The next field step is to verify an actual room's meter, clock, timezone, forecast location and regular collection. Accumulate history, then start a prospective trial before the evaluation period. Keep the forecast worker running each midnight through the last settlement. Review exclusions independently. No real account was enrolled or changed.

## 2. Institutional single sign-on

Single sign-on lets an analyst use the institution's sign-in service to reach an existing WattWise account. The [new backend](../backend/app/oidc.py) uses OpenID Connect, a standard way for an identity provider to confirm who signed in. It requires an approved mapping between an institutional subject identifier and a local analyst directory reference. A matching email or an administrator role claim cannot grant access by itself.

The start route creates a five-minute, one-use request tied to the initiating browser. The callback verifies the signed response against the configured provider and issues the existing app session. The app checks the approved link again on subsequent requests. Local password confirmation still applies to sensitive changes. The optional entry route does not add any controls to the console.

[Identity tests](../tests/test_institutional.py) covered successful sign-in, removal of a link, expired requests, a different browser, duplicate callbacks, a changed configuration, mismatched issuer or audience, incorrect signatures, ambiguous signing keys and an unapproved identity. The provider responses and signing keys were synthetic. No university tenant, real account or external identity service was contacted.

Before use, campus IT must supply the approved issuer and endpoints, register the exact HTTPS callback and approve the identity-to-account mapping. Verify a real browser round trip, permission changes, deprovisioning, local password policy and sign-out with the institution. The implementation currently supports a single issuer and analyst role.

## 3. PostgreSQL application integration

The previous phase tested a typed copy. In this phase the existing app handled requests directly through the [new adapter](../backend/app/postgres.py) on PostgreSQL 18.3. The [versioned schema](../scripts/phase3_runtime_v1.sql) includes PostgreSQL triggers for report invalidation, trial changes and cleanup. SQLite remains the default. A configured PostgreSQL failure cannot silently switch writes to a second database.

| Local check | Result |
| --- | --- |
| Runtime role | The application role could use the schema and could not create schema objects. |
| Concurrent room intake | Eight submitting threads stored 2,688 synthetic samples in 3.226 seconds in this run. All rows and report-version increments matched. |
| Simultaneous changes | One of eight writes against the same account revision committed. The others found a stale revision. An interrupted transaction rolled back. |
| Application operations | Registration, institutional session creation with a simulated exchange, membership grant and revocation, room devices, manual readings, reports, job refresh, trial cancellation on setup change, deletion and the administrator demo passed. |
| Native database copy | All 35 table layouts and 41 synthetic rows matched, including two identity tables, Unicode, binary payloads and null values. |
| Recovery | The restored database reproduced the SQLite report identifier `8a2dfb188cc9bd3cd55e5b96`. Reopening the application pool also preserved committed state. |
| Earlier reporting migration | Repeated the separate reporting rehearsal with two campuses, 20 rooms, 7,674 intervals, four tariff periods and four decisions. Replay, rollback, scoped reads, matching totals and recovery passed. |

**Defect found and corrected.** The first transfer into the native schema produced a different report version counter. Some source records predated SQLite's tracking triggers. PostgreSQL counted them during bulk loading. The synthetic transfer now restores the source counters after the other writes and compares all rows before accepting the copy. The rerun and restore both passed. [Runtime test](../scripts/check_runtime_postgres.py) · [Reporting rehearsal](../scripts/rehearse_postgres.py).

The pool permits six connections per process. Writers currently take turns under a transaction lock to preserve existing app behavior. The eight-thread measurement is a local smoke test. Production throughput, network latency, sustained workload, permissions, backup retention and tenant isolation still need an operational review. The working SQLite file predates the full test schema. Its older records need a separate migration plan and reconciliation. No real database was migrated.

## 4. OCR accuracy

**OCR means optical character recognition.** A scanned timetable is a picture of words and numbers. OCR turns those pixels into editable text. WattWise then groups words into rows, identifies days and times, and checks the proposed locations against a separately supplied list of rooms. For example, a printed zero may look like the letter O.

The [importer](../scripts/import_timetable.py) now compares several image sizes, handles split headings, recognizes more clock formats and uses the printed row's position to compare readings. It keeps evidence of proposed changes. A unique room match can resolve spacing and capitalization. Character substitutions require additional recognized room codes from the same family. Ambiguous rooms still need correction or exclusion. Warnings and review decisions must be addressed before export. [Reviewer instructions](TIMETABLE_IMPORT.md).

**Precision** is the share of extracted rows that match the reference exactly. **Recall** is the share of reference rows recovered exactly. The comparison includes every normalized timetable field, with duplicate rows counted. On the held-out batch the parser returned 960 rows for 960 expected, so both measures have the same denominator.

| Dataset | Exact before room matching | Exact with room matching | Final precision and recall |
| --- | ---: | ---: | ---: |
| Earlier three development PDFs | 120 / 150 | 150 / 150 | 100.00% |
| Further development, 24 generated PDFs | 551 / 720 | 703 / 720 | 97.64% |
| Final held-out content, 32 generated PDFs | 749 / 960 | 937 / 960 | **97.60%** |

The first broader development run found only 93 exact rows out of 240. Two additional batches initially reached 455 of 480 combined. These samples were used to refine the parser and are excluded from the final held-out score. The final batch contains four previously unused seeds and 32 distinct PDF hashes. It reuses the eight layout families used during development. Each page contains 30 classes. The fixed inventory contains 400 possible IDs. The before-matching score includes parsing and clock normalization.

- The final batch passed the 95% precision and 90% recall thresholds in aggregate. Before room matching it reached 78.02%. **Providing an accurate room list matters.**
- Of 32 documents, 21 were perfect and 26 reached 95% precision. The weakest document matched 26 of 30 rows. The 110 dpi Helvetica family scored 110 of 120, and 150 dpi Courier Bold scored 113 of 120.
- These are computer-generated, raster-only schedule lists with known answers. The sample does not establish accuracy on real campus scans, photographs, handwritten notes or arbitrary timetable grids. The two existing transcribed campus scans were excluded.
- Collect previously unseen scans with an independent reference and room list. Report accuracy by layout, including rejected documents. Keep manual review active.

[Per-document scores and hashes](evaluation/phase3/scan_results.csv) · [Benchmark generator and scorer](../scripts/scan_benchmark.py) · [Independent reference scorer](../scripts/score_study.py)

## 5. Forecast decision

The [historical meter check](evaluation/phase3/peak_trial.json) evaluated 64 paired dates on the existing single-meter UNICON sample. The experimental median peak estimate improved average timing error from 284.53 to 249.14 minutes, about 12.4% against a required 30%. Average peak magnitude error fell from 24.65 to 21.54 kW, meeting the 10% improvement rule. The candidate hit the true peak within 15 minutes on two days. The weekly comparison did so on seven. The candidate must beat both comparisons.

The 28-day synthetic trial showed a different trade-off. The median estimate improved timing error from 86.79 to 7.50 minutes but worsened peak magnitude error from 0.128 to 0.259 kW. The experimental weather model increased mean absolute load error from 0.179 to 0.183 kW. The required improvement was at least 3%.

Neither experiment met every criterion. No acceptance threshold was relaxed and automatic promotion is disabled. The operational model and its fallback remain unchanged.

## 6. Verification and scope

- **235 Python tests passed in 195.720 seconds** with the optional integration packages available. No skips or failures were reported. The existing Starlette test-client deprecation warning remains. [Phase 3C tests](../tests/test_phase3c.py) · [Institutional tests](../tests/test_institutional.py).
- The text-PDF suite matched 6,154 rows, including all 120 column orders and a merged-cell grid. These are separate from OCR. A 3,000-code room check exercised matching logic only.
- The Node companion checks passed. A temporary Vite build processed 46 modules. All generated frontend files matched the existing distribution byte for byte. The combined source, public and distribution fingerprint stayed `bd4093887101af6e26c33f6e113d9c8e16f4a716f9632deb6a8a0c264874938f`.
- [Optional dependencies](../scripts/requirements-integrations.txt) were downloaded into the ignored local folder `runtime/phase3c-deps`. The default virtual environment and deployment requirements were left unchanged. Tests used in-process clients, synthetic identity responses and disposable local databases.
- Read-only Git checks showed no staged content and no whitespace errors. Existing line-ending warnings and earlier uncommitted changes remain. No commit, push, deployment, live database switch, UI edit or external publication occurred.

## 7. Remaining Phase 3 work in priority order

1. **Field evidence.** Verify the device feed and forecast archive. Collect warm-up data and 28 prospective dates. Recheck model gates without backfilling predictions.
2. **Real timetable evidence.** Benchmark new, independently transcribed scans. Prioritize low-resolution documents and monospaced text. Preserve mandatory review.
3. **Campus identity.** Obtain a test tenant, approved account links and callback registration. Verify browser, role and revocation behavior with campus IT.
4. **Production storage.** Rehearse the actual legacy schema under an approved data-handling process, measure sustained concurrency and perform an independent restore and rollback exercise before any cutover decision.
5. **Other field work from Phase 3B.** Complete the five-operator timing study, accessibility and physical phone checks, and independent savings verification with real intervention and control-room records. No measured productivity gain or financial savings are claimed here.
