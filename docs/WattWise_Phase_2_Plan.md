# Phase 2 delivery plan

> WattWise Campus Console  /  Code Red 2026  /  13 December 2026

## The decision

Build a judge-ready workflow that starts with a campus timetable, identifies a costly period of avoidable demand and ends with a management report whose numbers can be traced to readings. Give facilities staff the last word on every action.

**Recommended scope**  Deliver the nine core items below. Keep the language assistant optional. Budget 23-35 person-days including integration. If the team has a short deadline, use the smaller demonstration described on page 2.

## Scope from the original audit

| ID | Deliverable | Lead | Days | Page |
| --- | --- | --- | --- | --- |
| 01 | Reproducible university meter evaluation | ML | 2-3 | 3 |
| 02 | Reviewed PDF timetable import | Data + UI | 4-6 | 4 |
| 03 | Business impact dashboard | Product + UI | 2-3 | 6 |
| 04 | Weather-aware analyst forecasts | ML | 3-5 | 7 |
| 05 | Campus peak prediction and scenarios | ML + API | 2-3 | 8 |
| 06 | Mobile navigation and calendar access | UI | 1-2 | 5 |
| 07 | Weekly management reports | API + UI | 2-3 | 10 |
| 08 | Faster onboarding | UI | 1-2 | 5 |
| 09 | Independent demo sessions | Backend | 3-4 | 9 |
| 10 | Optional natural-language analytics | AI + API | 2-4 | 11 |

## Starting position

The local Phase 1 report records 111 passing tests on v3.0. The app already has per-room LightGBM models, a cost-based demo planner, template explanations, a guided setup and separate analyst accounts. Preserve those capabilities and their evidence checks.

This is a proposal. Preserve the existing visual design. The proposed controls and panels are subject to later approval. This report leaves the application, existing data, GitHub and hosting untouched.

---

# Sequence, staffing and cuts

> The first deliverable should prove a complete workflow on one laptop. Shared demonstrations require a separate isolation check.

## Proposed work plan

| Stage | Product and interface work | Data and backend work | Exit evidence |
| --- | --- | --- | --- |
| A / Week 1 | Record current setup time. Select PDF layouts and mark reference rows. | Reproduce the audit, define report fields and design run ownership. | Locked fixtures, metric definitions and an evaluation manifest. |
| B / Week 2 | Import preview, correction flow, onboarding and mobile calendar. | Implement isolated runs, peak aggregation and report snapshots. | A reviewed schedule and two independent browser sessions. |
| C / Week 3 | Impact view and matching management export. | Test weather features and verify baseline fallback. | Totals reconcile. Forecast method and coverage are visible. |
| D / Week 4 | Cross-device tests, judge rehearsal and documentation. | Run load, failure and privacy checks. Freeze accepted results. | Signed checklist and an offline demonstration package. |

**Staffing assumption**  Two contributors with overlapping frontend, Python and data skills, each available five days per week. Assign one reviewer for model claims and one for operator workflows. The same contributor can hold several roles.

## Effort and critical dependencies

Nine core tasks total 20-31 person-days. Reserve 3-4 more for integration, testing and rehearsal. Allow about 5-7 working weeks solo. The optional assistant increases the total to 25-39 person-days. Weather evidence may require additional calendar time.

The PDF schema feeds onboarding. The shared impact calculation feeds reports and the optional assistant. The peak calculation can use the current model while the weather evaluation runs. Isolation must pass before separate judges use the same server.

## If time runs short

**Single-operator cut**  Deliver 01, 02, 03, 07 and 08 with two days for integration. Estimate 13-19 person-days. Limit import to one tested layout and use a single local demo operator. If a shared demo is essential, add 09 and its concurrency tests before inviting another operator.

---

# 01   Prove forecast quality

> Make one narrow, reproducible claim about real electricity demand. Keep simulated, historical and current-model results separate.

## Audit reference, pending reproduction

The earlier audit used La Trobe University meter 5 from the UNICON dataset. It reported 33,999 readings, 215 eligible days and 20,640 quarter-hour targets. WattWise beat last week on 121 days. Lower values are better in all four rows.

| Error measure | WattWise | Previous day | Previous week |
| --- | --- | --- | --- |
| Mean absolute error, kW | 16.21 | 17.73 | 20.06 |
| Root mean square error, kW | 23.95 | 27.98 | 29.46 |
| Daily peak absolute error, kW | 27.39 | 30.75 | 31.29 |
| Daily energy absolute error, kWh | 317.24 | 365.59 | 380.29 |

The reported 19.2% is the reduction in mean absolute error against the weekly baseline. It describes this meter and sample only. It says nothing about a percentage of electricity saved.

## Reproduction protocol

1. Record dataset revision, SHA-256, usage terms, package versions, model parameters and random seed. Read meter 5 from nmi_consumption_sub.csv. Retain unique timestamps with finite, nonnegative demand. Log excluded rows.
2. Recreate 336 daily cutoffs from 29 January 2019 at midnight, fixed UTC+10. Use the preceding 28 days through the cutoff, at least 90% complete, with a reading at cutoff. Require all 96 targets and their daily and weekly comparison values.
3. Reproduce the older audit rules separately. Run the local model with its extra 192-consecutive-slot requirement. Publish each eligible count, exclusion reasons and paired results on the common days. Test daylight-saving-aware alignment separately.
4. Freeze predictions before scoring. Changing any future reading must leave the issued predictions unchanged. Keep the weather-free comparison intact.

## Acceptance and evidence

Deliver a proposed scripts/evaluate_unicon.py, manifest, daily scores, aggregate JSON and a model-card appendix. Reproduce the prior rounded numbers or explain discrepancies. Show the new result even if it is worse. Use a paired day-level uncertainty interval and show sample size.

**Sources**  Original WattWise audit, section 5, [UNICON dataset](https://github.com/CDAC-lab/UNICON) and the [dataset paper](https://doi.org/10.1109/HSI55341.2022.9869498). No new benchmark was run for this plan.

---

# 02   Turn a PDF into a timetable

> Reduce data entry while giving a facilities operator control over every imported class. Start with the layouts used in the existing BMSIT timetable.

## Import and review flow

| Step | Proposed behavior | Failure handling |
| --- | --- | --- |
| Select | Accept a local PDF. Start with a 10 MB and 20-page limit. Reject encrypted or invalid input. | Explain the limit and retain CSV entry. |
| Extract | Read positioned text first. Use local OCR for scanned pages. Detect headers, day columns, period times and merged lab blocks. | Mark unreadable cells for correction. Never invent a subject or room. |
| Map | Normalize room aliases, local time, weekday, section and effective date. Keep page and cell coordinates. | Flag ambiguous rooms, unknown dates and conflicting bookings. |
| Review | Show source cell, proposed row and reason for each warning. Let users correct, exclude or accept rows. | Keep unresolved rows out of the import. Cancel leaves setup unchanged. |
| Save | Validate through the existing setup rules. Compare the saved revision and apply approved changes atomically. | A stale revision requires another review. Reimport skips identical rows. |

## Scope and privacy

The output should match the analyst timetable fields in backend/app/accounts.py. Keep the verified demo schedule separate. Treat activities with no location as unassigned. Split multi-room classes only after confirming the mapping. Store a file digest and page reference for accepted rows. Exclude faculty names, original scan images and OCR text from logs and saved datasets.

Use a local parser and OCR adapter first. Restrict parsing time and page dimensions. Remove temporary pages on completion, cancellation or error. An unsupported layout must end with a useful correction path.

## Proposed acceptance tests

Prepare at least 100 independently checked rows from three layouts, with one layout held out during development. Include scans, rotated pages, merged periods, split sections, duplicate pages and blank locations. Compare room, weekday, start, end, section and subject together.

Target at least 95% exact-row precision and 90% recall before review on supported layouts. Report counts per layout. Require zero unresolved conflicts or silent writes after review. Verify duplicate import, cancellation, stale save and holiday exclusion.

---

# 06 + 08   Make setup usable in the field

> A first-time operator should be able to reach a meaningful dashboard, check a date on a phone and understand what information is missing.

## 08   Shorten the path to a useful result

Keep the current wizard, styling and manual or CSV paths. Offer the PDF preview at the schedule step. Make required inputs clear. Treat weather as optional. Preserve entered values when users go back or fix a validation error.

| Situation | Help the operator reach the next step |
| --- | --- |
| Rooms only | Confirm the saved rooms. Explain how to add the first meter value and people count. |
| Empty room without a timetable | Require a measured count before flagging waste. Offer a schedule import as a next step. |
| Insufficient history | Show the continuous interval count and first gap. Identify rooms with complete weekly fallback. |
| No switchable equipment | Explain which inventory or permission is missing. Keep the existing review-only state. |

For a quick judging path, open an isolated, clearly simulated sample campus after 09 passes. Keep example records out of analyst workspaces. Give the user a clear way back to their own account.

## 06   Make calendar details reachable

The current month grid uses inline event text and title hints. Make every relevant date reachable by tap and keyboard. Show the selected date, full event list, holiday status and class count in the existing calendar area. Distinguish an uncovered date from a verified closed day.

Preserve the selected date, filters and scroll position when switching views. Keep primary pages and logout reachable without horizontal page scrolling. Preserve desktop navigation and avoid a new visual theme.

## How to verify productivity

- Compare the existing and revised setup on the same 20-room fixture. Use five first-time testers, alternate the order and record completion time, corrections and requests for help. Target at least four independent completions and a 30% reduction in median setup time.
- Check 320, 360, 390, 768 and 1280 pixel widths, keyboard navigation and 200% zoom. Verify December 25, a day with multiple events, an uncovered date and passage between year and month views.
- Save before-and-after screenshots and an anonymized timing sheet. If no user study runs, describe the target as unverified.

---

# 03   Show defensible business impact

> Give an operator a prioritized list of rooms to inspect and give management a consistent account of consumption, opportunity and outcomes.

## One calculation shared by every view

Compute metrics once on the server from the selected campus, local date range, coverage, action history and factor versions. Use the same snapshot in the dashboard, exports and optional question answering. Show demo and analyst records separately.

| Metric | Calculation and interpretation |
| --- | --- |
| Metered consumption | Sum average kW multiplied by 0.25 hours for valid intervals. Report meter coverage beside the total. |
| Suspected avoidable use | Count qualifying empty, out-of-schedule intervals above idle. Use the Phase 1 threshold and exclusions. Remove dismissed intervals. |
| Proposed opportunity | Show the prospective saving for eligible actions. Deduplicate competing plans for the same room and time. |
| Signed follow-up estimate | Sum pre-action minus observed kW times 0.25 for complete attributable intervals. Retain negative values and report missing slots. |
| Cost and emissions | Multiply unrounded kWh by the applicable tariff and kg CO2 per kWh. Round only for presentation. Identify the factor source and effective period. |

## Worked example for the presentation

A room draws 2.2 kW before a recorded switch-off. Two complete readings of 0.2 and 4.2 kW contribute +0.5 and -0.5 kWh. Net savings are zero. With neither reading available, show no result. This distinction prevents missing data from looking like a verified outcome.

The earlier demo projected an annual opportunity of ₹275,084 across 40 labs and 150 classrooms over 164 teaching days. At illustrative realization rates of 25%, 50% and 75%, the amounts are ₹68,771, ₹137,542 and ₹206,313. Keep these assumptions visible and separate from measured campus results.

## Proposed acceptance tests

Rank rooms by avoidable cost over a common period. Show coverage and the evidence behind each ranking. Verify partial periods, rebound, dismissals, changed tariffs, duplicate decisions and zero load. Require agreement between summary and export within 0.01 kWh and ₹0.01 after rounding. Suppress payback claims when installation costs or credible savings are unavailable.

---

# 04   Test weather against the baseline

> Introduce weather only where it improves an honest forecast. Existing analyst accounts already display weather, but the room model does not use it.

## Preserve the existing forecast path

The current analyst model uses weekday, local time, class and closure indicators, and one-day and seven-day demand lags. Its 192-slot eligibility rule and complete weekly fallback stay in place. The new candidate adds forecast temperature, a missing-data indicator and an optional temperature-by-class interaction.

## Data contract and timing

| Stage | Required behavior |
| --- | --- |
| Capture | Record campus, provider, forecast issue or retrieval time, valid hour, temperature, units and quality. Keep observations separate. |
| Align | Convert timestamps to UTC. Derive local calendar features in the campus timezone. Map all 96 quarter hours only to values known when the forecast was issued. |
| Train | Compare the existing features with the weather candidate on the same rolling dates. Fit any preprocessing on training data only. |
| Cache | Include the weather snapshot digest, feature version and model version along with the existing per-room meter and schedule inputs. |
| Fail safely | Missing location, stale data, gaps or timeouts must retain the weather-free result and its original issue time. Explain the fallback. |

## Promotion rule

Reserve a final untouched period. Select candidates on earlier windows only. As a proposed minimum, use 28 paired daily forecasts per evaluated room for the final comparison. Report daily and weekly baseline errors, room-level mean absolute error, daily energy error, peak error, bias and coverage.

Promote the candidate for a tested room only when mean absolute error improves at least 3% over the existing model, peak error worsens by no more than 2% and coverage holds. Use absolute differences when a denominator is zero. These are proposed decision thresholds.

## What could delay it

The current feed supplies near-term weather. It cannot reconstruct what a provider predicted in the past. Without archived forecasts available at issue time, collect snapshots prospectively and leave the candidate experimental. An offline fixture can verify integration while evidence accumulates. The UNICON benchmark on page 3 remains weather-free.

---

# 05   Forecast the campus peak

> Answer when the campus is likely to draw the most power, which rooms contribute and whether a proposed change actually moves that peak.

## Start from the existing calculations

The demo has a peak scenario in backend/app/main.py. Analyst views already show per-room peaks. Extend the analyst forecast with one synchronized demand curve and disclose which rooms contribute to it.

1. Use the 96 quarter-hour targets from a single forecast issue. Align room forecasts by UTC timestamp. Reject duplicate timestamps and incomplete series. Preserve each room's forecast method.
2. Sum the covered rooms at each timestamp. Choose the maximum of those sums and report the interval start and end in local time. On a tie, show the earliest occurrence and the number of tied intervals.
3. Rank room contributions at the campus peak. Label a subset as a covered-room peak. Do not imply full-campus coverage or fill missing rooms with zeros.
4. Recompute the entire curve under an explicitly labeled scenario. Subtract only eligible load, keep essential and occupied equipment protected and cap each reduction at the available forecast demand.

## A test the model must pass

| Forecast interval | Lab A | Lab B | Combined | After scenario |
| --- | --- | --- | --- | --- |
| 10:00 to 10:15 | 8 kW | 2 kW | 10 kW | 8 kW |
| 10:15 to 10:30 | 3 kW | 6 kW | 9 kW | 9 kW |

The sum of the individual maxima is 14 kW. The simultaneous peak is 10 kW. A hypothetical 2 kW cut during the first interval reduces the peak by only 1 kW because the second interval becomes the new maximum. Embed these two periods in a 96-slot fixture with all other totals below 8 kW.

## Report the limits

Keep peak kW separate from energy in kWh. Show kVA and demand-charge scenarios only when the required power factor, billing interval, rate and billing-period assumptions are supplied. Keep any earlier monthly maximum in the comparison. A lower forecast tomorrow does not by itself demonstrate a lower bill.

Score peak magnitude error, peak-time error and the share of days within one interval of actual peak time. Test tied peaks, staggered loads, partial coverage, cross-midnight windows and unchanged peaks after an off-peak action.

---

# 09   Let judges run independent demos

> The current active-run lookup chooses the newest run globally. Two judges should be able to advance the clock and make different decisions without affecting each other.

## Proposed run lifecycle

**Start**  Give each demo session a server-generated scope associated with its authenticated session. Resolve the current run through that scope. Seed a fresh run from a read-only fixture so judges start at the same simulated time.

**Use**  Scope every dashboard, room, forecast, optimization, history and simulation lookup. Resolve the scope from the server session before accepting a run ID. Check the expected run and clock in the same transaction as each write. Keep the existing anti-forgery checks.

**Reset**  Create the replacement run and update only that session's pointer atomically. A stale tab should refresh with a conflict. An action from a previous run must never affect the current one.

**Expire**  Propose a configurable two-hour idle lifetime for disposable demo runs. Preview cleanup counts, then remove only expired demo data in dependency order. Preserve active runs, analyst history and real device data. Test interrupted cleanup and safe reruns on disposable copies.

## Isolation test matrix

| Scenario | Expected result |
| --- | --- |
| A approves while B rejects | Different clocks, equipment states, histories and savings remain independent. |
| Two tabs in session A | Both see the same run. Competing writes produce one result and a clear refresh path. |
| A resets during B's forecast | B keeps the original issue, meter readings and proposal. |
| Session expires or server restarts | The correct run is restored or a new isolated demo begins. No fallback to another user's run. |
| Repeated reset and cleanup | Counts return to the configured retention bound. Analyst record counts and checksums stay unchanged. |

## Hosting constraint

The hosted adapter currently reads and rewrites a compressed database snapshot. Separate run IDs address ownership. They cannot eliminate contention when writers replace the same snapshot. Test simulated competing writes, stale versions and bounded retries locally. If shared hosting remains unverified, use independent local instances for judging or keep the demo single-operator.

---

# 07   Generate a weekly management report

> Give a facilities lead a concise document they can verify against the dashboard and a supporting file for analysis.

## Proposed output

| Section | What management should see |
| --- | --- |
| Scope and quality | Campus, local dates, generation time, data origin, rooms covered, expected and missing intervals, active tariff and emissions factors. |
| Executive summary | Consumption, cost, main peak, highest avoidable-load room and one evidence-backed next action. |
| Priorities | Top five rooms by avoidable cost, relevant dates, duration, equipment eligibility and the reason each was flagged. |
| Decision history | Pending, rejected, deferred, executed and recorded actions. Separate demo decisions from analyst confirmations. |
| Follow-up | Net signed change, number of complete intervals, missing data, unresolved cases and whether each measurement window has closed. |
| Evidence appendix | Timestamped peak contributions, per-room totals, method and model version, calculation notes and exclusions. |

## Implementation sequence

1. Create one read-only reporting service for a bounded date range. Resolve account scope on the server. Freeze the reporting interval, factor values, room coverage and data revision before calculating totals.
2. Generate a printable PDF and a UTF-8 CSV from that same snapshot. Use deterministic text for explanations. Offer local downloads only. Exclude credentials, recovery material, raw rejected input, unrelated tenants and unnecessary identifying fields.
3. Use a shared snapshot identifier and generation timestamp so a reviewer can reconcile the dashboard, PDF and CSV. Record late-arriving readings as a new version. Preserve the original period on every export.

## Acceptance and productivity

Test a full week, partial week, no readings, negative net savings, a repeated download, a new reading during export and a large campus. Ensure numeric cells reconcile at the precision on page 6. Check long room names, page breaks, Indian currency, time zones and formula-like room names in spreadsheet exports.

A facilities reviewer should identify the top room, the main peak and the evidence for the reported savings within one minute. Target a locally generated 100-room weekly report within five seconds on the documented test machine. Measure this before presenting it as a capability.

---

# 10   Optional natural-language analytics

> Add this only after the reporting service returns reliable numbers. The first version should answer a short list of verifiable questions without taking actions.

## What the assistant can answer

| Operator question | Data needed | Response rule |
| --- | --- | --- |
| Which lab had the most suspected waste last week? | Ranked room totals, exclusions and coverage | Show the date range, kWh, cost and coverage. Mention ties. |
| How much did we save? | Signed estimates, measurement windows and gaps | Ask for the period if unclear. Separate recorded estimates from simulated savings. |
| When is tomorrow's peak? | Issued campus demand curve and contributing rooms | Show local time, issue time and contributing rooms. State partial coverage. |
| Why was a room flagged? | Schedule, occupancy source, meter evidence and permissions | State evidence and uncertainty. Never infer who was present. |

## Architecture and operating limits

**Interpret**  Start with deterministic question templates. If an LLM is authorized later, let it propose only an allowed intent, room filter and date range. Validate them before calling predefined read-only functions. Resolve the campus from the authenticated session.

**Calculate**  The existing forecast engine, planner and reporting service own all numerical results. Restrict queries to a bounded range. Attach the snapshot ID, period and units to each answer. If data is unavailable, say which input is missing.

**Respond**  A template can render the verified answer without any provider call. An optional model may paraphrase the approved facts. Discard unsupported values and fall back to the template. No raw SQL, control tools, approval writes, account editing, automatic sending or external data transfer is planned.

## Proposed go or no-go test

Build a 50-question set with 20 lookups, 10 comparisons, 10 incomplete or ambiguous requests and 10 disallowed or unsupported requests. Require at least 90% correct intent selection, exact numerical agreement for every answer shown and zero unauthorized actions or cross-account disclosures.

Record response latency, model calls, tokens and estimated cost per answer if a provider is later chosen. No provider or paid service is assumed. If the accuracy or data boundary fails, keep the deterministic report and leave the assistant off.

---

# Verification and release decisions

> All thresholds below are proposals for local acceptance. The Phase 1 test count is historical evidence. Phase 2 has not been implemented or tested.

## What must pass

| Check | Proposed test and pass condition |
| --- | --- |
| Regression | Run the full existing suite from a clean temporary database. Preserve all Phase 1 decision, savings, privacy and timetable assertions. Pass the local frontend build. |
| Forecast | Repeat common-window evaluation. Verify all 96 targets, cutoff isolation, negative controls, fallback paths and paired score calculations. |
| Data integrity | Reconcile dashboard, export and follow-up calculations. Replay the same input twice. No duplicated readings, schedules or actions. |
| Operator flow | Complete setup, import, forecast, flag review, decision and report on desktop and mobile. Preserve user work after recoverable errors. |
| Isolation | Run 10 independent local sessions with 20 clock or decision operations each. Require zero leaked rows, lost accepted writes or unhandled server errors. |
| Performance | Test 10 and 100 rooms with 2 and 4 days of readings. Record response bytes, cold time, warm median, p95 and peak memory. Target a warm p95 under 2 seconds for a 100-room summary. |
| Failure recovery | Simulate provider timeout, unreadable PDF, old revision, stale snapshot, missing data and unavailable model. Keep the last valid result labeled with its age or explain the gap. |

## Capacity risk to address early

The earlier audit measured a 5.46 MB analyst workspace response for 100 rooms and four days. That is a prior local observation. The room-model timing table in docs/BENCHMARK.md measures a different workload.

Measure current responses first. Keep document previews and export files out of regular polling. Return a compact summary, load details on request and paginate history if needed. Aim for a summary under 1 MB before compression. Use at least 30 warm observations per case and report the hardware and fixture size.

## Stop conditions and rollback

Block a shared demo on data leakage, inconsistent totals, duplicate execution or incorrect equipment eligibility. Use existing CSV import, the original forecast path or a single isolated local demonstration when a new module misses its target. Test new schema changes and restoration on disposable copies before any migration decision.

---

# Review package and demonstration

> A reviewer should be able to follow the figures from the source document to the final report in five minutes.

## Five-minute walkthrough

| Time | Demonstration | Proof to show |
| --- | --- | --- |
| 0-1 min | Open a fresh sample campus. Preview one timetable page and correct a flagged location. | Source cell, accepted row and holiday behavior. |
| 1-2 min | Open the 24-hour analyst forecast and find the peak. | Room coverage, method, peak contributors and issue time. |
| 2-3 min | Review an empty lab and explain which loads stay protected. | Meter value, timetable, occupancy source and permissions. |
| 3-4 min | Switch explicitly to a separate simulated demo. Approve a plan and advance the clock. | A 4.0 kWh initial opportunity becomes 0.5 kWh measured after one full interval in the Phase 1 lab fixture. |
| 4-5 min | Return to the analyst fixture and download the weekly report. Close with the external benchmark. | Matching totals, gaps and a clearly scoped accuracy claim. |

## Handover checklist

- **Product lead**  Approve the core scope or smaller cut, supported timetable layouts, test campus and judging format. Confirm any future interface changes separately.
- **ML lead**  Deliver evaluation manifests, daily errors, exclusion counts, model versions and the weather promotion decision. State which result is eligible for presentation.
- **Engineering lead**  Deliver the working local build, sanitized fixtures, export examples, session tests, performance measurements and a tested fallback for each experimental component.
- **Reviewer**  Sign off on the evidence behind each public claim. Keep unresolved items in a dated issue list. Package the demo for local review. Publication is a separate decision.

## Reference map and future scope

Use the original audit sections 5, 9, 11, 12 and 15 alongside docs/PHASE_1_LOCAL_REPORT_2026-12-13.md, MODEL_CARD.md and docs/BENCHMARK.md. Start code review in backend/app/account_model.py, accounts.py, live.py, main.py, storage.py and hosted_storage.py, plus the Workspace, SetupWizard and Calendar pages.

Reserve database migration, background training, institutional identity, multi-campus access, a physical pilot and independent savings verification for Phase 3. No infrastructure purchase, GitHub change or publication is part of this report.
