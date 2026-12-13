import React from 'react';
import {fmt, kw, kwh, stamp, inr, impact, pct} from '../api/client';
import {useData, Loader, Card, Stat, Tag} from '../components/common';
import {BarChart} from '../components/charts';

const CAUSE_COLORS = {after_hours: '#ec4647', before_class: '#f2a600', empty_class: '#6a4ce2', non_teaching_day: '#257de0'};

export default function Insights({revision}) {
  const state = useData('/insights', revision);
  return <Loader state={state}>{d => <>
    <div className="stats">
      <Stat label="Waste, last 7 days" value={fmt(d.waste.total.kwh)} unit="kWh" note={impact(d.waste.total)} tag={<Tag/>}/>
      {Object.entries(d.waste.labels).map(([k, label]) => <Stat key={k} label={label} value={fmt(d.waste.totals[k].kwh)} unit="kWh" note={pct(d.waste.totals[k].share) + ' of waste · ' + inr(d.waste.totals[k].inr)}/>)}
      <Stat label="Anomalies, last 24 h" value={d.anomalies.count} note="Outside the forecast band"/>
    </div>
    <Card title="Campus heatmap: average demand by room and hour" aside={<span className="muted">kW, last {d.heatmap.days} days</span>}>
      <Heatmap h={d.heatmap}/>
      <p className="muted small">Darker cells draw more power. Columns are the hour of day (IST). Readings are simulated.</p>
    </Card>
    <Card title="Waste by room and cause" aside={<span className="muted">kWh above idle while the room was empty, last {d.waste.days} days</span>}>
      <BarChart unit="kWh" height={240} label="Waste per room split by cause" stacked
        rows={d.waste.rooms.map(r => ({label: r.name, values: r.causes}))}
        series={Object.entries(d.waste.labels).map(([k, label]) => ({key: k, label, color: CAUSE_COLORS[k]}))}/>
      <div className="scroll"><table><thead><tr><th>Room</th>{Object.values(d.waste.labels).map(l => <th key={l}>{l}</th>)}<th>Total</th><th>₹ · CO₂</th></tr></thead><tbody>
        {d.waste.rooms.map(r => <tr key={r.room}><td>{r.name}</td>{Object.keys(d.waste.labels).map(k => <td key={k}>{kwh(r.causes[k])}</td>)}<td><b>{kwh(r.kwh)}</b></td><td>{impact(r.impact)}</td></tr>)}</tbody></table></div>
      <p className="muted small">{d.waste.method} Server Room C is essential, so its load is never counted as waste.</p>
    </Card>
    <Card title="Anomalies the timetable can't explain" aside={<span className="muted">Last {d.anomalies.hours} h · {d.anomalies.count} found</span>}>
      {d.anomalies.items.length ? <div className="scroll"><table><thead><tr><th>Room</th><th>Interval end (IST)</th><th>Metered</th><th>Forecast</th><th>Threshold</th><th>Size (× RMSE)</th><th>Type</th></tr></thead><tbody>
        {d.anomalies.items.map(a => <tr key={a.room + a.time}><td><a href={'#/dashboard/room/' + a.room}>{a.name}</a></td><td>{stamp(a.time)}</td><td>{kw(a.actual_kw)}</td><td>{kw(a.predicted_kw)}</td><td>{kw(a.threshold_kw)}</td><td>{fmt(a.score, 1)}</td><td>{a.kind}</td></tr>)}</tbody></table></div>
        : <p>No interval in the last {d.anomalies.hours} hours fell outside the forecast band.</p>}
      <p className="muted small">{d.anomalies.method}</p>
    </Card>
    <Card title="Work orders" aside={<span className="muted">{d.work_orders.items.length} drafted</span>}>
      {d.work_orders.items.map(w => <article key={w.id} className="flag">
        <div className="card-head"><h3>{w.title}</h3><span className={'status ' + (w.priority === 'High' ? 'warn' : w.priority === 'Done' ? 'good' : 'info')}>{w.status}</span></div>
        <p className="small"><code>{w.id}</code> · {w.room} · priority {w.priority}</p>
        <p>{w.body}</p>
      </article>)}
      <p className="muted small">{d.work_orders.note}</p>
    </Card>
    <Card title="Campus model in Brick Schema">
      <p>The rooms, meters, occupancy counters and equipment, including the exclusion list, are available as a <a href="https://brickschema.org/" target="_blank" rel="noreferrer">Brick Schema</a> model. Another campus can be described the same way and onboarded without code changes.</p>
      <a className="button" href="/api/brick" download="wattwise-brick.jsonld">Download Brick model (JSON-LD)</a>
    </Card>
  </>}</Loader>;
}

function Heatmap({h}) {
  const shade = v => v == null ? '#f1f1f1' : `rgba(37, 125, 224, ${0.08 + 0.92 * Math.min(1, v / (h.max_kw || 1))})`;
  return <div className="scroll"><table className="heatmap"><thead><tr><th>Room</th>{Array.from({length: 24}, (_, i) => <th key={i}>{String(i).padStart(2, '0')}</th>)}</tr></thead><tbody>
    {h.rows.map(r => <tr key={r.room}><td>{r.name}</td>{r.kw.map((v, i) => <td key={i} title={r.name + ', ' + String(i).padStart(2, '0') + ':00 · ' + (v == null ? 'no data' : fmt(v) + ' kW')}
      style={{background: shade(v), color: v != null && v / (h.max_kw || 1) > 0.55 ? '#fff' : '#333'}}>{v == null ? '' : fmt(v, 1)}</td>)}</tr>)}</tbody></table></div>;
}
