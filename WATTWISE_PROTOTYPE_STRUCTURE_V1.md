# WattWise prototype structure · Version 1

Round 2 implementation plan for Team Strikers. This document describes the proposed prototype. The example readings and savings below are simulation fixtures.

## 1. Prototype scope

Build a local web application for a campus facilities operator. The operator sees a 24-hour electricity forecast, investigates unexpected after-hours demand, compares eligible actions, approves one, and tracks the energy saved as the simulation advances. The three submission deliverables are forecasting, optimization and an operations dashboard.

Use one simulated floor, three rooms, a shared clock and 15-minute intervals. Assume three contributors, one demo laptop and simulated equipment controls. Label the data source and simulation time on every operational screen. Live meters, a seven-day forecast, HVAC scheduling, reinforcement learning and multi-campus deployment are later extensions.

| Room | Scenario | Expected behavior |
| --- | --- | --- |
| Computer Lab A | Class ends at 16:00. Workstations remain on after everyone leaves. | Detect the excess load and evaluate a workstation shutdown. Preserve networking power. |
| Classroom B | The timetable says class ended, but a study group stays. | Show the schedule discrepancy and preserve occupied-room services. |
| Server Room C | Nobody is present overnight. Servers and cooling are essential. | Display overnight consumption and protect both loads. |

## 2. Architecture and repository

React reads the FastAPI backend. The backend owns the simulation clock, SQLite records, forecasts, planner and action history. The simulator is the only component that changes simulated equipment states. The same normalized readings contract can later accept a meter adapter.

### Prototype architecture diagram

![WattWise architecture showing the admin demo console and analyst accounts on one FastAPI server, inputs from BMSIT records, the simulator, keyed devices and live weather, the demo pipeline from forecasting to measured savings, data quality, the analyst workspace with occupancy sources, and SQLite storage](./WattWise_V1_Architecture.svg)

[Open the full-size diagram](./WattWise_V1_Architecture.svg)

Follow Lab A through the diagram. At 16:30 the detector has two qualifying readings. The planner compares three actions and the agent presents the evidence in Room detail. When the operator approves, FastAPI passes the decision to `actions.py` for a fresh eligibility check. A returning occupant blocks execution. If the check passes, the simulator switches off the workstations and preserves networking power. At 16:45, Action history can display the first 0.5 kWh saved. The forecast follows a parallel path to the campus overview. The diagram also shows the analyst path: a new account is set up in seven steps, each room's occupancy comes from a fresh sensor, CSV or typed count (otherwise a timetable estimate), and a room that is empty outside its schedule and drawing more than 0.15 kW above idle is flagged.

### Repository layout

```text
scenarios/                     Room inventory, schedules, weather and demo fixtures
backend/app/
  main.py                      API routes and request validation
  storage.py                   SQLite schema, queries and transactions
  simulator.py                 Seed, clock, equipment states and interval readings
  forecasting.py               Baseline, LightGBM, evaluation and saved predictions
  detection.py                 After-hours flags and timestamped evidence
  planner.py                   Feasible actions, energy estimates and ranking
  actions.py                   Approval, execution, audit trail and measurement
  agent.py                     Tool calls and evidence-based explanations
frontend/src/
  pages/                       Overview, Room Detail and Action History
  components/                  Forecast chart, evidence card and simulation controls
  api/                         Shared requests and response types
tests/                         Scenario replay and decision checks
README.md                      Setup, model training, launch and demo reset
```

## 3. Shared data contract

Use stable IDs and timezone-aware timestamps. Display campus time in Asia/Kolkata. Each meter record describes average power over the interval ending at its timestamp. Compute interval energy as average kW × 0.25 hours. Distinguish missing readings from measured zeros.

| Record | Required fields |
| --- | --- |
| Room | ID, name, room type |
| Equipment | ID, room ID, category, state, power by state, essential flag, permitted actions |
| Schedule | Room ID, start, end, activity |
| Reading | Run ID, room ID, interval end, average kW, occupant count, outdoor temperature, data quality |
| Forecast | Room ID, issue time, target interval, predicted average kW, model version |
| Recommendation | Run ID, ID, room and equipment IDs, action, evidence timestamps, alternative plans, estimated kWh, expiry, status |
| Action event | Recommendation ID, event time, operator or system, decision, outcome and reason |
| Savings interval | Run ID, action ID, interval end, reference kWh, post-action kWh |

Store anonymous occupancy counts. Seeded fixtures include simulated device telemetry for Lab A so the workstation load can be identified separately from networking power.

## 4. Forecasting, detection and optimization

1. **Generate history.** Produce several weeks of weekday and weekend activity, weather, scheduled sessions and occasional after-hours loads. Fix the demo seed. Reserve the final week for evaluation.
2. **Forecast demand.** Predict 96 intervals per room for the next day. Use the same room and time one week earlier as the baseline. Train LightGBM using available past loads, calendar features, schedules and weather forecasts. Exclude future observed occupancy and measured weather from model inputs. Report held-out mean absolute error in kW for each room and both models.
3. **Detect waste.** After a scheduled session ends, require two consecutive complete intervals with zero occupancy and demand above the configured idle threshold. Record the observed load, expected idle load, timestamps and telemetry identifying eligible equipment. Missing or stale evidence leaves the case pending investigation.
4. **Evaluate plans.** Compare leaving equipment running, switching eligible workstations off now, and deferring by one interval. Calculate energy over the same horizon for every plan. Reject actions affecting protected loads or occupied rooms. Select the feasible plan with the lowest predicted kWh. A small enumerated planner is sufficient for v1. The same objective and constraints can later be used with OR-Tools.
5. **Explain the recommendation.** The agent retrieves room state, schedule, equipment permissions and planner output. Display its reasoning as observable evidence and calculations. Use a template fallback if an LLM service is unavailable. The backend independently validates every approval.

## 5. Worked demo and savings calculation

At 16:30, Lab A has been empty for two complete intervals since its class ended. Its simulated meter reads 2.4 kW. Device telemetry attributes 2.0 kW to idle workstations and 0.4 kW to essential networking. The original equipment schedule keeps both loads on until 18:30. Assume constant load and no further occupancy during this fixture.

| Plan from 16:30 to 18:30 | Energy used | Estimated saving against original schedule |
| --- | ---: | ---: |
| Leave equipment running | 4.8 kWh | 0 kWh |
| Defer shutdown until 16:45 | 1.3 kWh | 3.5 kWh |
| Switch off eligible workstations at 16:30 | 0.8 kWh | 4.0 kWh |

On approval, recheck occupancy, freshness, equipment eligibility and expiry. Apply the action at the interval boundary and log it once. Replay the original schedule beside the approved schedule with identical occupancy and weather. At 16:45 the first completed interval should show **0.5 kWh saved in simulation**. Only after eight such intervals should the total reach 4.0 kWh. The dashboard must distinguish up-front estimated savings from savings accumulated so far.

## 6. Operator screens and API

| Screen | Information and interaction |
| --- | --- |
| Campus overview | Current demand in kW, energy today in kWh, 24-hour forecast, active flags and room selector |
| Room detail | Timestamped demand, occupancy, schedule, device eligibility, candidate plans, evidence and approve/reject controls |
| Action history | Operator decision, execution outcome, reference and post-action energy, accumulated savings |
| Demo controls | Reset to the fixed seed, advance 15 minutes and simulate a returning occupant |

| Endpoint | Contract |
| --- | --- |
| GET /overview | Simulation time, campus totals, forecast series and active recommendations |
| GET /rooms/{id} | Room history, timetable, occupancy, freshness and equipment |
| GET /recommendations/{id} | Evidence, feasible alternatives, selected action, expiry and estimated impact |
| POST /recommendations/{id}/decision | Accept approve or reject. Revalidate against current state. Return the recorded outcome on duplicate approval. |
| GET /actions | Decisions, execution results and time-indexed simulated savings |
| POST /simulation/advance | Advance one interval, generate readings, measure impact and update flags |
| POST /simulation/occupancy | Set a scenario occupancy event and invalidate affected pending actions |
| POST /simulation/reset | Start a fresh seeded run with isolated recommendations and savings |

Persist execution and its audit event together. Give each measured interval a unique action-and-time key so replaying an API request cannot double-count savings.

## 7. Team ownership and build order

| Owner | Responsibilities | First integration handoff |
| --- | --- | --- |
| Data and forecasting | Seeded scenarios, readings, forecasts and evaluation | One reproducible day of readings plus a sample forecast response |
| Backend and optimization | Storage, detection, planner, agent tools, decisions and measurement | Lab A recommendation and working approval endpoint |
| Frontend and demo | Three screens, simulation controls and walkthrough | Clickable room detail using the agreed API fixture |

1. Agree on record fields, units, timestamps and the Lab A fixture. All members use the same example.
2. Connect one simulated reading to one dashboard card through the real API.
3. Implement detection, planning, approval and subsequent meter changes. Verify the worked calculation.
4. Connect the forecasting model and show its held-out error alongside the baseline.
5. Add evidence explanations, protected-room scenarios and the returning-occupant interaction.
6. Document startup commands and rehearse from a clean reset on the presentation laptop.

## 8. Round 2 acceptance checks

- Resetting reproduces the same starting readings and clears the active run's counters.
- Every room has 96 future predictions. The evaluation records the dates used for training and testing.
- Lab A produces one actionable recommendation after two qualifying intervals. Its evidence matches the meter and schedule.
- Classroom B stays powered while occupied. Server Room C retains all essential loads.
- A new occupant or stale reading blocks pending execution and records the reason.
- Rejection preserves the reference schedule. Repeated approval creates one execution.
- The first completed interval after the example shutdown saves 0.5 kWh. Eight intervals total 4.0 kWh under the stated assumptions.
- An operator can trace every displayed saving to the action and interval records. The dashboard labels these results as simulated.

**Demo sequence:** Open the campus forecast, advance Lab A to 16:30, inspect the evidence, compare three plans, approve the workstation action, and advance to 16:45 to show the first measured simulation interval. Reset, return an occupant before approval, and show the changed decision.
