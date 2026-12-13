# WattWise Phase 2 implementation and test report

13 December 2026 · Local working copy of WattWise Campus Console

## Decision

The business impact dashboard and reporting tools are ready for local review. Keep the current forecast as the default. A real weather trial, mobile visual checks and an operator study remain open. No change was published, pushed, staged or committed. No deployment, provider request or live campus write was required for this work. Tests used disposable SQLite databases. A read-only schema check found none of the new tables in the existing campus database.

The dashboard and calendar are separate companion pages. Existing frontend source and build files were preserved, including the earlier local changes already present. The project’s regular screens and navigation remain as they were.

### Inspect the results

- Open the [offline dashboard](../output/pdf/WattWise_Impact_Sample.html), [management PDF](../output/pdf/WattWise_Impact_Sample.pdf) or [supporting CSV](../output/pdf/WattWise_Impact_Sample.csv). These three files contain synthetic data and need no sign-in.
- To use actual local account data, sign in through an updated local instance, then open [the companion dashboard](http://127.0.0.1:8765/api/impact) in that browser. The default is the current campus date and six preceding dates. The date form accepts 1 to 31 days. Choose a completed Sunday as the end for a Monday-to-Sunday week.
- Demo administrators can also open [the academic calendar](http://127.0.0.1:8765/api/impact/calendar). Analyst accounts only see their own reporting data. The local preview used for testing was stopped. An already-running older server will need to load the new backend before these routes exist.
- The [earlier delivery](PHASE_2_FIRST_DELIVERY.md) covers the UNICON evaluation, timetable importer and campus demand work. The [original plan](WattWise_Phase_2_Plan.md) sets out the acceptance criteria.

## Business interpretation

For the synthetic week of 30 November to 6 December 2026, all three outputs share snapshot `892e9df626522c982ad36861`.

| Measure | Result | Interpretation |
| --- | --- | --- |
| Observed coverage | 4,029 / 4,032 intervals, 99.93% | Three meter intervals are missing. No missing reading was filled with zero. |
| Consumption | 2,217.12 kWh, INR 15,963.27, 1,611.85 kg CO2 | Uses INR 7.20 and 0.727 kg per kWh across the selected dates. |
| Suspected excess | 67.54 kWh, INR 486.27 | Investigate room R001 first. Its 57 empty intervals account for 28.50 kWh and INR 205.20. |
| Simultaneous campus peak | 45.22 kW at 09:15 on 2 December, Asia/Kolkata | Only the 669 intervals observed in all six rooms enter this comparison. |
| Proposed opportunity | Unavailable | This completed week has no current eligible open proposal. |
| Signed change after recorded actions | +4.20 kWh, INR 30.24, 3.05 kg CO2 | R001 fell by 6.00 kWh, R002 rose by 1.80 kWh and one follow-up reading is missing. |

These numbers illustrate the calculation. They do not establish actual savings at the college. Operators should confirm the schedule, occupancy and equipment permissions before acting. Management should keep proposed reductions and signed follow-up estimates separate from suspected waste. Adding the three would double-count some energy. There is no annualization, bill guarantee, return on investment or demand-charge claim.

## What changed and why

| Phase 2 area | Delivered locally | Remaining boundary |
| --- | --- | --- |
| 03. Business impact | Shared server calculation, date filters, coverage, costs, emissions, room rankings, evidence, observed peak, action windows, signed changes and optional forecast view | Current factors apply to the entire selection. A historical tariff ledger would be needed for changes within a period. |
| 04. Weather | Archive of forecast values by hashed location with UTC retrieval and valid hours. Experimental LightGBM comparison adds temperature and a missing-value flag. | No actual as-issued history was supplied. Automatic promotion is disabled. |
| 06. Calendar | Separate month and year pages with links for every date, full event list, class count, holiday status, room filter, date navigation and scroll restoration | Browser rendering at phone widths, physical keyboard use and 200% zoom remain unverified. |
| 07. Management reports | Printable PDF and UTF-8 CSV from the same snapshot as the dashboard. Includes peak contributions, inspection priorities, decisions, missing evidence and factor version. | PDF generation needs ReportLab in the application environment or a compatible local Python runtime. |
| 08. Setup | Per-room readiness showing the 192 consecutive slots, first gap, weekly fallback out of 96, schedule, people count and permitted load | The existing setup wizard is unchanged. PDF review remains in the [local timetable tool](TIMETABLE_IMPORT.md). No timed five-person study took place. |
| 09. Independent demos | Fresh server-scoped simulation per sign-in. Reset, decisions, readings, history, forecasts and stale-tab checks use that session. | Verified in local SQLite. Shared hosted storage, distributed cache behavior and production concurrency are untested. |
| 10. Read-only questions | Supported questions use allowlisted templates and the same authorized snapshot. Unknown requests receive a clarification, an unavailable result or a refusal. | No LLM, paid service, outgoing assistant request or autonomous action. This is a limited question set. |

### Accounting rules

- Each valid power interval contributes its average kW multiplied by 0.25 hours. Dates use local interval starts and complete elapsed intervals. The tests include 23-hour and 25-hour days.
- An empty, out-of-class interval must exceed the room’s idle load by more than 0.15 kW. The report separates count-backed and timetable-inferred evidence. Dismissed intervals are excluded. Calendar closures use the same rules as the existing analyst workspace.
- Analyst opportunity is a single prospective quarter-hour, limited by excess power and permitted running equipment. It requires measured emptiness, a schedule and an unresolved flag. A room can contribute at most once. Demo proposals use the selected pending plan for each room.
- Action follow-up uses whole intervals after the decision and ends at the next applicable limit, including the next class, a later switch or four hours. Higher post-action demand stays negative. Zero net change is distinguishable from no observations. A window that overlaps the chosen period contributes only its in-period readings.
- Cost and emissions use unrounded values. The dashboard rounds for display. The summary rows are the reconciliation reference when rounding each room independently leads to a small difference.
- A campus peak requires a simultaneous observation from every configured room. A latest issued forecast is separately labeled and can cover fewer rooms. It never replaces measured peak data.

### How the implementation handles data

The report is scoped by the authenticated session. A recent summary can be reused for up to 30 seconds within that session, selection and source version. Setup revisions and live, manual and action records participate in invalidation. A new reading changes the fresh report. Existing export links refer to the original snapshot. The local process retains at most 32 snapshots for up to 15 minutes. An expired or evicted link returns a refresh conflict. A server restart clears the cache. Exported files remain wherever the operator saves them.

A new local database gets an independent simulation seed. Each demo session clones the initial meter history and issued forecast. The current run is resolved server-side, including during writes. A reset replaces the caller’s run atomically. A missing mapping fails closed. Cleanup previews and deletes only owned, unlinked simulation runs, with a default two-hour retention setting controlled by `WATTWISE_DEMO_IDLE_MINUTES`. Cleanup runs during demo creation or reset. Existing unowned runs, analyst data and ingested measurements are outside its scope. Copying a full seed per judge uses additional SQLite storage.

The weather experiment reuses successful local weather refreshes without adding provider requests. It archives hourly forecast values separately from observations for a rolling 90-day window, pruned on capture. The location digest links to the campus’s configured weather point. It does not anonymize a known location. A forecast must have been available by the issue time and be no more than two hours old. The experimental cache includes model settings, feature version and aligned weather values. Missing or incomplete inputs leave the existing forecast path intact.

The proposed weather gate requires 28 paired daily forecasts per room, no loss of coverage, at least 3% lower mean absolute error and no more than 2% higher peak error. The synthetic exercise checks the machinery only. The independent weather-free UNICON repeat matched all 672 daily evaluation rows and the saved summary byte for byte. Only the [code fingerprint](evaluation/unicon/manifest.json) changed. The earlier 19.6% error reduction on 188 eligible days is an accuracy result from one meter. The earlier peak timing limitation still applies.

## Verification

**157 tests passed in 128.346 seconds** on the final full Python run. The previous 137 tests remained in the suite. A calendar assertion initially counted repeated navigation links as separate dates. It now checks all 365 unique 2026 dates. The test client still emits a Starlette deprecation warning.

A separate analyst workflow registered six synthetic rooms with four days of data, generated a 96-slot forecast for five eligible rooms, reviewed a measured empty-room flag and recorded a switch-off. A duplicate submission returned HTTP 409. The next two readings produced equal and opposite changes. The report correctly showed zero net change across two complete intervals. HTML, CSV and PDF exports succeeded with no account identifier, recovery code or session CSRF value in the response bytes.

| Check | Evidence |
| --- | --- |
| Independent demos | 10 concurrent judges completed 20 clock advances each. Each ended at 17:00 with its own run and 21 forecast issues. Two additional judges chose opposing decisions. Resetting one preserved the other’s forecast, history and outcomes. |
| Recovery | Stale commands, foreign recommendations, missing mappings, interrupted cleanup, retry, expired exports and missing PDF support were exercised. Cleanup preserved the test analyst and device records. |
| Accounting | 50 randomized integer-reference comparisons, signed rebound, zero versus missing, partial intervals, overlapping actions, dismissals, changed factors, absent meters, duplicate proposals, incomplete campus peaks and daylight saving. |
| Report agreement | Checked all displayed summary values, snapshot IDs, timestamps and room IDs across two HTML, CSV and PDF sets. Six rooms produced two PDF pages and 31 CSV records. The long-name 100-room case produced five PDF pages and 407 CSV records. |
| Questions | All 50 fixed prompts selected the expected intent. The set contained 20 lookups, 10 comparisons, 10 ambiguous requests and 10 unsupported requests. Numerical answers were checked against the snapshot. Other sessions could not retrieve it. |
| Weather | Tested all 96 forecast targets, future-input isolation, revised weather, missing or stale snapshots, model failure, 28 synthetic paired dates and an incomplete holdout. |
| Calendar and setup | Verified every distinct 2026 date link, December 25, multiple August 26 events, unknown dates, room filtering, first gap and complete weekly readiness. Simulated DOM tests passed for question submission, expired answers and scroll restoration. |
| Frontend | A Vite build in a temporary directory matched all four existing distribution files byte for byte. The source and distribution checksum matched the starting value. Existing frontend edits in Git status predate this delivery. |

The visual PDF check caught truncation in the method note. The final two-page example was rendered and inspected again after the correction. Poppler emitted local font lookup warnings for Symbol and ArialUnicode. The inspected sample showed legible text. The PDF uses INR for currency. Arbitrary non-Latin names still need font coverage testing. The browser connector was unavailable, so the DOM checks do not certify actual mobile rendering, keyboard focus behavior or zoom. No original interface screenshots were changed.

### Local performance

Windows 11, Intel family 6 model 183, 16 logical processors, Python 3.14.3. Each summary case used a fresh disposable SQLite database, one first request and 30 warm requests through the FastAPI test client. Meter data came from validated CSV fixtures. Memory is the cumulative process peak at the end of each case. The test excludes external network latency, browser rendering and optional forecast training.

| Rooms | Days | Meter readings | JSON bytes | First ms | Warm median ms | Warm p95 ms | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 2 | 1,917 | 5,744 | 66.3 | 5.7 | 9.3 | 69.6 |
| 10 | 4 | 3,837 | 5,780 | 80.8 | 5.4 | 6.1 | 76.0 |
| 100 | 2 | 19,197 | 48,597 | 269.1 | 9.7 | 35.2 | 113.4 |
| 100 | 4 | 38,397 | 48,767 | 464.0 | 8.8 | 9.4 | 166.3 |

An earlier uncached 100-room run overlapped the regression and concurrency suites. Its four-day p95 reached 4.86 seconds. I indexed timetable lookups by room and added bounded reuse with source checks. All four final isolated warm runs were below the proposed two-second and one-megabyte targets. The cached measurements do not establish throughput during sustained meter writes or concurrent cold requests.

A separate 100-room weekly PDF took **2.03 seconds** from local API request to complete response, below the proposed five-second goal on this machine. It included 67,197 synthetic device rows, three missing intervals and a 14,386-byte PDF. Data preparation was excluded. Device rows were seeded directly into a disposable database because a full week would exceed the setup upload limit. This check measures reporting performance only.

## Reproduction and next decisions

The application’s [local startup instructions](../README.md) still apply. In the repository root, the following checks use the project virtual environment and local fixtures.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
.\.venv\Scripts\python.exe -B -m scripts.benchmark_impact
node scripts/check_companion.mjs
.\.venv\Scripts\python.exe -B -m scripts.impact_sample --output runtime/phase2/my-sample
```

The sample command creates new files and refuses to overwrite an existing set. The optional PDF package is listed in [requirements-reports.txt](../scripts/requirements-reports.txt). The local verification used ReportLab 4.4.9 from the bundled Python runtime. An equivalent interpreter can be selected with `WATTWISE_REPORT_PYTHON`. If PDF support is unavailable, the CSV remains available.

The authenticated API provides `GET /api/impact?format=json`, the same route with `format=html`, `csv` or `pdf`, optional dates and an optional analyst forecast. Pass `snapshot` for a frozen download. The question endpoint is `POST /api/impact/ask` with the session’s CSRF header, snapshot ID and question. The local experimental comparison is `GET /api/impact/weather-trial?room=<room-id>`.

### Recommended next checks

1. Run the companion pages at 320, 360, 390, 768 and 1280 pixels, with a real keyboard and at 200% zoom. Record setup completion with five first-time operators before making a productivity claim.
2. Collect prospective forecasts and reserve a final untouched trial on actual campus data. Keep the current model and avoid exact peak-time promises in the meantime.
3. Add effective-dated factors if management needs historical bill reconstruction. Confirm campus-specific tariffs before using the figures for budgeting.
4. Keep concurrent judging local until the shared storage adapter, database size and conflicting writes have been tested in an approved environment. The existing SPA, GitHub and deployed site were left alone.

### Source map

- [Business calculation](../backend/app/impact.py), [report views](../backend/app/impact_views.py), [PDF generator](../backend/app/impact_pdf.py) and [questions](../backend/app/impact_questions.py)
- [Companion routes](../backend/app/companion.py), [companion interactions](../backend/app/companion.js), [session isolation](../backend/app/demo_sessions.py) and [weather experiment](../backend/app/weather_model.py)
- [Reporting tests](../tests/test_impact.py), [demo tests](../tests/test_demo_isolation.py), [weather tests](../tests/test_weather_trial.py), [script checks](../scripts/check_companion.mjs) and [benchmark](../scripts/benchmark_impact.py)
