import React, {useEffect, useState} from 'react';
import {fmt, kw, kwh, stamp, time, date, roomColor, ROOM_COLORS, inr, co2, impact, pct, request} from '../api/client';
import {useData, Loader, Tabs, Status, Card, Stat, Tag} from '../components/common';
import {LineChart, BarChart, Doughnut} from '../components/charts';
import {condition} from './OutdoorWeather';
import Timetable from './Timetable';
import Calendar from './Calendar';
import Room from './Room';
import DataQuality from './DataQuality';
import Insights from './Insights';
import Twin from './Twin';
import RealMeter from './RealMeter';
import {Trust, System} from './About';

const TABS = [['/dashboard', 'Overview'], ['/dashboard/twin', 'Campus twin'], ['/dashboard/real', 'Real meter'], ['/dashboard/insights', 'Waste & anomalies'], ['/dashboard/rooms', 'Rooms & equipment'], ['/dashboard/timetable', 'Class timetable'], ['/dashboard/calendar', 'Academic calendar'], ['/dashboard/data', 'Data quality'], ['/dashboard/trust', 'Responsible AI'], ['/dashboard/system', 'System & scale']];

export default function Dashboard(props) {
  const [, sub, id] = props.path;
  const current = sub ? '/dashboard/' + sub : '/dashboard';
  return <>
    <div className="page-head"><div><p className="eyebrow">Dashboard</p><h1>{sub === 'room' ? 'Room detail' : TABS.find(t => t[0] === current)?.[1] || 'Overview'}</h1></div>
      <Tabs items={TABS} current={sub === 'room' ? '/dashboard/rooms' : current}/></div>
    {sub === 'twin' ? <Twin {...props}/> : sub === 'real' ? <RealMeter {...props}/> : sub === 'trust' ? <Trust/> : sub === 'system' ? <System/> :
     sub === 'insights' ? <Insights {...props}/> : sub === 'timetable' ? <Timetable {...props}/> : sub === 'data' ? <DataQuality {...props}/> : sub === 'calendar' ? <Calendar {...props}/> :
     sub === 'room' ? <Room id={id} {...props}/> : <Overview rooms={sub === 'rooms'} {...props}/>}
  </>;
}

function Overview({revision, rooms: roomsView}) {
  const state = useData('/overview', revision);
  return <Loader state={state}>{d => roomsView ? <RoomsView d={d}/> : <><Hero d={d} revision={revision}/><Main d={d}/></>}</Loader>;
}

const CAUSE_COLORS = {after_hours: '#ec4647', before_class: '#f2a600', empty_class: '#6a4ce2', non_teaching_day: '#257de0'};

function Hero({d, revision}) {
  const waste = useData('/insights', revision);
  const ex = d.extrapolation.total;
  const w = waste.data?.waste;
  return <>
    <section className="hero-card">
      <p className="hero-line">Annual opportunity from simulated after-class energy use</p>
      <div className="hero-grid">
        <div>
          <p className="hero-number">{inr(ex.inr)} <small>and</small> {co2(ex.co2_kg)} <small>a year</small></p>
          <p className="small">Scenario for {d.extrapolation.lab.similar_rooms} labs and {d.extrapolation.classroom.similar_rooms} classrooms over {d.extrapolation.teaching_days_per_year} teaching days. The model assumes all {fmt(ex.kwh, 0)} kWh of avoidable use can be recovered. No campus savings have been verified.</p>
          <p className="small"><a href="#/optimization/what-if">Adjust the assumptions</a> · For a field comparison, open Optimization in an analyst account and select Campus pilot.</p>
          <div className="row-actions"><a className="button primary" href="#/dashboard/twin">Open the live campus twin</a><a className="button" href="#/optimization/tonight">Tonight's switch-off list</a><a className="button" href="#/dashboard/real">See the real meter</a></div>
        </div>
        <div className="operator">
          <p className="small"><b>Who it's for.</b> Ananya Rao manages facilities across about 190 rooms. Each month she gets a demand-charge bill she can't explain and has no way to know which rooms burn power after class. WattWise shows her which rooms are wasting power now, what it costs, and the safest action, and she approves each one.</p>
          <p className="small"><b>Why not a timer or a BMS rule?</b> A timer can't tell an empty lab from a late class. A fixed rule can't learn that people return to Lab A on about 12% of evenings. WattWise predicts, optimises under constraints, and asks a person to approve.</p>
        </div>
      </div>
    </section>
    {w && <Card title="Where the waste actually is" aside={<span className="muted">Last {w.days} days · {kwh(w.total.kwh)} · {impact(w.total)}</span>}>
      <div className="cause-bar" role="img" aria-label="Share of waste by cause">
        {Object.entries(w.labels).map(([k, label]) => w.totals[k].share > 0 && <span key={k} style={{flex: w.totals[k].share, background: CAUSE_COLORS[k]}} title={label + ': ' + pct(w.totals[k].share)}>{pct(w.totals[k].share)}</span>)}
      </div>
      <ul className="legend">{Object.entries(w.labels).map(([k, label]) => <li key={k}><i className="swatch" style={{'--c': CAUSE_COLORS[k]}}/>{label}<b>{kwh(w.totals[k].kwh)}</b></li>)}</ul>
      <p className="muted small">Load above each room's idle level while nobody is in it, split by what the verified timetable and calendar say about that interval. Essential loads are never counted. <a href="#/dashboard/insights">Room-by-room breakdown →</a></p>
    </Card>}
    <Ask revision={revision}/>
  </>;
}

const SUGGESTED = ['Which room wasted the most this week?', 'What causes the most waste?', 'How much have we saved?', 'When is the next peak?', 'What does the real meter show?'];

function Ask({revision}) {
  const [q, setQ] = React.useState('');
  const [a, setA] = React.useState(null);
  const [busy, setBusy] = React.useState(false);
  async function run(question) {
    setQ(question); setBusy(true);
    try { setA(await request('/ask?q=' + encodeURIComponent(question))); } catch (e) { setA({answer: e.message}); } finally { setBusy(false); }
  }
  return <Card title="Ask about the numbers" aside={<span className="pill">Read-only · no language model</span>}>
    <form className="ask" onSubmit={e => { e.preventDefault(); q.trim() && run(q.trim()); }}>
      <input value={q} onChange={e => setQ(e.target.value)} maxLength={200} placeholder="Which room wasted the most this week?" aria-label="Question"/>
      <button className="primary" disabled={busy}>Ask</button>
    </form>
    <div className="chips">{SUGGESTED.map(s => <button key={s} className="chip" onClick={() => run(s)} disabled={busy}>{s}</button>)}</div>
    {a && <div className="answer" role="status"><p>{a.answer}</p>{a.suggestions && <ul className="small">{a.suggestions.map(s => <li key={s}>{s}</li>)}</ul>}<p className="muted small">{a.note}</p></div>}
  </Card>;
}

function FlagCard({flag}) {
  const e = flag.evidence;
  return <article className={'flag ' + (flag.actionable ? 'actionable' : '')}>
    <div className="card-head"><h3><a href={'#/dashboard/room/' + flag.room}>{flag.room_name}</a></h3><Status value={flag.status}/></div>
    <p>{flag.stage}</p>
    <dl className="evidence">
      <div><dt>Scheduled use</dt><dd>{e.scheduled_use.join(', ')} <small>({e.schedule_source})</small></dd></div>
      <div><dt>Occupancy</dt><dd>{e.occupancy} people <Tag/></dd></div>
      <div><dt>Meter</dt><dd>{kw(e.meter_kw)} vs expected idle {kw(e.expected_idle_kw)} <Tag/></dd></div>
      <div><dt>Excess</dt><dd>{kw(e.excess_kw)} = {kwh(e.excess_kwh_per_interval)} per 15-min interval</dd></div>
      <div><dt>Freshness</dt><dd>{e.freshness} · interval ending {time(e.reading_time)} IST</dd></div>
    </dl>
    {flag.actionable && <a className="button primary" href="#/optimization">Compare plans</a>}
  </article>;
}

function CampusWeather() {
  const [revision, setRevision] = useState(0);
  const state = useData('/overview/weather', revision);
  const current = state.data?.current;
  const failed = Boolean(state.error || state.data?.failed);
  useEffect(() => {
    if (state.loading) return;
    const timer = setTimeout(() => setRevision(n => n + 1), failed ? 30_000 : 15 * 60_000);
    return () => clearTimeout(timer);
  }, [state.loading, failed]);
  let note = failed ? 'Weather temporarily unavailable' : 'Fetching weather…';
  if (current) {
    note = <>{condition(current.weather_code)} · Bengaluru · {stamp(current.as_of)}<br/>
      {failed && 'Last available · '}<a href="https://open-meteo.com/" rel="noreferrer" target="_blank">Open-Meteo</a></>;
  }
  return <Stat label={failed ? (current ? "Last available weather" : "Campus weather") : "Campus weather · Open-Meteo"} value={current ? current.temperature_c : '—'} unit={current ? '°C' : ''}
    note={<>{note}{failed && <button className="link" disabled={state.loading}
      onClick={() => setRevision(n => n + 1)}>Retry weather</button>}</>}/>;
}

function Main({d}) {
  const nowIndex = d.series.findIndex(p => p.time === d.clock);
  const share = d.room_energy.map((r, i) => ({label: r.name, value: r.today_kwh || 0, color: ROOM_COLORS[i]}));
  const categories = Object.keys(d.equipment_kw);
  const catColors = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17'];
  return <>
    <div className="stats overview-stats">
      <Stat label="Current campus demand" value={fmt(d.demand_kw)} unit="kW" note={'Interval ending ' + time(d.clock) + ' IST'} tag={<Tag/>}/>
      <Stat label="Energy today" value={fmt(d.energy_today_kwh)} unit="kWh" note={impact(d.energy_today)} tag={<Tag/>}/>
      <Stat label="Approved savings (est.)" value={fmt(d.estimated_kwh)} unit="kWh" note={impact(d.estimated) + (d.pending_estimate_kwh ? ` · ${fmt(d.pending_estimate_kwh)} kWh pending` : '')}/>
      <Stat label="Measured savings" value={fmt(d.saved_kwh)} unit="kWh" note={impact(d.saved)} tag={<Tag/>}/>
      <Stat label="Waste flags" value={d.flags.length} note={d.flags.filter(f => f.actionable).length + ' actionable'}/>
      <CampusWeather/>
    </div>
    <Card title="Campus demand: actual vs forecast" aside={<span className="muted">kW, 15-minute intervals · past 24 h and next 24 h</span>}>
      <LineChart points={d.series} unit="kW" nowIndex={nowIndex} label="Campus demand in kilowatts, actual against day-ahead forecast and weekly baseline"
        series={[{key: 'actual', label: 'Actual (simulated meter)', color: '#191919'},
                 {key: 'predicted', label: 'LightGBM day-ahead forecast', color: '#257de0'},
                 {key: 'baseline', label: 'Same time last week', color: '#f47230', dash: true}]}/>
      <p className="muted small">Forecast issued {stamp(d.clock)} · model {d.evaluation.model}. Left of the marker, reconstructed model estimates appear alongside meter readings. The next 24 hours show the issued forecast.</p>
    </Card>
    <Extrapolation ex={d.extrapolation} factors={d.factors}/>
    {d.flags.length > 0 && <Card title="Waste flags" aside={<span className="muted">Evidence recorded at the latest interval</span>}>
      <div className="flags">{d.flags.map(f => <FlagCard key={f.room} flag={f}/>)}</div></Card>}
    <div className="grid two">
      <Card title="Room energy today vs last week" aside={<span className="muted">kWh</span>}>
        <BarChart unit="kWh" label="Energy per room today compared with the same period last week"
          rows={d.room_energy.map(r => ({label: r.name, values: {today: r.today_kwh, week: r.last_week_kwh}}))}
          series={[{key: 'today', label: 'Today so far', color: '#257de0'}, {key: 'week', label: 'Same period last week', color: '#f47230'}]}/>
      </Card>
      <Card title="Energy share by room today" aside={<span className="muted">kWh</span>}>
        <Doughnut unit="kWh" items={share} label="Share of today's energy by room" center="kWh today"/>
      </Card>
    </div>
    <Card title="Equipment use now" aside={<span className="muted">kW by equipment category, interval ending {time(d.clock)} IST</span>}>
      <BarChart stacked unit="kW" label="Current equipment power by room, stacked by category"
        rows={d.rooms.map(r => ({label: r.name, values: Object.fromEntries(categories.map(c => [c, d.equipment_kw[c][r.id] || 0]))}))}
        series={categories.map((c, i) => ({key: c, label: c, color: catColors[i % catColors.length]}))}/>
    </Card>
    <RoomTable d={d}/>
    <div className="grid two">
      <Card title="Upcoming classes" aside={<Tag kind="verified"/>}>
        {d.upcoming.date ? <><p className="muted small">{date(d.upcoming.date + 'T12:00:00+05:30')} · {d.upcoming.total} verified class or lab entries from the imported timetables{d.upcoming.calendar?.events?.length ? ' · ' + d.upcoming.calendar.events.join('; ') : ''}</p>
          <div className="scroll"><table><thead><tr><th>Time</th><th>Dept · sem · section</th><th>Subject</th><th>Room</th><th>Source</th></tr></thead>
            <tbody>{d.upcoming.classes.map(c => <tr key={c.id}><td>{c.start}–{c.end}</td><td>{c.department} · {c.semester} · {c.section}</td><td>{c.subject}</td><td>{c.room}</td>
              <td><a href={c.source} target="_blank" rel="noreferrer">PDF p.{c.source_page}</a></td></tr>)}</tbody></table></div>
          <a href="#/dashboard/timetable">Open the full timetable →</a></> : <p>{d.upcoming.message}</p>}
      </Card>
      <Card title="Academic calendar" aside={<Tag kind="verified"/>}>
        <p className="muted small">Today ({date(d.clock)}): {d.calendar_today.instructional ? 'instructional day' : 'no classes'}{d.calendar_today.events.length ? ' · ' + d.calendar_today.events.join('; ') : ''}</p>
        <ul className="events">{d.calendar_events.map(e => <li key={e.start + e.title} className={'ev ' + e.kind}>
          <span className="ev-date">{e.start === e.end ? shortDate(e.start) : shortDate(e.start) + ' – ' + shortDate(e.end)}</span>
          <span>{e.title}</span><span className="pill">{e.kind}</span></li>)}</ul>
        <p className="muted small">Source: <a href={d.calendar_events[0]?.source} target="_blank" rel="noreferrer">B.E. V Semester calendar 2026-27 (Odd)</a>, marked Tentative by the college. <a href="#/dashboard/calendar">Month and year views →</a></p>
      </Card>
    </div>
  </>;
}

function Extrapolation({ex, factors}) {
  const rows = [['Labs like Computer Lab A', ex.lab], ['Classrooms like the timetable rooms', ex.classroom]];
  return <Card title="What this means campus-wide (per year)" aside={<span className="pill sim">Estimate from simulated history</span>}>
    <div className="stats compact">
      <div className="stat"><span className="stat-label">Avoidable energy</span><span className="stat-value">{fmt(ex.total.kwh, 0)}<small> kWh/yr</small></span></div>
      <div className="stat"><span className="stat-label">Cost</span><span className="stat-value">{inr(ex.total.inr)}<small> /yr</small></span></div>
      <div className="stat"><span className="stat-label">Emissions</span><span className="stat-value">{co2(ex.total.co2_kg)}<small> /yr</small></span></div>
    </div>
    <div className="scroll"><table><thead><tr><th>Room type</th><th>Avoidable per room-day</th><th>Observed room-days</th><th>Similar rooms (assumed)</th><th>Teaching days/yr</th><th>Per year</th></tr></thead><tbody>
      {rows.map(([label, r]) => <tr key={label}><td>{label}</td><td>{kwh(r.avoidable_kwh_per_room_day)}</td><td>{r.observed_room_days}</td><td>{r.similar_rooms}</td>
        <td>{ex.teaching_days_per_year}</td><td>{kwh(r.kwh)} · {inr(r.inr)} · {co2(r.co2_kg)}</td></tr>)}</tbody></table></div>
    <details><summary className="small">Assumptions</summary><ul className="small">{ex.assumptions.map(a => <li key={a}>{a}</li>)}</ul></details>
  </Card>;
}

function RoomTable({d}) {
  const [source, setSource] = useState('all');
  const [status, setStatus] = useState('all');
  const rows = d.rooms.filter(r => (source === 'all' || r.source === source) && (status === 'all' || r.status === status));
  return <Card title="Room status" aside={<div className="filters">
    <label>Source<select value={source} onChange={e => setSource(e.target.value)}><option value="all">All rooms</option><option value="scenario">Demo scenario rooms</option><option value="timetable">Timetable rooms</option></select></label>
    <label>Status<select value={status} onChange={e => setStatus(e.target.value)}><option value="all">Any status</option>{[...new Set(d.rooms.map(r => r.status))].map(s => <option key={s}>{s}</option>)}</select></label></div>}>
    <div className="scroll"><table><thead><tr><th>Room</th><th>Schedule source</th><th>Demand</th><th>People</th><th>Today's scheduled use</th><th>Reading</th><th>Status</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}>
        <th scope="row"><span className="swatch" style={{'--c': roomColor(d.rooms, r.id)}}/><a href={'#/dashboard/room/' + r.id}>{r.name}</a></th>
        <td>{r.source === 'timetable' ? <>Verified timetable · {r.timetable_room}</> : 'Demo scenario (simulated)'}</td>
        <td>{kw(r.kw)}</td><td>{r.occupants}</td>
        <td>{r.sessions.length ? r.sessions.map(s => time(s[0]) + '–' + time(s[1])).join(', ') : 'None'}</td>
        <td>{r.freshness.label}</td><td><Status value={r.status}/></td></tr>)}
        {!rows.length && <tr><td colSpan="7">No rooms match these filters.</td></tr>}</tbody></table></div>
  </Card>;
}

function RoomsView({d}) {
  const [room, setRoom] = useState('all');
  const equipment = d.rooms.filter(r => room === 'all' || r.id === room).flatMap(r => r.equipment.map(e => ({...e, room: r})));
  return <>
    <RoomTable d={d}/>
    <Card title="Equipment register" aside={<div className="filters"><label>Room<select value={room} onChange={e => setRoom(e.target.value)}>
      <option value="all">All rooms</option>{d.rooms.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div>}>
      <div className="scroll"><table><thead><tr><th>Room</th><th>Equipment</th><th>Category</th><th>State</th><th>Power now</th><th>Rated</th><th>Control</th></tr></thead>
        <tbody>{equipment.map(e => <tr key={e.room.id + e.id}><td><a href={'#/dashboard/room/' + e.room.id}>{e.room.name}</a></td><td>{e.label}</td><td>{e.category}</td>
          <td>{e.state}</td><td>{kw(e.current_kw)}</td><td>{kw(e.kw)}</td>
          <td>{e.essential ? <span className="status info">Protected (essential)</span> : e.permitted.length ? 'Shutdown permitted' : 'Monitor only'}</td></tr>)}</tbody></table></div>
      <p className="muted small">Equipment inventory and telemetry are simulated.</p>
    </Card>
  </>;
}

const shortDate = iso => new Date(iso + 'T12:00:00+05:30').toLocaleDateString('en-GB', {timeZone: 'Asia/Kolkata', weekday: 'short', day: 'numeric', month: 'short'});
