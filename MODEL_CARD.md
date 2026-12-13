# Model card: WattWise day-ahead room demand forecaster

**Version:** `lightgbm-v2-timetable-calendar`. One LightGBM regressor per room, plus 10th and 90th percentile quantile models for an 80% prediction interval.

## Intended use
WattWise forecasts the next 96 fifteen-minute intervals (24 h) of average power (kW) per room. The forecast is used to plan operations and to flag intervals where load above idle is expected while the timetable schedules no use ("predicted waste"). It is not for billing or safety-critical control. Every action needs admin approval.

## Inputs (all known at issue time)
- Weekday and time of day.
- `timetable_scheduled`: from the verified BMSIT&M timetable for timetable rooms, or the labelled demo scenario schedule.
- `instructional_day` and `assessment_day`: from the verified B.E. V semester calendar.
- `temperature_forecast`: simulated.
- `load_week_ago`: observed load in the same room at the same time one week earlier.

Observed occupancy and measured weather are **never** inputs. The test `test_no_leakage_from_observed_data` changes both, and also inserts "future" readings, and checks that the predictions are identical.

## Training and evaluation data
There are seven weeks of **synthetic** 15-minute data. Week 1 provides lags only. Training uses weeks 2–6 and the final week is held out. Rolling-origin evaluation uses the last three weeks: each test week is forecast by a model trained only on earlier weeks. The baseline is seasonal-naive (same room, same time last week).

Run `python -m unittest tests.test_improvements -v`, or open the Forecasting page, to reproduce the metrics. They are computed when the server starts and are never hard-coded. Reported metrics are MAE, RMSE, CV-RMSE and sMAPE per room, each against the baseline, plus campus-total metrics for each fold and the empirical coverage of the 80% interval.

## Ablation
The evaluation also retrains each room's model without `timetable_scheduled`, `instructional_day` and `assessment_day`, using the same weeks and parameters. On the held-out week, campus MAE rises from 0.46 to 0.66 kW and CV-RMSE from 10.5% to 18.6%. The weekly baseline scores 0.78 kW and 22.1%. Server Room C has no schedule, and its error does not change. The Forecasting page shows this ablation, which is computed at start-up.

## Known limits and risks
- **Circularity.** The synthetic load is generated from the same timetable, calendar and temperature functions that the model uses as features. Seeded noise, random "left-on" behaviour and occasional unmodelled spikes are added, but the errors still mostly measure how well the model recovers the generator. Real-world accuracy is unknown until it is evaluated on metered data (via `/api/ingest/readings`) or a public dataset such as Building Data Genome 2.
- **Interval calibration.** Raw quantile intervals cover about 70–78% against a nominal 80%. Since v3.1, split-conformal calibration on the week before the held-out week widens them. Calibrated coverage is about 75–84%.
- **Calendar.** Only the B.E. V semester calendar is imported. Other programmes' holidays and exams are not modelled. Semester-end exam dates are not printed in the source.
- **Rooms.** There are 7 rooms. Four use verified timetables and three are demo scenarios. Equipment ratings are assumptions.
- **Failure modes.** Unannounced events, such as a guest lecture or a power cut, are not represented. A missing lag (a week-old gap) leaves the model running on calendar and timetable alone.
- **Explanations.** TreeSHAP contributions need native LightGBM, so they are unavailable in the exported hosted model.

## Planner (optimization)
The planner enumerates three plans: shut down now, defer 15 min and keep running. Each is scored by **expected cost**: expected kWh × tariff, plus P(someone returns to switched-off equipment) × comfort penalty. The return probability comes from the room's history and is Laplace-smoothed. The enumeration is exact, which is enough for three plans per room. Since v3.2, coupled multi-room scheduling is solved with OR-Tools CP-SAT (*Optimization → Campus schedule*). It uses a staff-capacity constraint per 15-minute slot and an optional time-of-day surcharge. Hard constraints, applied before scoring and re-checked on the backend at approval, are:
- the room is unoccupied;
- the equipment is non-essential;
- the equipment has shutdown permission;
- the evidence is fresh;
- the recommendation has not expired.

The `sensitivity` table shows that each of the three plans wins under different return behaviour.

## External analyst evaluation

The separate analyst model in `backend/app/account_model.py` was evaluated on one [UNICON university meter](https://github.com/CDAC-lab/UNICON) from La Trobe University. Across 188 eligible days and 18,048 predictions, mean absolute error was 15.97 kW against 19.86 kW for the previous week. The 19.6% reduction concerns forecast error only. The earlier audit reproduced at 19.2% across 215 days. All shared predictions matched exactly. The difference comes from excluding days with gaps in the latest 192 readings.

See the [reproducible benchmark and limitations](docs/evaluation/unicon/README.md) for the paired day-level intervals, clock sensitivity, method and daily results. The first daily peak was within 15 minutes of the actual peak on only 11 of 188 days, compared with 19 days for the weekly baseline. Use the curve for planning and verify current conditions. Data from [Moraliyage et al., HSI 2022](https://doi.org/10.1109/HSI55341.2022.9869498).
