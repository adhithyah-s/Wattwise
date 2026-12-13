# WattWise analyst forecast | UNICON meter 5

**Local evaluation, 13 December 2026.** On 188 eligible dates from one university electricity meter, the current LightGBM model averaged 15.97 kW absolute error over 18,048 quarter-hour predictions. The same-time-last-week baseline averaged 19.86 kW, a **19.6% reduction in forecast error**. The model beat last week on 105 of 188 days. This test measures prediction quality only. It provides no evidence of a percentage of power or money saved.

## Why the new percentage differs

The old calculation reproduced the audit. Requiring the latest 192 consecutive readings excluded 27 further days. **Every prediction was identical on the 188 shared dates**, with a maximum difference of 0.000 kW at application precision. The apparent improvement from 19.2% to 19.6% comes from sample selection. The model's predictive skill on those dates stayed the same.

| Protocol | Eligible days / 336 | Targets | Model MAE | Yesterday MAE | Weekly MAE | Reduction vs weekly | 95% interval for weekly minus model MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original audit, fixed UTC+10 | 215 | 20,640 | 16.21 | 17.73 | 20.06 | 19.2% | 2.18 to 5.49 kW |
| Current, fixed UTC+10 | 188 | 18,048 | 15.97 | 17.77 | 19.86 | 19.6% | 2.21 to 5.58 kW |
| Current, Melbourne clock sensitivity | 187 | 17,952 | 16.05 | 17.77 | 19.93 | 19.5% | 2.20 to 5.59 kW |

All MAEs are in kW. Percentages use unrounded metrics. The current model beat yesterday by 10.1% in aggregate on fixed-clock days but won only 93 daily comparisons. The Melbourne sensitivity interval against yesterday crosses zero. Prefer the explicitly scoped weekly comparison.

| Current model and baselines on the same 188 dates | Model | Yesterday | Weekly |
| --- | ---: | ---: | ---: |
| Pooled RMSE, kW | 23.47 | 28.04 | 29.05 |
| Mean absolute error of daily peak magnitude, kW | 26.67 | 30.86 | 30.95 |
| Mean absolute error of daily energy, kWh | 313.70 | 370.67 | 380.29 |
| Mean signed forecast minus actual, kW | +0.56 | -0.67 | +1.37 |
| Mean absolute error of peak time, minutes | 285.08 | 349.87 | 327.77 |
| Days within 15 minutes of the actual peak | 11 / 188 | 16 / 188 | 19 / 188 |

**Peak timing remains unreliable.** WattWise had a lower average timing error but fewer close hits than either baseline. Its earliest predicted maximum fell within one quarter hour of the earliest actual maximum on only 5.85% of these days. Inspect the whole demand curve and reconfirm current readings before deciding when to act. The example is one historical meter, so the result cannot quantify timing accuracy on a different campus.

## Protocol and exclusions

- Use the [UNICON public sample](https://github.com/CDAC-lab/UNICON/tree/40173d78826738e54c20fed52529a1dce3bab3f3) from La Trobe University. The project requests citation of [Moraliyage et al., HSI 2022](https://doi.org/10.1109/HSI55341.2022.9869498). Only the measured electricity field demand_kW for meter 5 enters this evaluation. The input is held in ignored local storage.
- Treat timestamps as interval ends. The fixed UTC+10 replication accepted 33,999 rows. Start at midnight on 29 January 2019. For each of 336 successive dates, train on up to 2,688 past quarter hours through the cutoff, with at least 90% coverage including the cutoff. The audit path reproduces the older model fit. The current path calls the analyst model directly. Use no timetable, weather or occupancy data.
- Compare the following 96 intervals with the observations 24 and 168 elapsed hours earlier. Require complete outcomes and both baselines. The evaluation considers outcome availability for scoring eligibility only. It trains with no data after the cutoff. These coverage numbers describe the benchmark, not operational uptime or availability of the application's separate weekly fallback.
- The fixed-clock exclusions are mutually exclusive, in check order. One day lacked the issue reading, one had below 90% training coverage, 51 lacked complete outcomes, 31 lacked a complete daily reference and 37 lacked a complete weekly reference. A further 27 failed the current contiguous-history rule.
- The source timestamps omit timezone offsets. A second interpretation applies Australia/Melbourne civil time, excludes four ambiguous and four nonexistent timestamps, and skips both clock-change dates. Baselines still use elapsed hours.
- Error intervals use 10,000 paired whole-day bootstrap draws with seed 20261213. They describe within-sample uncertainty. Serial dependence between successive days, a single meter and the exclusion of incomplete days limit generalization. Peak magnitude and timing are scored separately. Timing uses the absolute distance in minutes between the first maxima within each 96-slot forecast horizon.

## Reproduction

From the repository root, run `.\.venv\Scripts\python.exe -B -m scripts.evaluate_unicon`. Add `--download` on a machine missing the sample to fetch the pinned public CSV. The script checks its SHA-256 before fitting. Use `--output runtime/phase2/check` for an independent run. The default output directory is this folder.

- [Manifest](manifest.json) records input revision, hashes, parameters, clock assumptions and library versions.
- [Daily scores and exclusions](daily.csv) includes one line per candidate date and clock. Blank scores denote unavailable comparisons.
- [Aggregate metrics](summary.json) includes matched dates, paired bootstrap bounds, win counts and both baseline comparisons.
- [Evaluation tests](../../../tests/test_unicon.py) cover leakage, held-out scoring, clock transitions, incomplete days, checksums and reconciliation. They use synthetic data and the saved results, with no network dependency.
