import React from 'react';
import {kw, kwh, fmt, time, stamp} from '../api/client';
import {useData, Loader, Card, Status, Stat, Tag} from '../components/common';
import {LineChart, BarChart} from '../components/charts';

export default function Room({id, revision}) {
  const state = useData('/rooms/' + id, revision);
  return <Loader state={state}>{r => {
    const nowIndex = r.series.findIndex(p => p.time === r.reading?.time);
    return <>
      <div className="room-head"><h2>{r.name}</h2><Status value={r.status}/><span className="muted">{r.type}</span>
        <a href="#/dashboard/rooms" className="muted">← All rooms</a></div>
      <p className="muted small">{r.scenario}{r.source === 'timetable' ? ' · schedule from the verified BMSIT&M timetable; equipment and meters simulated.' : ' · demo scenario room, all values simulated.'}</p>
      <div className="stats">
        <Stat label="Meter reading" value={fmt(r.kw)} unit="kW" note={'Interval ending ' + (r.reading ? time(r.reading.time) : '–') + ' IST'} tag={<Tag/>}/>
        <Stat label="Occupancy" value={r.occupants} unit="people" tag={<Tag/>}/>
        <Stat label="Expected idle load" value={fmt(r.idle_kw)} unit="kW" note="Essential equipment only"/>
        <Stat label="Data freshness" value={r.freshness.label} note={r.reading ? r.reading.quality + ' reading · ' + r.reading.temperature + ' °C (simulated)' : ''}/>
      </div>
      {r.flag && <Card title="Waste flag evidence" className="warn-card"><p>{r.flag.stage}</p>
        <dl className="evidence">{Object.entries(r.flag.evidence).map(([k, v]) => <div key={k}><dt>{(EV[k] || [k.replaceAll('_', ' ')])[0]}</dt><dd>{Array.isArray(v) ? v.join(', ') : typeof v === 'string' && /^\d{4}-\d\d-\d\dT/.test(v) ? stamp(v) : String(v)}{EV[k]?.[1] || ''}</dd></div>)}</dl>
        {r.recommendation && <a className="button primary" href="#/optimization">Compare plans and decide</a>}</Card>}
      {r.recommendation && !r.flag && <Card title="Pending recommendation"><p>{r.recommendation.explanation}</p><a className="button primary" href="#/optimization">Compare plans and decide</a></Card>}
      <Card title="Demand: actual vs forecast" aside={<span className="muted">kW</span>}>
        <LineChart points={r.series} unit="kW" nowIndex={nowIndex} label={'Demand for ' + r.name}
          series={[{key: 'actual', label: 'Actual (simulated meter)', color: '#191919'}, {key: 'predicted', label: 'LightGBM forecast', color: '#257de0'},
                   {key: 'baseline', label: 'Same time last week', color: '#f47230', dash: true}]}/>
      </Card>
      <div className="grid two">
        <Card title="Scheduled use today" aside={r.source === 'timetable' ? <Tag kind="verified"/> : <Tag/>}>
          {r.sessions.length ? <p>{r.sessions.map(s => time(s[0]) + '–' + time(s[1])).join(', ')} IST</p> : <p>No scheduled use today.</p>}
          {r.classes.length > 0 && <div className="scroll"><table><thead><tr><th>Time</th><th>Section</th><th>Subject</th><th>Source</th></tr></thead><tbody>
            {r.classes.map(c => <tr key={c.id}><td>{c.start}–{c.end}</td><td>{c.department} {c.semester}{c.section}</td><td>{c.subject}</td><td><a href={c.source} target="_blank" rel="noreferrer">PDF p.{c.source_page}</a></td></tr>)}</tbody></table></div>}
        </Card>
        <Card title="Equipment use now" aside={<span className="muted">kW</span>}>
          <BarChart unit="kW" label="Equipment power now versus rated" rows={r.equipment.map(e => ({label: e.label, values: {now: e.current_kw, rated: e.kw}}))}
            series={[{key: 'now', label: 'Power now', color: '#257de0'}, {key: 'rated', label: 'Rated power', color: '#f47230'}]} height={200}/>
        </Card>
      </div>
      <Card title="Equipment telemetry" aside={<Tag/>}>
        <div className="scroll"><table><thead><tr><th>Equipment</th><th>Category</th><th>State</th><th>Power</th><th>Control</th></tr></thead><tbody>
          {r.equipment.map(d => <tr key={d.id}><td>{d.label}</td><td>{d.category}</td><td>{d.state}</td><td>{kw(d.current_kw)}</td>
            <td>{d.essential ? <span className="status info">Protected (essential)</span> : d.permitted.length ? 'Shutdown permitted' : 'Monitor only'}</td></tr>)}</tbody></table></div>
      </Card>
      <details className="card"><summary>Interval readings (last 24 h)</summary>
        <div className="scroll tall"><table><thead><tr><th>Interval end (IST)</th><th>Demand</th><th>Energy</th><th>People</th><th>Quality</th></tr></thead><tbody>
          {r.history.slice().reverse().map(h => <tr key={h.time}><td>{stamp(h.time)}</td><td>{kw(h.kw)}</td><td>{h.kw == null ? '–' : kwh(h.kw * 0.25)}</td><td>{h.occupants}</td><td>{h.quality}</td></tr>)}</tbody></table></div>
      </details>
    </>;
  }}</Loader>;
}

const EV = {scheduled_use: ['Scheduled use'], schedule_source: ['Schedule source'], last_scheduled_end: ['Last scheduled end'],
  occupancy: ['Occupancy', ' people'], occupancy_source: ['Occupancy source'], meter_kw: ['Meter', ' kW'], expected_idle_kw: ['Expected idle', ' kW'],
  excess_kw: ['Excess load', ' kW'], excess_kwh_per_interval: ['Excess per interval', ' kWh'], reading_time: ['Reading time'], freshness: ['Freshness']};
