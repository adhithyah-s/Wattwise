import React, {useState} from 'react';
import {co2, fmt, inr, requestSnapshot} from '../api/client';

function download({report, text}) {
  const url = URL.createObjectURL(new Blob([text], {type: 'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'wattwise-pilot-' + report.snapshot + '.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function CampusPilot({rooms, timezone}) {
  const [fields, setFields] = useState({room: '', control: '', start: '', end: ''});
  const [snapshot, setSnapshot] = useState(null);
  const report = snapshot?.report;
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pilot = report?.pilot;
  function change(key, value) {
    setFields(old => ({...old, [key]: value, ...(key === 'room' && value === old.control ? {control: ''} : {})}));
    setSnapshot(null);
    setError('');
  }
  async function compare(e) {
    e.preventDefault();
    setBusy(true);
    setSnapshot(null);
    setError('');
    const params = new URLSearchParams(Object.entries(fields).filter(([, value]) => value));
    try {
      setSnapshot(await requestSnapshot('/account/pilot?' + params));
    } catch (ex) {
      setError(ex.message);
    } finally { setBusy(false); }
  }
  return <section className="card pilot">
    <div className="card-head"><h2>Campus pilot</h2><span className="muted">Paired meter comparison</span></div>
    <p>Choose two similar rooms before the trial. Record a switch-off in one room and leave the comparison room unchanged.</p>
    <details className="small">
      <summary>How to collect evidence</summary>
      <ol>
        <li>Add both timetables and check the tariff. Connect room devices from the dashboard.</li>
        <li>Send average kW and a headcount for both rooms at each quarter hour. Keep a separate meter export and operator log.</li>
        <li>Check that both rooms are empty. Record the actual switch-off above. Continue logging until the measurement window closes.</li>
        <li>Compare the same period in both rooms. Have facilities staff check the result against their independent records.</li>
      </ol>
    </details>
    {rooms.length < 2 ? <p role="status">Add a second room under Campus data to start a comparison.</p> :
    <form onSubmit={compare}>
      <div className="form-grid">
        {[['room', 'Switch-off room'], ['control', 'Comparison room']].map(([key, label]) =>
          <label key={key}>{label}<select required disabled={busy} value={fields[key]} onChange={e => change(key, e.target.value)}>
            <option value="">Select room</option>
            {rooms.filter(r => key !== 'control' || r.room !== fields.room).map(r =>
              <option key={r.room} value={r.room}>{r.name} ({r.room})</option>)}
          </select></label>)}
        {[['start', 'From'], ['end', 'Through']].map(([key, label]) =>
          <label key={key}>{label}<input type="date" disabled={busy} value={fields[key]} onChange={e => change(key, e.target.value)}/></label>)}
      </div>
      <p className="small muted">Dates use {timezone}. Leave both blank for the last seven days. Select up to 31 days.</p>
      <button className="primary" disabled={busy}>{busy ? 'Checking readings…' : 'Compare rooms'}</button>
    </form>}
    {error && <p role="alert" className="message bad">{error}</p>}
    {pilot && <div role="status" className="pilot-result">
      <h3>{pilot.adjusted ? 'Estimate for facilities review' : 'More evidence needed'}</h3>
      <p className="small">{report.start} – {report.end} · Intervals with both device power and occupancy</p>
      <p>{pilot.room} · {pilot.paired_device_intervals[pilot.room]} &nbsp; / &nbsp; {pilot.control} · {pilot.paired_device_intervals[pilot.control]}</p>
      {!pilot.events.length && <p>No switch-off was recorded for this room in the selected period.</p>}
      {pilot.events.map(ev => <p key={ev.time} className="small">{ev.time} · {ev.excluded || ev.intervals.length + ' complete paired intervals'}</p>)}
      {pilot.adjusted && <>
        <strong>{fmt(pilot.adjusted.kwh, 2)} kWh · {pilot.adjusted.inr == null ? 'Cost unavailable' : inr(pilot.adjusted.inr)} · {pilot.adjusted.kg == null ? 'Emissions unavailable' : co2(pilot.adjusted.kg)}</strong>
        <p className="small">The comparison room’s change is subtracted from the switch-off room’s change. A negative value means a relative increase in use. Staff must verify the meters, baseline and operator log before claiming savings.</p>
      </>}
      <div className="row-actions"><button type="button" onClick={() => download(snapshot)}>Download evidence JSON</button>
        <span className="small muted">Snapshot {report.snapshot}</span></div>
    </div>}
  </section>;
}
