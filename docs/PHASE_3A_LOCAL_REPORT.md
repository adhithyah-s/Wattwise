# WattWise Phase 3A and local Phase 3 work

13 December 2026 · Local engineering and test report

## Decision

The local reporting, background peak calculation, demo storage and timetable changes are ready for review. Keep the existing forecast in service. The candidate missed two accuracy targets. The application continues to use SQLite. A disposable PostgreSQL rehearsal passed. Production migration, institutional login, live weather validation and a campus pilot remain open.

I used the remaining issues in the [Phase 2 delivery report](PHASE_2_LOCAL_IMPLEMENTATION_REPORT.md) and the Phase 3 work listed in the [project plan](WattWise_Phase_2_Plan.md) to set scope. I found no separate Phase 3 specification in this checkout. I kept the existing console untouched and made new workflows available through local endpoints and offline commands.

All application tests used temporary databases. No existing campus setup, historical rates or readings were edited. The work stayed local. No external assistant, GitHub write, deployment or live storage test was used. Local Git inspection was read-only. Earlier uncommitted work remains in the folder.

## Phase 2 issues addressed first

| Issue and effect | Local change | Verification and remaining limit |
| --- | --- | --- |
| Missing occupancy could turn unknown waste into zero | The report separates metered slots from slots where waste could be assessed. Missing evidence stays unavailable. | No measurements, true zero, partial counts, inferred occupancy, dismissed flags and eligibility were exercised. |
| Historical pricing could change when today's tariff changed | The [rate ledger](../backend/app/rates.py) uses the tariff and emissions factor at the beginning of each 15-minute interval. Tariff and emissions can be unknown independently. | Mixed prices, midnight, repeated setup edits, missing factors, rounding, stale revisions and exports passed. Earlier history has to come from campus records. |
| A signed estimate could hide a cost change | Usage, suspected excess and signed follow-up are valued per interval before summing. Rankings use unrounded cost, with an energy fallback when cost is unavailable. A question about energy ranks by kWh. | One regression has zero net kWh and a negative INR 4 change. A negative change means higher expenditure. These are energy charges only. |
| Historical selection could change the meaning of tomorrow | The question handler uses the campus date at snapshot generation and requires forecast coverage for the entire next local day. | A partial day returns unavailable. Local time, the calendar-day boundary and short or long days are covered. |
| Exports could disappear between processes or be evicted by unrelated requests | [Report copies](../backend/app/report_store.py) are compressed in SQLite and scoped to the session and demo run. Changes to samples, manual readings, decisions or rates advance a version within the same transaction. | A second Python process retrieved a frozen copy. A previous export survived 35 revisions. Concurrent reads and replacements, rollback, expiry, logout and reset were checked. |
| Demo sign-ins copied all seven weeks of readings | New demo sessions share the historical portion of the seed through a database view. The mutable day, clocks, forecasts, decisions and subsequent readings stay separate. | A new seven-room run copies 336 of 33,264 initial rows, about 99% fewer reading inserts per session. A full comparison with the seed and an independent clock advance passed. Existing full-copy runs still work. |
| A scan could read LAB01 as LABOI | The [timetable preview](TIMETABLE_IMPORT.md) offers campus room matches for likely OCR substitutions. The original text remains in the review file. Unknown rooms still block export. | Ambiguous candidates, manual correction, duplicates, overlapping classes, skipped lines, changed source files and parser timeouts passed. OCR still needs a reviewer. |
| Local browser checks were outstanding | Used a fresh Chrome guest window and a synthetic loopback fixture serving the companion report and calendar HTML. | The report, month and year views passed 39 width checks. Keyboard and zoom results are below. |
| Conflicting hosted copies had limited coverage | The local copy of the storage adapter now keeps a version and its bytes together. A disagreement between metadata and the content version stops the read. | Offline doubles exercised cache reuse, version changes, 409 and 412 responses. The provider's actual behavior and distributed load remain untested. |

The rate history applies to the companion calculation and its exports. The original analyst console retains its current-tariff estimates. Existing historical costs are only as reliable as the supplied rates. The system cannot infer a missing utility contract from meter data.

## Phase 3 work delivered

### Request a peak calculation in the background

The [worker](../backend/app/forecast_jobs.py) runs inside the local application. Each analyst has one durable request. Identical submissions reuse the job. Training runs outside the write transaction. A revision change or a later attempt prevents an old result from replacing a newer result. Account deletion removes its job. A crashed worker's claim can be taken over after five minutes, up to three attempts.

- An authenticated analyst can send `POST /api/impact/forecast-jobs` using the existing request token. The response includes a job ID.
- `GET /api/impact/forecast-jobs/{id}` returns the current state and a forecast when ready. States include `queued`, `running`, `ready`, `insufficient_data`, `failed` and `stale`. A superseded ID can return 404.
- `GET /api/impact?format=json&forecast=true` reuses a matching finished peak. The original synchronous calculation remains available if no finished result exists. An optional model failure falls back only when a complete aligned weekly curve exists.
- The regular workspace does not automatically start a background job. The forecast remains anchored to the latest eligible meter issue. Always check its issue time and room coverage before interpreting it.

Tests included 12 concurrent submissions, four workers attempting to claim one job, a change during training, an old worker finishing late, retry limits, a missing model, missing history, another analyst and a live application worker. The queue calculates impact peaks. It does not move every existing model call into a separate service.

### Smaller reports and stable exports

`GET /api/impact?format=summary` returns the snapshot ID, headline figures, coverage and row counts. `GET /api/impact/details?snapshot={id}&section=rooms&offset=0&limit=25` returns a page from that same frozen calculation. Other sections are `decisions`, `contributors` and `forecast_contributors`. Page sizes are 1 through 100. Follow `next_offset` until it is null.

The default snapshot lifetime is 900 seconds. `WATTWISE_REPORT_TTL_SECONDS` permits 30 seconds to eight hours, subject to the session and demo run. Expired copies become unreadable and are cleared at startup or the next save. Sign-out or demo reset clears the corresponding copies. A fresh unchanged report may reuse a result for up to 30 seconds. Summary and page requests reduce transfer size. The first request still computes the full underlying report.

Analysts can inspect `GET /api/impact/rates`. The optional `PUT /api/impact/rates` requires the normal request token, recent password confirmation and current revision. The first period has a null start. Subsequent starts must be increasing quarter-hour boundaries with UTC offsets. Backfills cannot contain future dates and the final factors must match the campus settings. A normal setup edit made during an interval takes effect at the next whole quarter hour. Earlier edits in that same unfinished interval are superseded.

### Independent arithmetic and campus comparison

Use the following commands from the project root with local exports you are entitled to compare. Both commands read local files and print JSON. They do not sign into an account or write to the database.

```powershell
.\.venv\Scripts\python.exe -B -m scripts.reconcile_follow_up report.json meter.csv
.\.venv\Scripts\python.exe -B -m scripts.campus_portfolio east.json west.json
```

The [reconciliation tool](../scripts/reconcile_follow_up.py) takes a full impact-v3 report and a separate CSV with `room,interval_end,kw`. Use offset-aware quarter-hour ends, one reading per room and time. Include the pre-action readings. The tool compares the recorded baseline with the separate meter, counts gaps, values whole intervals with the applicable factors and checks the signed change for each decision and the report total. It rejects duplicate slots and overlapping action windows. Only `matched` exits successfully. Missing observations, missing applicable factors, no evidence and discrepancies are distinct outcomes. A snapshot digest detects accidental changes. It cannot certify the origin of a file.

A complete synthetic case matched 25 observations over two decisions, giving 4.05 kWh, INR 29.16 and 2.94 kg CO2. The supplied incomplete sample below correctly returns `incomplete`. This exercise verifies arithmetic. Independent field verification still requires separate meter evidence, confirmation that the intervention occurred and a defensible estimate of what would have happened without it.

The [portfolio tool](../scripts/campus_portfolio.py) accepts completed reports with matching dates, time zone, method and origin. It rejects duplicate normalized campus names, changed snapshots, partial periods and mixed origins. It sums rounded campus totals and weights coverage by expected observations. A missing campus amount makes that unit unavailable. It lists peak demand by campus because separate maxima cannot establish a simultaneous total. Campus names are labels, so use distinct names and check for duplicate sites under different names. A two-campus fixture reconciled 5,372 of 5,376 intervals and 2,493.17 kWh.

### Read-only questions

The [question handler](../backend/app/impact_questions.py) now also answers coverage, emissions, suspected excess, signed cost change and individual room questions from a single authorized snapshot. Examples include “Show cost for R001”, “How many readings are missing?” and “How much money did we save this period?” Unknown rooms need clarification. Missing evidence returns unavailable. Unsupported instructions cannot execute actions.

The existing 50-question set was supplemented with 500 generated combinations of five measures and 100 room IDs. Returned values, units, room IDs, coverage and snapshot identity matched the source. The input remained unchanged. This measures template consistency. It does not measure unrestricted language understanding. No external LLM or paid API was enabled.

## Test evidence

### Regression and browser checks

**195 automated tests passed in 132.952 seconds** on the final run. Earlier runs of 173 and 190 tests were development checkpoints. The counts overlap. They are not additional cases.

| Check | Result |
| --- | --- |
| Full Python suite | 195 passed, zero errors and zero failures. Python 3.14.3 on Windows 11. Starlette emitted a deprecation warning for the existing httpx test client. No dependency was changed. |
| Analyst workflow | Six synthetic rooms, 96 forecast points and five covered rooms. A flag produced a 0.75 kWh opportunity. A duplicate decision returned 409. One 0.5 kWh reduction and one 0.5 kWh increase reconciled to zero over two intervals. HTML, CSV and PDF came from the same snapshot. |
| Demo concurrency | Ten independent judges advanced their clocks 20 times each. Opposite decisions, resets, cleanup, stale state and isolation were tested. These were local SQLite tests. |
| Text timetable PDFs | Three fixed layouts gave 150 exact rows, the merged grid gave four and all 120 column orderings yielded 6,000 exact rows. Total 6,154 of 6,154 synthetic rows. These are generated text layouts. OCR precision on new scans remains unmeasured. |
| Chrome layout | Dashboard, month and year pages each passed at 160, 180, 195, 320, 360, 384, 390, 430, 640, 768, 1,280, 1,440 and 1,920 CSS pixels. The check compared the document width with the viewport. It detects whole-page horizontal overflow. |
| Keyboard and zoom | At 200% desktop zoom, keyboard input changed 25 December 2026 to 26 December. The holiday and next day's event appeared correctly. A consumption query returned the same kWh, cost and coverage as the single-rate browser fixture. The preview and guest window were closed. |
| Companion interaction script | Form submission, request scope, expiry, recovery and calendar scroll restoration passed in Node. Browser checks used a synthetic fixture. Physical devices, assistive technology and an operator study are still outstanding. |
| Frontend preservation | Vite 7.3.0 rebuilt 46 modules in a temporary directory. Every output filename and byte matched the existing distribution. The combined source, public and distribution fingerprint before and after was `bd4093887101af6e26c33f6e113d9c8e16f4a716f9632deb6a8a0c264874938f`. |
| Management exports | Both pages were rendered for visual inspection. Extracted amounts, snapshot IDs, rate periods and CSV values reconciled. Local TrueType fonts preserved accented text and the rupee symbol. Unsupported glyphs were represented with Unicode codes and a note pointing to the UTF-8 CSV. Full Indic script layout remains unverified. |

### Report performance

The [benchmark](../scripts/benchmark_impact.py) used a local FastAPI test client on a 16-logical-processor Windows machine. The first request includes a fresh report calculation. Each warm series comprised 30 full-JSON requests against the same unchanged dataset with a fixed clock. The companion reuse window was available. Response sizes are uncompressed. This run overlapped local regression testing.

| Rooms | Days | Readings | First ms | Warm median ms | Warm p95 ms | Full bytes | Summary bytes | Process peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 2 | 1,917 | 55.6 | 6.9 | 7.5 | 6,743 | 1,204 | 69.8 |
| 10 | 4 | 3,837 | 94.9 | 7.3 | 9.6 | 6,779 | 1,206 | 76.4 |
| 100 | 2 | 19,197 | 309.4 | 11.6 | 25.1 | 56,618 | 1,218 | 111.9 |
| 100 | 4 | 38,397 | 525.5 | 11.7 | 34.3 | 56,788 | 1,220 | 162.8 |

The largest summary reduced payload by 97.85%. The weekly 100-room PDF took 1.372 seconds for 67,197 readings, produced 86,284 bytes and brought the application process high-water mark to 195.0 MiB. These results met the local two-second warm p95 and five-second weekly PDF goals. Memory is the cumulative peak of the application process and excludes the PDF subprocess. Internet latency, changing input on every request, distributed concurrency and sustained production throughput were outside this test.

### Forecast decision

The [evaluation](evaluation/phase3/peak_trial.json) used the pinned local UNICON university meter 5 file and fixed UTC+10. The first 240 dates supplied 124 eligible development days. Candidate selection used relative timing and peak-magnitude errors. The final 96 dates beginning 26 September 2019 supplied 64 eligible paired days. Of the other 32, one lacked an issue reading, six lacked recent slots, ten lacked full targets, seven lacked daily comparisons and eight lacked weekly comparisons.

| Method | Mean absolute timing error | Mean absolute peak error | Within 15 min | Within 60 min |
| --- | ---: | ---: | ---: | ---: |
| Existing issued model | 284.53 min | 24.65 kW | 1 / 64 | 11 / 64 |
| Selected median candidate | 249.14 min | 21.54 kW | 2 / 64 | 14 / 64 |
| Weekly comparison | 339.61 min | 28.64 kW | 7 / 64 | 13 / 64 |

The 12.63% magnitude improvement exceeded the 10% threshold. Timing improved 12.44%, below the 30% target. The paired whole-day 95% bootstrap interval for minutes saved ran from −18.76 to +86.95. It includes zero. The candidate also missed the weekly comparison's seven close hits. A second run reproduced the saved evaluation exactly.

**Keep the existing model.** None of these results supports a precise peak-time promise. The source was already used in earlier work, so this later-date comparison does not substitute for an untouched prospective campus trial. No genuine archive of weather forecasts as issued for the relevant campus and times was available. Weather promotion remains disabled.

### PostgreSQL rehearsal

The [disposable transfer script](../scripts/rehearse_postgres.py) and [schema](../scripts/phase3_postgres.sql) were tested with PostgreSQL 18.3 on loopback. The rehearsal created its own temporary SQLite source and PostgreSQL cluster, then stopped and removed the cluster. It used two synthetic campuses, 20 rooms, 7,674 interval rows, four rate periods and four decisions.

| Synthetic campus | kWh | INR | kg CO2 | Peak kW |
| --- | ---: | ---: | ---: | ---: |
| Alpha | 1,503.14 | 9,040.28 | 699.53 | 47.557 |
| Beta | 1,503.14 | 9,797.20 | 699.53 | 47.557 |

- Applying the schema twice and importing the same data twice produced no duplicates. An interrupted transfer rolled back and a conflicting duplicate was rejected.
- Scoped reads returned the expected campus for the test reader. The rehearsal sets the campus in the transaction. A production application still needs an authorized identity-to-campus mapping.
- A database dump was restored to a second database. Counts, normalized meter values and calculated totals matched. The normalized interval SHA-256 was `1e21b643d17dd2e3cf13e9fda44c75a4309311b6fd93198db37c119cfcbf339e`.

This is a rehearsal of selected business tables. The application has no PostgreSQL cutover in this delivery. Authentication, devices, session state, operational history, all related constraints and a complete rollback exercise remain prerequisites to a full migration.

## Sample management report

Open the [two-page PDF](../output/pdf/WattWise_Phase_3A_Sample.pdf), [supporting CSV](../output/pdf/WattWise_Phase_3A_Sample.csv) or [full JSON](../output/pdf/WattWise_Phase_3A_Sample.json). All three use synthetic snapshot `899a1d6f1a586d562ed62e2e` for 30 November through 6 December 2026 in Asia/Kolkata. The six rooms have 4,029 of 4,032 expected readings. The tariff changes from INR 5 to INR 7.20 per kWh and emissions from 0.68 to 0.727 kg CO2 per kWh at 22:00 on 4 December.

| Measure | kWh | INR | kg CO2 |
| --- | ---: | ---: | ---: |
| Consumption | 2,217.12 | 12,482.98 | 1,537.50 |
| Suspected excess | 67.54 | 385.80 | 46.95 |
| Signed follow-up | 4.20 | 30.24 | 3.05 |

The observed simultaneous peak was 45.218 kW. R001 showed a 6.00 kWh reduction and R002 showed a 1.80 kWh increase. There were 24 observed follow-up slots and one missing slot. The sample deliberately preserves the gap. The 4.20 kWh estimate is incomplete and should not be claimed as independently verified savings. The opportunity is unavailable in this closed week. The earlier single-rate Phase 2 sample remains a separate file.

## What still needs work

| Priority | Remaining decision or evidence | How to close it |
| --- | --- | --- |
| 1 | Forecast reliability and weather | Archive actual as-issued predictions and meter outcomes for the same campus. Freeze evaluation rules before new dates arrive. Compare against the existing model and weekly baseline on the same eligible days. Keep automatic promotion off until both timing and magnitude criteria pass. |
| 2 | Real savings | Select pilot rooms and comparable untreated periods. Record operator decisions, schedules and occupancy. Reconcile a separate meter export, investigate missing and rebound readings, and obtain an independent review of the counterfactual before quoting savings or payback. |
| 3 | Full storage migration and resilience | Map all remaining SQLite tables, test real query paths on disposable copies, simulate concurrent writes and failures, compare totals and time a rollback. Keep live storage untouched until a separate cutover decision. |
| 4 | Institutional identity and multiple campuses | Define campus membership and roles with the institution before connecting an identity provider. Exercise login, membership removal, campus switching and isolation using a test tenant. The offline portfolio supplies no cross-account privileges. |
| 5 | Setup productivity and scan accuracy | Have five first-time operators use a common 20-room fixture and measure time, corrections and help. Compare new scans with human transcriptions. Text PDF permutations cannot establish OCR accuracy or operator time savings. |
| 6 | Operational checks | Test on physical phones with assistive technology. Verify ReportLab installation and font coverage on the intended host. Upgrade the deprecated test-client dependency in a separate environment and rerun the suite. Actual hosted storage behavior needs a separately authorized environment. |

No frontend redesign, institutional access, external data transfer, live equipment control, production migration, push or deployment was performed.

## Local verification entry points

Run from the project root in an isolated test environment. The PDF checks require the optional local PDF dependencies. The PostgreSQL rehearsal requires PostgreSQL command-line tools and creates its own temporary cluster.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node scripts/check_companion.mjs
.\.venv\Scripts\python.exe -B -m scripts.benchmark_impact
.\.venv\Scripts\python.exe -B -m scripts.evaluate_peak
.\.venv\Scripts\python.exe -B -m scripts.rehearse_postgres
python -B -m scripts.check_timetable_pdfs
```

Key regression files cover [historical rates](../tests/test_historical_rates.py), [persistent reports and peak trials](../tests/test_phase3a.py), [forecast jobs](../tests/test_forecast_jobs.py), [reconciliation](../tests/test_reconciliation.py), [portfolios and questions](../tests/test_portfolio.py), [timetable review](../tests/test_timetable_import.py) and [storage conflicts](../tests/test_hosted_concurrency.py).
