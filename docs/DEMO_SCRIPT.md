# Demo script and likely questions

Run the demo **locally** (`run.bat`, http://127.0.0.1:8765). The hosted build in `deployment/` is untested, so don't use it on stage. Record a backup video of this exact run (Windows: Win + Alt + R starts and stops Xbox Game Bar recording; or use OBS).

Login: `BMSIT-DEMO-ADMIN-01` / `WattWise-Demo-2026`. Press **Reset** before you start. The clock goes to Thu 10 Dec, 16:00 IST.

## The story (about 4 minutes)

1. **Welcome → Login.** "Admin-only prototype. Server-side sessions, no student accounts."
2. **Dashboard → Overview.** Point at the live demand, energy today with ₹ and CO₂, and the actual vs forecast chart. Open **Class timetable** and **Academic calendar** for a moment: "These are the real BMSIT&M V-sem timetables and calendar, with source links. They are inputs to the model."
3. **Forecasting.** Pick Computer Lab A. Show the 80% band, the model beating the same-time-last-week baseline in every fold, and the line that says the data is simulated.
4. **Advance 15 min twice** (clock reaches 16:30). Lab A has been empty for two intervals with workstations still on (2.4 kW), so a **waste flag** appears on the Dashboard.
5. **Open the evidence.** Open the room drill-down for Lab A: the scheduled session ended at 16:00, occupancy is 0, and the meter still reads 2.4 kW.
6. **Optimization → Plan comparison.** Read the banner at the top first: "Switch off Computer Lab A workstations now: save 4.0 kWh, ₹28.80, 2.9 kg CO₂." Then scroll down: three plans over the same horizon: keep running 4.8 kWh, defer 1.3 kWh, shut down now 0.8 kWh. The planner picks shutdown, which saves an estimated 4.0 kWh. Show the 11.8% return risk and the sensitivity table, where Defer or Keep running wins when the return risk is high.
7. **Approve** (the button is in the banner). Then **Advance 15 min** eight times. The measured savings climb from 0.5 kWh after the first interval to 4.0 kWh after the eighth. Show **Action history**: each saving is traced to an action and a meter interval.
8. **Returning occupant.** Press Reset, Advance twice, then **Returning occupant (Lab A)**. In Action history the shutdown is **blocked**: "An occupant returned before execution."
9. **Server Room C** (Rooms & equipment): marked essential, so it is on the exclusion list and never switched off.
10. **What-if simulator** (Optimization → What-if simulator). Drag *Chance someone returns* to 60%. The decision changes from Shut down now to Keep running. Then show the campus business case (₹2.75 lakh a year, payback) and the peak-demand card.

## Likely questions

**Is the accuracy real?**
The meter data is simulated, and we say so on every screen. On that data the LightGBM model beats the same-time-last-week baseline in all three rolling test windows (campus MAE 0.46 vs 0.78 kW in the last one). The data is generated from the same timetable and calendar the model uses, so this shows the pipeline works, not real-world accuracy. The ingestion endpoint is ready to take real meter data; that is the next step.

**Does the ingestion endpoint change the dashboard?**
Not yet. It authenticates devices, validates, deduplicates, quarantines bad rows and stores readings, and the Data quality tab reports on them. The demo itself runs on the simulated meters (see `docs/INGESTION_TEST.md`).

**How much would a campus save?**
It is an estimate built on stated assumptions: ₹7.20/kWh (KERC HT tariff, secondary source), 0.727 kg CO₂/kWh (CEA), 40 similar labs and 150 classrooms, and teaching days from the calendar. That gives about 38,200 kWh, ₹2.75 lakh and 27.8 t CO₂ a year. The What-if simulator lets you change those assumptions live and shows the payback period. Every assumption can be changed in `backend/app/config.py`.

**Why is the biggest load untouched?**
Server Room C is marked essential on purpose. Servers and cooling must keep running, so the planner never proposes switching them off. It saves only on non-essential loads in empty rooms.

**What stops it switching off an occupied room?**
Nothing runs without an admin's approval. Before executing, the backend checks occupancy, data freshness, permissions and expiry again, and a returning occupant blocks the action.

**Is the timetable real?**
Yes. It is transcribed from BMSIT&M's published V-sem CSE and EEE PDFs, with a source link on every record. The rows that drive the demo were checked against the PDFs by a team member (see `docs/HUMAN_SPOT_CHECK.md`). *Only say this once someone has actually filled in that sheet.*

**What about privacy?**
Only aggregate occupant counts per room are accepted. Any extra field, such as a MAC address, rejects the row. No student accounts or names are stored.

**Does the design follow the requested studio style?**
It is our own interpretation. No style reference was supplied and Superdesign was not available, so we don't claim it matches.
