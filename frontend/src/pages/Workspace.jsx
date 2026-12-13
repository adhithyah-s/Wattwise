import React, {useEffect, useState} from 'react';
import {fmt, inr, co2, request, go, askPassword} from '../api/client';
import {PasswordPrompt} from '../components/ConfirmPassword';
import {LineChart, BarChart} from '../components/charts';
import {CampusForm} from './Accounts';
import {DeviceConnections, SignalTable} from './DeviceConnections';
import CampusPilot from './CampusPilot';
import {WeatherSummary} from './OutdoorWeather';

const NAV = [['/dashboard', 'Dashboard'], ['/forecasting', 'Forecasting'], ['/optimization', 'Optimization']];
const STATUS_TONE = {'In use': 'info', 'Class time': 'info', 'Wasting power': 'warn', 'Check: no schedule': 'warn', 'Empty, idle': 'good', 'No power reading': '', 'No people count': ''};

function useClock(timezone) {
  return {
    time: iso => iso ? new Date(iso).toLocaleTimeString('en-GB', {timeZone: timezone, hour: '2-digit', minute: '2-digit'}) : '–',
    stamp: iso => iso ? new Date(iso).toLocaleString('en-GB', {timeZone: timezone, weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'}) : '–',
    date: iso => iso ? new Date(iso).toLocaleDateString('en-GB', {timeZone: iso.length === 10 ? 'UTC' : timezone, weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'}) : '–',
  };
}

export function AnalystWorkspace({admin, path, signOut}) {
  const [data, setData] = useState(null), [error, setError] = useState('');
  const generation = React.useRef(0);
  const refresh = async () => {
    const current = ++generation.current;
    const next = await request('/account/workspace');
    if (current === generation.current) { setData(next); setError(''); }
  };
  useEffect(() => {
    let active = true, timer;
    async function poll() {
      const current = ++generation.current;
      try {
        const next = await request('/account/workspace');
        if (active && current === generation.current) { setData(next); setError(''); }
      } catch (e) { if (active && current === generation.current) setError(e.message); }
      finally { if (active && path !== '/setup') timer = setTimeout(poll, 30000); }
    }
    poll();
    return () => { active = false; clearTimeout(timer); };
  }, [admin.campus_id, path]);
  if (!data) return <p className="loading" role="status">{error || 'Loading your campus…'}</p>;
  const edit = path === '/setup';
  const page = path === '/forecasting' ? 'forecasting' : path === '/optimization' ? 'optimization' : 'dashboard';
  return <div className="app">
    <header className="taskbar">
      <a className="brand" href="#/dashboard"><span className="mark" aria-hidden="true"/>WattWise</a>
      <nav aria-label="Primary">{NAV.map(([url, title]) => <a key={url} href={'#' + url} aria-current={!edit && path === url ? 'page' : undefined}>{title}</a>)}</nav>
      <details className="utility account-menu"><summary>{admin.name} <span aria-hidden="true">▾</span></summary>
        <div className="account-popup"><p className="small"><b>{admin.name}</b><br/><span className="muted">{admin.campus_id.toLowerCase()}</span><br/><span className="muted">{admin.role}</span></p>
          <a href="#/setup" onClick={e => e.currentTarget.closest('details').open = false}>Campus data <span className="muted small">(password)</span></a><button className="ghost" onClick={signOut}>Log out</button></div></details>
    </header>
    <PasswordPrompt/>
    {edit ? <CampusDataPage d={data} refresh={refresh} admin={admin} signOut={signOut}/> :
      <main className="page">
        {error && <p role="alert" className="message bad">Could not refresh. Showing the last loaded data. {error}</p>}
        <div className="page-head"><div><p className="eyebrow">{data.setup.campus}</p>
          <h1>{{dashboard: 'Campus dashboard', forecasting: '24-hour forecast', optimization: 'Waste and actions'}[page]}</h1></div>
          <p className="small muted">{data.setup.timezone} · <a href="#/setup">Edit campus data</a></p></div>
        {page === 'forecasting' ? <Forecast d={data}/> : page === 'optimization' ? <Optimize d={data} refresh={refresh}/> : <Dashboard d={data} refresh={refresh}/>}
      </main>}
  </div>;
}

function GettingStarted({items}) {
  const left = items.filter(i => !i.done);
  if (!left.length) return null;
  return <section className="card getting-started"><h2>Getting started · {items.length - left.length} of {items.length} done</h2>
    <p className="small muted">Finish these to get the most from WattWise. Each one unlocks more of the dashboard.</p>
    <ul className="steps-list">{items.map(i => <li key={i.key} className={i.done ? 'done' : ''}><span aria-hidden="true">{i.done ? '✓' : '○'}</span>
      {i.done ? i.label : <a href={i.key === 'power' ? '#/dashboard' : '#/setup'} onClick={i.key === 'power' ? e => { e.preventDefault(); document.getElementById('rooms-now')?.scrollIntoView({behavior: 'smooth'}); } : undefined}>{i.label}</a>}</li>)}</ul>
  </section>;
}

function Dashboard({d, refresh}) {
  const c = useClock(d.setup.timezone);
  const wasting = d.flags.filter(f => !f.action).length;
  return <>
    <GettingStarted items={d.checklist}/>
    <div className="stats">
      <div className="stat"><span className="stat-label">Open waste flags</span>
        <span className="stat-value">{wasting}</span><span className="stat-note">{wasting ? <a href="#/optimization">See what to switch off →</a> : 'Nothing to act on right now'}</span></div>
      <div className="stat"><span className="stat-label">Energy recorded</span><span className="stat-value">{fmt(d.kwh, 3)}<small> kWh</small></span>
        <span className="stat-note">{d.history.first ? c.date(d.history.first) + ' to ' + c.date(d.history.last) : 'No readings yet'}</span></div>
      <div className="stat"><span className="stat-label">Estimated cost</span><span className="stat-value">{inr(d.cost)}</span><span className="stat-note">at ₹{d.setup.tariff}/kWh</span></div>
      <div className="stat"><span className="stat-label">Estimated emissions</span><span className="stat-value">{co2(d.co2)}</span><span className="stat-note">at {d.setup.emissions} kg CO₂/kWh</span></div>
    </div>
    <RoomsNow d={d} refresh={refresh}/>
    <section className="card"><h2>Campus weather</h2>{d.current_weather ? <><WeatherSummary value={d.current_weather} timezone={d.setup.timezone}/>
      <p className="small muted">{d.current_weather.source === 'Manual' ? 'Manual reading. Set the campus location in Edit campus data for automatic updates.' :
        d.weather_failed ? 'Weather refresh unavailable. Showing the last available reading.' : 'Open-Meteo updates about every 15 minutes while you use the dashboard.'}</p></> :
      <p><a href="#/setup">Set your campus location</a> to see live weather here.</p>}</section>
    <SignalTable rows={d.signals.map(s => ({...s, room: (d.rooms_now.find(r => r.room === s.room) || {}).name || s.room}))} timezone={d.setup.timezone}/>
    <DeviceConnections rooms={d.tables.rooms} devices={d.devices} refresh={refresh} open={d.setup.occupancy_mode === 'sensor' && !d.devices.length}/>
    <CampusData d={d}/>
  </>;
}

function RoomsNow({d, refresh}) {
  const c = useClock(d.setup.timezone);
  const [entry, setEntry] = useState({}), [message, setMessage] = useState({}), [busy, setBusy] = useState('');
  async function save(room) {
    const e = entry[room] || {};
    if (!/^\d+$/.test(e.occupants || '')) { setMessage(m => ({...m, [room]: 'Enter a whole number of people.'})); return; }
    if (e.kw && !(Number(e.kw) >= 0)) { setMessage(m => ({...m, [room]: 'Enter power as a number of kW.'})); return; }
    setBusy(room);
    try {
      await request('/account/rooms/count', {room, occupants: Number(e.occupants), ...(e.kw ? {kw: Number(e.kw)} : {})});
      setEntry(x => ({...x, [room]: {}})); setMessage(m => ({...m, [room]: 'Saved.'})); await refresh();
    } catch (err) { setMessage(m => ({...m, [room]: err.message})); } finally { setBusy(''); }
  }
  const note = {timetable: 'For rooms with a timetable, counts default to capacity during class and zero outside class or on holidays. A measured count takes priority for 30 minutes.',
    sensor: 'Connect a counter below or type a count here. Sensors should send counts at least every 30 minutes, even if unchanged.',
    csv: 'People counts come from your uploaded readings. You can also type a count here.'}[d.setup.occupancy_mode];
  return <section className="card" id="rooms-now"><div className="card-head"><h2>Rooms right now</h2><a className="small" href="#/setup">Change the occupancy source</a></div>
    <p className="small muted">{note} Readings stay current for 30 minutes. Enter average power for the last completed 15-minute interval.</p>
    <div className="scroll"><table className="rooms-now"><thead><tr><th>Room</th><th>Status</th><th>Power now</th><th>People now</th><th>Class now?</th><th>Set count now</th></tr></thead>
      <tbody>{d.rooms_now.map(r => {
        const e = entry[r.room] || {};
        return <tr key={r.room}>
          <td className="left"><b>{r.name}</b><br/><span className="small muted">{r.type} · seats {r.capacity}</span></td>
          <td><span className={'status ' + (STATUS_TONE[r.status] || '')}>{r.status}</span></td>
          <td>{r.kw == null ? <span className="muted">—</span> : <><b>{fmt(r.kw, 2)} kW</b><br/><span className="small muted">idle {fmt(r.idle_kw, 2)} · {c.time(r.kw_time)}</span></>}</td>
          <td>{r.occupants == null ? <span className="muted">Awaiting data</span> : <><b>{r.occupants}</b><br/><span className="small muted">{r.occupancy_source}{r.basis ? ' · ' + r.basis : ''}</span></>}</td>
          <td>{r.closed_day ? 'Closed: ' + r.closed_day : !r.has_schedule ? <span className="muted">No schedule</span> : r.class_now ? 'Yes' : 'No'}</td>
          <td><form className="count-form" onSubmit={ev => { ev.preventDefault(); save(r.room); }}>
            <input aria-label={'People in ' + r.name} type="number" min="0" step="1" placeholder="People" value={e.occupants || ''} onChange={ev => setEntry(x => ({...x, [r.room]: {...e, occupants: ev.target.value}}))}/>
            <input aria-label={'Power in kW for ' + r.name + ' (optional)'} type="number" min="0" step="any" placeholder="kW (optional)" value={e.kw || ''} onChange={ev => setEntry(x => ({...x, [r.room]: {...e, kw: ev.target.value}}))}/>
            <button disabled={busy === r.room}>{busy === r.room ? 'Saving…' : 'Set count now'}</button></form>
            {message[r.room] && <span role="status" className="small"> {message[r.room]}</span>}</td></tr>;
      })}</tbody></table></div></section>;
}

function Table({head, rows, empty, limit}) {
  if (!rows.length) return <p className="small muted">{empty}</p>;
  const shown = limit ? rows.slice(0, limit) : rows;
  return <><div className="scroll tall"><table><thead><tr>{head.map(h => <th key={h}>{h}</th>)}</tr></thead>
    <tbody>{shown.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v ?? '—'}</td>)}</tr>)}</tbody></table></div>
    {limit && rows.length > limit && <p className="small muted">Showing the latest {limit} of {rows.length.toLocaleString()} rows.</p>}</>;
}

function CampusData({d}) {
  const c = useClock(d.setup.timezone);
  const name = id => (d.rooms_now.find(r => r.room === id) || {}).name || id;
  const yes = v => String(v).toLowerCase() === 'true' ? 'Yes' : 'No';
  const groups = {};
  for (const s of d.tables.timetable || []) {
    const k = [s.room, s.start, s.end, s.subject || 'Class'].join('|');
    (groups[k] = groups[k] || {...s, days: []}).days.push(s.weekday.slice(0, 3));
  }
  const sections = [
    ['Rooms', d.rooms_now.length, <Table head={['Room', 'Type', 'Seats', 'Idle power']} empty="No rooms yet."
      rows={d.rooms_now.map(r => [r.name, r.type, r.capacity, fmt(r.idle_kw, 2) + ' kW'])}/>],
    ['Equipment', (d.tables.equipment || []).length, <Table head={['Room', 'Item', 'Power', 'Can switch off', 'Always on']} empty="No equipment listed. Add it under Edit campus data so WattWise can suggest what to switch off."
      rows={(d.tables.equipment || []).map(e => [name(e.room), e.equipment, fmt(Number(e.current_kw), 2) + ' kW', yes(e.shutdown_permitted), yes(e.essential)])}/>],
    ['Class schedule', (d.tables.timetable || []).length, <Table head={['Room', 'Days', 'Hours', 'Class']} empty="Without a schedule, a measured count of zero is needed to flag an empty room."
      rows={Object.values(groups).map(g => [name(g.room), g.days.join(' '), g.start + '–' + g.end, g.subject || 'Class'])}/>],
    ['Holidays and calendar', (d.tables.calendar || []).length, <Table head={['Date', 'Event', 'Type']} empty="No holidays listed."
      rows={(d.tables.calendar || []).slice().sort((a, b) => a.date.localeCompare(b.date)).map(e => [c.date(e.date), e.event, e.type])}/>],
    ['Meter and people readings', (d.tables.readings || []).length, <Table limit={50} head={['Interval end', 'Room', 'Power', 'People', 'Source']} empty="No readings yet. Connect a room key, upload a readings CSV, or type a kW value with Set count now."
      rows={(d.tables.readings || []).map(r => [c.stamp(r.interval_end), name(r.room), r.kw ? fmt(Number(r.kw), 2) + ' kW' : '—', r.occupants ?? '—', r.source])}/>],
    ['Weather forecast', (d.tables.weather || []).length, <Table limit={24} head={['Time', 'Temperature']} empty="No forecast yet. Set your campus location to get one."
      rows={(d.tables.weather || []).map(w => [c.stamp(w.forecast_time), fmt(Number(w.temperature_c), 1) + ' °C'])}/>],
  ];
  return <section className="card"><h2>Your campus data</h2><p className="small muted">Everything saved for this campus. Change it under <a href="#/setup">Edit campus data</a>.</p>
    {sections.map(([title, count, body]) => <details key={title} className="data-section"><summary>{title} <span className="muted">({count.toLocaleString()})</span></summary>{body}</details>)}
  </section>;
}

function Forecast({d}) {
  const c = useClock(d.setup.timezone);
  const totals = d.forecast_totals;
  const modelled = d.forecast_rooms.filter(r => r.method === 'LightGBM');
  const covered = d.forecast_rooms.filter(r => r.slots === 96);
  const partial = covered.length < d.forecast_rooms.length;
  const weekly = covered.length - modelled.length;
  if (!d.forecast_series.length) return <section className="card"><h2>More meter readings needed</h2>
    <p>Each model needs 192 consecutive quarter-hour readings through the latest campus reading. A complete set of matching intervals from last week can provide a baseline sooner.</p>
    <p>Upload older readings under <a href="#/setup">Campus data</a> or connect your meters. The forecast appears automatically.</p></section>;
  const start = d.forecast_issued;
  const series = [{key: 'model', label: partial ? 'Forecast (covered rooms)' : 'Forecast (all rooms)', color: '#257de0'}];
  if (modelled.length && d.forecast_series.some(p => p.baseline != null))
    series.push({key: 'baseline', label: 'Same time last week', color: '#f47230', dash: true});
  return <>
    {partial && <p role="status" className="message">This forecast covers {covered.length} of {d.forecast_rooms.length} rooms. Totals exclude rooms without enough readings.</p>}
    <div className="stats">
      <div className="stat"><span className="stat-label">Forecast energy, 24 h</span><span className="stat-value">{fmt(totals.kwh, 2)}<small> kWh</small></span><span className="stat-note">{inr(totals.cost_inr)} · {co2(totals.co2_kg)}</span></div>
      <div className="stat"><span className="stat-label">Starts after</span><span className="stat-value">{c.time(start)}</span><span className="stat-note">{c.date(start)} · latest reading</span></div>
      <div className="stat"><span className="stat-label">Method</span><span className="stat-value small-value">{modelled.length ? (weekly ? 'Mixed' : 'LightGBM') : 'Weekly baseline'}</span>
        <span className="stat-note">{modelled.length} modelled · {weekly} using last week</span></div>
    </div>
    <section className="card"><h2>{partial ? 'Demand for covered rooms' : 'Campus demand forecast'}</h2>
      <LineChart points={d.forecast_series} unit="kW" label="Demand for the 24 hours after the latest reading" clock={c} series={series}/>
      {Date.parse(start) + 86400000 <= Date.now() && <p role="status">This forecast period has ended. Add recent readings to forecast a later period.</p>}
      <p className="small muted">Each point is a 15-minute interval in {d.setup.timezone}. LightGBM uses the calendar, timetable and past room demand. Outdoor weather is shown separately on the dashboard.</p></section>
    <section className="card"><h2>By room</h2>
      <Table head={['Room', 'Method', 'Forecast energy', 'Cost', 'Peak', 'Error (MAE) model / baseline']} empty=""
        rows={d.forecast_rooms.map(r => [r.name, r.method || 'Needs more readings', r.kwh == null ? '—' : fmt(r.kwh, 2) + ' kWh', r.cost_inr == null ? '—' : inr(r.cost_inr),
          r.peak_kw == null ? '—' : fmt(r.peak_kw, 2) + ' kW at ' + c.time(r.peak_time),
          r.mae_model == null ? '—' : fmt(r.mae_model, 2) + ' / ' + (r.mae_baseline == null ? '—' : fmt(r.mae_baseline, 2)) + ' kW'])}/>
      <p className="small muted">Mean absolute error (MAE) uses recent readings held out of training. The comparison uses demand at the same time one week earlier, or one day earlier if the weekly reading is missing.</p></section>
  </>;
}

function Optimize({d, refresh}) {
  const c = useClock(d.setup.timezone);
  const [busy, setBusy] = useState(''), [error, setError] = useState('');
  const hasReadings = d.actions.some(a => a.intervals > 0);
  const week = d.waste_week.filter(w => w.kwh > 0);
  const weekTotal = week.reduce((a, w) => a + w.kwh, 0);
  async function decide(f, decision) {
    setBusy(f.room); setError('');
    try {
      await request('/account/actions', {room: f.room, decision, interval_end: f.interval_end_utc,
        reading_revision: f.reading_revision, equipment: decision === 'switched_off' ? f.switch_off.map(s => s.equipment) : []});
      await refresh();
    } catch (e) {
      setError(e.message);
      if (e.status === 409) await refresh().catch(err => setError(err.message));
    } finally { setBusy(''); }
  }
  return <>
    {error && <p role="alert" className="message bad">{error}</p>}
    <div className="stats">
      <div className="stat"><span className="stat-label">Net meter savings (est.)</span><span className="stat-value">{hasReadings ? fmt(d.savings.measured_kwh, 2) : '—'}<small> kWh</small></span>
        <span className="stat-note">{hasReadings ? inr(d.savings.measured_inr) + ' · ' + co2(d.savings.measured_co2_kg) : 'No complete follow-up readings yet'}</span></div>
      <div className="stat"><span className="stat-label">Switch-offs recorded</span><span className="stat-value">{d.actions.filter(a => a.decision === 'switched_off').length}</span>
        <span className="stat-note">{d.actions.filter(a => a.status === 'Measuring' || a.status.startsWith('Waiting')).length} still being measured</span></div>
      <div className="stat"><span className="stat-label">Waste in the last 7 days</span><span className="stat-value">{fmt(weekTotal, 1)}<small> kWh</small></span><span className="stat-note">{inr(weekTotal * d.setup.tariff)}</span></div>
    </div>
    {d.flags.length ? d.flags.map(f => <section key={f.room} className="card flag-card">
      <div className="card-head"><h2>{f.name} · {f.action ? 'Reviewed reading' : f.occupancy_source === 'Timetable estimate' ? 'Estimated empty' : 'Zero people reported'}</h2>
        {f.action ? <span className="status good">{f.action.decision === 'dismissed' ? 'Marked not waste' : 'Switch-off recorded'}</span> : <span className="status warn">{f.switch_off.length ? 'Act now' : 'Review only'}</span>}</div>
      <p className="lede-sm"><b>{fmt(f.kw, 2)} kW</b> at {c.time(f.interval_end)}, against an idle level of {fmt(f.idle_kw, 2)} kW. That extra {fmt(f.excess_kw, 2)} kW costs about <b>{inr(f.hourly_inr)} every hour</b>.</p>
      {!f.action && (f.switch_off.length ? <p>Check the room and confirm what is running before switching off {f.switch_off.map(s => s.equipment + ' (' + fmt(s.kw, 2) + ' kW)').join(', ')}. Always-on equipment stays on.</p> :
        <p className="small muted">No switchable equipment is listed for this room. Check the inventory under Campus data.</p>)}
      <p className="small muted">No class is scheduled now{d.rooms_now.find(r => r.room === f.room)?.has_schedule ? '' : ' (this room has no schedule)'}. Occupancy source · {f.occupancy_source}. Estimated excess in the recorded interval · {fmt(f.potential_kwh, 2)} kWh, {inr(f.potential_inr)}, {co2(f.potential_co2_kg)}.</p>
      {f.action ? <p className="small">Recorded at {c.time(f.action.decided)}. {f.action.decision === 'switched_off' ? 'Full intervals are compared until ' + c.time(f.action.until) + '.' : ''}</p> :
        <div className="flag-actions"><button className="primary" disabled={!!busy || !f.switch_off.length} onClick={() => decide(f, 'switched_off')}>{busy === f.room ? 'Saving…' : 'I switched it off'}</button>
          <button disabled={!!busy} onClick={() => decide(f, 'dismissed')}>Not waste (keep it on)</button>
          <span className="small muted">WattWise can’t switch equipment itself. Switch it off in the room, then record it here to measure the saving.</span></div>}
    </section>) : <section className="card"><h2>Nothing to switch off right now</h2>
      <p>A room shows up here when it is outside its class schedule (or on a holiday), nobody is in it, and its latest power reading, from the last 30 minutes, is more than 0.15 kW above its idle level.</p>
      <ul className="small">{d.rooms_now.map(r => <li key={r.room}><b>{r.name}</b>: {r.status.toLowerCase()}{r.kw == null ? ' (send a power reading to check this room)' : ''}{!r.has_schedule ? ', no schedule' : r.class_now ? ', class in progress' : ''}</li>)}</ul></section>}
    <CampusPilot rooms={d.rooms_now} timezone={d.setup.timezone}/>
    <section className="card"><h2>Action history</h2>
      <Table head={['Recorded', 'Room', 'Decision', 'Equipment', 'Net savings (est.)', 'Status']} empty="Nothing recorded yet. When a room is flagged, switch the equipment off and press “I switched it off”."
        rows={d.actions.map(a => [c.stamp(a.decided), a.name, a.decision === 'switched_off' ? 'Switched off' : 'Not waste', a.equipment.join(', ') || '—',
          a.intervals ? fmt(a.measured_kwh, 2) + ' kWh · ' + inr(a.measured_inr) : '—',
          a.status + (a.missing_intervals ? ' · ' + a.missing_intervals + ' missing' : '')])}/>
      <p className="small muted">Estimates compare full 15-minute intervals with pre-action power. Increases reduce savings. Missing intervals are excluded. Measurement ends at the next class, switch-off or four hours. Other changes in demand may affect the estimate.</p></section>
    <section className="card"><div className="card-head"><h2>Waste in the last 7 days</h2><span className="muted small">{fmt(weekTotal, 1)} kWh · {inr(weekTotal * d.setup.tariff)} · {co2(weekTotal * d.setup.emissions)}</span></div>
      <p className="small muted">Includes intervals more than 0.15 kW above idle outside scheduled use with zero reported or estimated occupants. Excludes intervals marked as not waste.</p>
      {week.length ? <>
        <BarChart unit="kWh" height={200} label="Wasted energy per room in the last 7 days" rows={week.map(w => ({label: w.name, values: {kwh: w.kwh}}))}
          series={[{key: 'kwh', label: 'Wasted energy', color: '#ec4647'}]}/>
        <Table head={['Room', 'Wasted energy', 'Time wasting', 'Cost', 'CO₂', 'Last seen']} empty=""
          rows={week.map(w => [w.name, fmt(w.kwh, 2) + ' kWh', fmt(w.hours, 2) + ' h', inr(w.inr), co2(w.co2_kg), c.stamp(w.last)])}/></> :
        <p>No waste found in the last 7 days{d.history.days ? '' : '. Readings are needed first'}.</p>}
    </section>
  </>;
}

const SECTIONS = [['edit', 'Edit campus data'], ['keys', 'Device keys'], ['readings', 'Readings you added'], ['account', 'Account and recovery']];

function CampusDataPage({d, refresh, admin, signOut}) {
  const c = useClock(d.setup.timezone);
  const [until, setUntil] = useState(undefined), [section, setSection] = useState('edit');
  const [note, setNote] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(''), [newKey, setNewKey] = useState(null), [email, setEmail] = useState(''), [newCode, setNewCode] = useState('');
  const check = () => request('/account/confirm').then(r => setUntil(r.until)).catch(e => setError(e.message));
  useEffect(() => { check(); window.addEventListener('wattwise:confirmed', check); return () => window.removeEventListener('wattwise:confirmed', check); }, []);
  const unlocked = until && Date.parse(until) > Date.now();
  async function act(label, fn, done) {
    setBusy(label); setError(''); setNote('');
    try { const r = await fn(); await refresh(); await check(); setNote(done(r)); }
    catch (e) { setError(e.message); } finally { setBusy(''); }
  }
  const name = id => (d.rooms_now.find(r => r.room === id) || {}).name || id;
  const count = src => (d.tables.readings || []).filter(r => r.source === src).length;
  if (until === undefined) return <p className="loading">Loading…</p>;
  if (!unlocked) return <main className="page account-page"><a href="#/dashboard">← Dashboard</a><h1>Campus data</h1>
    <section className="card locked"><h2>Enter your password to continue</h2>
      <p>Viewing, changing or deleting campus data needs your account password. After you enter it, this page stays open for 10 minutes.</p>
      <button className="primary" onClick={() => askPassword().then(check).catch(() => {})}>Enter password</button>
      {error && <p role="alert" className="message bad">{error}</p>}</section></main>;
  return <main className="page account-page"><a href="#/dashboard">← Dashboard</a>
    <div className="page-head"><h1>Campus data</h1><p className="small muted">Unlocked until {c.time(until)}. After that you’ll be asked for your password again.</p></div>
    <nav className="tabs" aria-label="Campus data sections">{SECTIONS.map(([k, label]) =>
      <a key={k} href="#/setup" aria-current={section === k ? 'page' : undefined} onClick={e => { e.preventDefault(); setSection(k); setNote(''); setError(''); setNewKey(null); }}>{label}</a>)}</nav>
    {note && <p role="status" className="message good">{note}</p>}
    {error && <p role="alert" className="message bad">{error}</p>}
    {section === 'edit' && <CampusForm embedded initial={d.setup} revision={d.revision} onComplete={async () => { await refresh(); await check(); setNote('Campus data saved.'); window.scrollTo(0, 0); }}/>}
    {section === 'keys' && <section className="card"><h2>Device keys</h2>
      <p className="small muted">Each room has its own key. A meter or people counter sends readings with it. Keys are shown once, when made. Making a new key stops the old one working.</p>
      {newKey && <p className="message good">New key for {name(newKey.room)}: <code className="key">{newKey.key}</code> Copy it now.</p>}
      <div className="scroll"><table><thead><tr><th>Room</th><th>Key</th><th>Actions</th></tr></thead><tbody>{d.rooms_now.map(r => {
        const has = d.devices.includes(r.room);
        return <tr key={r.room}><td className="left"><b>{r.name}</b><br/><span className="small muted">{r.room}</span></td>
          <td><span className={'status ' + (has ? 'good' : '')}>{has ? 'Active' : 'None'}</span></td>
          <td><button disabled={!!busy} onClick={() => (!has || window.confirm('Replace the key for ' + r.name + '? Devices using the old key stop working.')) &&
            act('key', () => request('/account/devices/key?room=' + encodeURIComponent(r.room), {}), k => { setNewKey({room: r.room, key: k.key}); return 'Key made for ' + r.name + '.'; })}>{has ? 'Replace key' : 'Make key'}</button>{' '}
            {has && <button className="danger" disabled={!!busy} onClick={() => window.confirm('Delete the key for ' + r.name + '? Its device stops sending readings.') &&
              act('revoke', () => request('/account/devices/revoke?room=' + encodeURIComponent(r.room), {}), () => 'Key for ' + r.name + ' deleted.')}>Delete key</button>}</td></tr>;
      })}</tbody></table></div>
      <p className="small">Devices send JSON to <code>POST {location.origin}/api/campus/readings</code> with the header <code>X-Device-Key</code>.</p></section>}
    {section === 'readings' && <section className="card"><h2>Readings you added</h2>
      <p className="small muted">Readings from your uploaded CSV are edited under Edit campus data. Here you can clear readings sent by devices or typed with Set count now.</p>
      <div className="scroll"><table><thead><tr><th>Source</th><th>Rows</th><th>Action</th></tr></thead><tbody>
        <tr><td className="left">Uploaded CSV</td><td>{count('CSV').toLocaleString()}</td><td><a href="#/setup" onClick={e => { e.preventDefault(); setSection('edit'); }}>Edit in campus data</a></td></tr>
        {[['device', 'Device', 'Sent by devices'], ['manual', 'Manual', 'Typed with Set count now']].map(([key, src, label]) => <tr key={key}><td className="left">{label}</td><td>{count(src).toLocaleString()}</td>
          <td><button className="danger" disabled={!!busy || !count(src)} onClick={() => window.confirm('Delete all ' + label.toLowerCase() + ' readings? This cannot be undone.') &&
            act(key, () => request('/account/readings/delete', {source: key}), r => r.deleted + ' readings deleted.')}>Delete all</button></td></tr>)}
      </tbody></table></div></section>}
    {section === 'account' && <section className="card recovery"><h2>Recovery code</h2>
      <p>A recovery code lets you set a new password from the login page if you forget it. Making a new code stops the old one working.</p>
      {newCode ? <p className="recovery-code"><code>{newCode}</code> <span className="small muted">Save it now; it is shown only once.</span></p> :
        <button disabled={!!busy} onClick={() => act('code', () => request('/account/recovery', {}), r => { setNewCode(r.recovery_code); return 'New recovery code made.'; })}>Make a new recovery code</button>}
    </section>}
    {section === 'account' && <section className="card danger-zone"><h2>Delete this account</h2>
      <p>This deletes the campus, its rooms, schedule, holidays, equipment, readings and device keys. It cannot be undone.</p>
      <label><span>Type your email, <b>{admin.campus_id.toLowerCase()}</b>, to confirm</span><input value={email} onChange={e => setEmail(e.target.value)} autoComplete="off"/></label>
      <button className="danger" disabled={!!busy || email.trim().toUpperCase() !== admin.campus_id} onClick={async () => {
        setBusy('delete'); setError('');
        try { await request('/account/delete', {email}); signOut(); } catch (e) { setError(e.message); setBusy(''); }
      }}>Delete account permanently</button></section>}
  </main>;
}
