# WattWise Phase 2 | First local implementation report

13 December 2026 • Local working copy based on v3.0 at `d35b304` plus the existing Phase 1 changes

## Status

The first delivery covers real-world forecast evaluation, a local timetable review tool and an analyst API for campus peak demand. The interface and deployment remain unchanged. Existing Phase 1 edits were preserved. No commit, push, GitHub write or production request was made during implementation. Tests used temporary databases and generated samples. The campus database was left alone.

| Original plan | Delivered locally | Still open |
| --- | --- | --- |
| 01. University evaluation | Reproducible rolling evaluation, pinned data, paired comparison, daylight-saving sensitivity, model card and regression tests | Independent replication on additional meters before making broader claims |
| 02. PDF timetable import | Local preview, manual corrections, merge validation, conflict detection and export to the existing setup CSV format | In-app review controls, automatic handling of unfamiliar grid scans and independent accuracy testing on previously unseen real layouts |
| 05. Peak demand | A synchronized 96-interval analyst peak, contributors, partial coverage, ties, bounded what-if scenario and peak timing evaluation | User-facing presentation and site-specific billing inputs. No demand-charge saving is claimed. |

The peak work was brought forward because it uses the same forecast evaluation and interval alignment. Changes are confined to the local application backend, scripts, tests and documentation. The three items above are the first portion of the [Phase 2 plan](WattWise_Phase_2_Plan.md).

## 01. What the external evidence supports

The [UNICON evaluation](evaluation/unicon/README.md) reproduces the original 19.2% reduction in mean absolute forecast error against the weekly baseline. After requiring two complete recent days, the current analyst model recorded 15.97 kW mean absolute error versus 19.86 kW on 18,048 targets across 188 eligible days, a 19.6% reduction. On those days the older and current predictions matched exactly. The percentage changed because the stricter rule excluded 27 dates. These percentages do not measure energy savings.

**Peak timing is a limitation.** The earliest predicted daily maximum was within 15 minutes of the actual maximum on 11 of 188 days. The weekly baseline hit that window on 19 days. The model's mean timing error was 285 minutes. Avoid promising an exact switching time. The trial used a single historical university meter.

The final offline evaluation ran twice and produced identical [daily scores](evaluation/unicon/daily.csv), [summary](evaluation/unicon/summary.json) and [manifest](evaluation/unicon/manifest.json). The [model card](../MODEL_CARD.md) now separates these results from the synthetic demo.

## 02. What the importer can do

The [timetable guide](TIMETABLE_IMPORT.md) covers the two review commands and supported files. The tool never writes to a campus account. A review file is proposed first. Every row must be accepted or excluded. Corrected fields are validated again before a new CSV is written. An existing timetable can be merged when supplied to both commands. A changed source CSV requires a fresh preview.

| Input | Result |
| --- | --- |
| Three generated text layouts | 150 distinct entries matched all expected fields. |
| Generated ruled grid | Four classes matched, including a merged two-hour lab. |
| Synthetic upright and rotated scans | Each yielded five rows and the correct times. Windows OCR read LAB01 as LABOI. Unknown room validation caught the error. The review step remains essential. |
| Two published BMSIT scans | Exact file hashes selected 419 CSE and 26 EEE entries from the project’s existing transcriptions. This tests source matching and validation, not OCR accuracy. |
| Reviewed-source export exercise | Of 445 entries, 153 activities lacked a confirmed location, 12 listed several rooms and 24 had conflicting bookings. Excluding those rows left 256 accepted entries across two separate dry runs. Both passed campus setup validation. No real records were saved. |
| Encrypted and over-limit fixtures | Both were rejected without exporting a schedule. |

The 150 generated rows do not satisfy the plan's separate real-world accuracy study. A new layout, a private scan or an ambiguous room should always be reviewed before use. Public source data and optional PDF packages were placed under ignored local storage in `runtime/phase2`. Application dependencies were left unchanged. Windows OCR was verified with the optional packages in a local process because the sandbox could not load all of those packages directly.

## 05. Analyst demand API

The analyst's existing `GET /api/account/workspace` response now includes `forecast_peak`. It is null when no complete room curve exists. Otherwise it provides kW, the local start and end, UTC interval end, tie count, coverage, excluded rooms, ranked contributions and each room's forecasting method. Covered-room totals cannot silently stand in for the whole campus.

The hypothetical scenario is available only for eligible unresolved flags with fresh measured zero occupancy, scheduled rooms, switchable equipment and a current issue time. The calculation preserves idle power and uses only complete future intervals through the next class or four hours. It never issues a control command. Timetable-only estimates, dismissed flags and recorded actions are excluded.

For simultaneous room readings of 8 + 2 kW followed by 3 + 6 kW, the campus peaks at 10 kW. A 2 kW reduction in the first interval shifts the peak to the second interval at 9 kW. The resulting peak reduction is 1 kW. Both the original and shifted peak are covered by tests.

## Verification

- The complete local suite passed 137 tests in 198.61 seconds. This includes the 111 prior tests and 26 new ones. A focused final run of 30 tests passed after adding peak-time metrics. The test client emitted an existing Starlette deprecation warning.
- Two hundred randomized profiles matched an independent integer-based demand calculation. In 30 local 100-room trials the aggregation step alone took 11.7 ms median and 13.2 ms p95. These timings exclude database access, model training, HTTP transfer and rendering.
- A fresh Vite build in a temporary folder matched the existing HTML, JavaScript, CSS and icon byte for byte. The Phase 2 API fields are not yet displayed.
- The Git whitespace check passed. Windows reported line-ending warnings on previously edited files. The index remains unstaged.

## Next work

Start item 03 with one shared business-impact calculation for the dashboard and management report. Preserve signed follow-up estimates and expose missing intervals. Begin archiving issue-time weather snapshots for 04 before claiming any weather-related improvement. The remaining work includes mobile calendar access, management exports, onboarding, session isolation and optional language analytics. The in-app interface remains subject to the existing instruction to preserve the UI.
