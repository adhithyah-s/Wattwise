# Campus pilot · two rooms and a recorded switch-off

The pilot estimates a change over recorded quarter hours. The demo's annual figure, the historical La Trobe replay and the local load test are separate evidence. None establishes savings at this campus.

## Before collection

1. Use an analyst account. Add two similar rooms with distinct meters, accurate timetables, holidays, equipment permissions, local time zone, tariff and emissions factor. Keep room codes stable.
2. Before seeing results, write down the room pair, trial dates, planned intervention, exclusions and who will check the records. Retain the original meter exports, operator log and the timetable version. Use aggregate headcounts only.
3. Choose a comparison room with similar historical demand and use. Compare equivalent days before the trial. Record unusual events such as maintenance or exams. If the two rooms move differently even before intervention, choose a better comparison.
4. From **Dashboard → Connect a room meter or occupancy counter**, set up each room's feed. Send average kW for the completed quarter and the headcount at its end. Use ISO timestamps with offsets at :00, :15, :30 and :45. The existing route is `POST /api/campus/readings`. A sample body is shown below. Use the device integration configured for the matching room.

```json
{"interval_end":"2026-12-14T17:00:00+05:30","kw":2.2,"occupants":0}
```

## During the trial

- Check the room and confirm actual use with facilities staff. Leave the comparison room as it normally operates. Keep the feeds running for both rooms before the decision and throughout the follow-up.
- After an authorized switch-off, use **Optimization → I switched it off**. WattWise records the decision. A human operates the equipment. Retain the exact decision timestamp from the app and record any returns or later changes.
- The follow-up ends at the next class, another switch-off in the room or four hours, whichever comes first. Only complete 15-minute intervals after the decision count. Do not fill missing readings with zero.
- Open **Optimization → Campus pilot**. Select the switch-off room, comparison room and dates in campus time. The default is seven dates ending today. Include the entire window, up to 31 dates. Click **Compare rooms**, then **Download evidence JSON**.

The comparison requires matched device power and occupancy at the baseline and every included quarter hour. A manual or CSV override cannot establish that evidence. The app excludes windows with missing or stale evidence, occupied or scheduled samples, or a recorded overlapping intervention in the comparison room. It withholds the aggregate if any selected switch-off is incomplete. Correct the source or report the exclusion. Do not discard failed cases to improve the result.

## Read the estimate

For each paired interval the energy estimate in kWh is

```
((switch_off_baseline_kW - switch_off_interval_kW)
 - (comparison_baseline_kW - comparison_interval_kW)) × 0.25
```

The app preserves increases in demand and prices each quarter using the applicable campus factors. A missing rate can leave cost or carbon unavailable. The report's `follow_up.net` is the unadjusted change. Use `pilot.adjusted` for the paired estimate. A meter labeled Device establishes the input route only. Physical provenance, meter calibration and conditions between samples require independent checks.

**Synthetic example.** One lab drops from 2.2 to 0.2 kW over four hours. The comparison room drops from 2.0 to 1.5 kW. Subtract its 2 kWh drop from the lab's 8 kWh drop to obtain 6 kWh. The fixture uses ₹8/kWh and 0.71 kg CO₂/kWh, so the result is ₹48 and 4.26 kg CO₂. This is a software test.

## Reconcile against independent records

Keep these files in an approved private location outside version control. Copy the blank headers in [meter.csv](../examples/pilot/meter.csv) and [pairs.csv](../examples/pilot/pairs.csv).

- **meter.csv** contains independent quarter-hour readings for both rooms including the baseline. Use `room,interval_end,kw,occupants,scheduled,intervention`. Use 0 or 1 for scheduled and intervention. Enter 0 for both baseline interventions. Enter 1 for treated follow-up slots only when the independent operator log confirms the action. A missing observation remains missing.
- **pairs.csv** contains `room,control,decision_time`, one row per switch-off. Use the exact decision timestamp, including offset, identified in the snapshot and checked against the operator log.
- Save the downloaded report as `pilot.json`. Run the following from the cloned project root, substituting the actual private paths.

```powershell
python -m scripts.score_pilot pilot.json meter.csv pairs.csv
```

A successful comparison returns `review_required` and `verified: false`. A mismatch, incomplete window or insufficient evidence must be investigated. The snapshot hash checks consistency and provides a reference ID. It does not authenticate the underlying meter. Have an independent facilities reviewer confirm the installation, baseline trends, usage conditions, tariff dates, interruptions, missing periods and comparison choice. Retain their decision and scope alongside the source records. Report the dates, rooms, eligible and excluded observations and signed result. Any campus-wide annual extension remains a scenario with its own assumptions.
