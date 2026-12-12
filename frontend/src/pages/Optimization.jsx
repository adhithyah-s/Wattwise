import React from 'react';
import {fmt, kw, kwh, stamp, time, inr, co2, impact, pct} from '../api/client';
import {useData, Loader, Card, Stat, Status, Tag, Tabs} from '../components/common';
import {BarChart} from '../components/charts';

export default function Optimization(props) {
  const history = props.path[1] === 'history';
  const state = useData('/optimization', props.revision);
  return <>
    <div className="page-head"><div><p className="eyebrow">Optimization</p><h1>{history ? 'Action history' : 'Plan comparison'}</h1></div>
      <Tabs items={[['/optimization', 'Plan comparison'], ['/optimization/history', 'Action history']]} current={history ? '/optimization/history' : '/optimization'}/></div>
    <Loader state={state}>{d => <>
      {!history && <Headline d={d} act={props.act} busy={props.busy}/>}
      <div className="stats">
        <Stat label="Approved savings (est.)" value={fmt(d.estimated_kwh)} unit="kWh" note={impact(d.estimated)}/>
        <Stat label="Awaiting decision" value={fmt(d.pending_estimate_kwh)} unit="kWh" note={impact(d.pending_estimate) + ' · ' + d.pending.length + ' pending'}/>
        <Stat label="Measured savings" value={fmt(d.measured_kwh)} unit="kWh" note={impact(d.measured)} tag={<Tag/>}/>
      </div>
      {history ? <History d={d}/> : <Plans d={d} {...props}/>}
    </>}</Loader>
  </>;
}

function Plans({d, act, busy}) {
  return <>
    {d.pending.length ? d.pending.map(rec => <Recommendation key={rec.id} rec={rec} act={act} busy={busy}/>) :
      <Card title="No action awaiting approval">
        <p>A recommendation appears after the detector sees two consecutive complete intervals with zero occupancy and load above the idle threshold after scheduled use. Use “Jump to a demo case” in the bar above: 13:00 IST for the BMSIT lab CVR 411C and Room 402, or 16:30 IST for Computer Lab A.</p>
        {d.history[0] && <p>Latest decision: <b>{d.history[0].room_name}</b> · <Status value={d.history[0].outcome}/> · {d.history[0].reason} <a href="#/optimization/history">Open action history →</a></p>}
      </Card>}
    <Card title="Rooms the planner will not switch off" aside={<span className="muted">Checked against every room right now</span>}>
      <div className="scroll"><table className="readable"><thead><tr><th>Room</th><th>People</th><th>Protected loads</th><th>Decision</th><th>Why</th></tr></thead><tbody>
        {d.cases.filter(c => !c.actionable).map(c => {
          const why = [...new Set(c.plans.flatMap(p => p.constraints))];
          return <tr key={c.room}><td><a href={'#/dashboard/room/' + c.room}>{c.name}</a></td><td>{c.occupants}</td><td>{c.protected.join(', ') || 'None'}</td>
            <td><span className="status good status-centered">Keep running</span></td><td>{why.join('; ') || 'Nothing to save right now'}</td></tr>;
        })}
      </tbody></table></div>
      <p className="muted small">For each room the planner compared keep running, defer 15 min and shut down now. Only "keep running" was feasible. Occupied rooms keep their services, and essential equipment (servers, cooling, networking, room services) is never switched.</p>
    </Card>
  </>;
}

function Recommendation({rec, act, busy}) {
  const decide = decision => act('/recommendations/' + rec.id + '/decision', {decision});
  return <Card title={rec.room_name + ': ' + rec.selected_action} className="rec" aside={<span className="status warn">Expires {time(rec.expiry)} IST</span>}>
    <p className="lede-sm">{rec.explanation}</p>
    <div className="grid two inner">
      <div>
        <h3>Evidence</h3>
        <ol className="reasoning">{rec.reasoning.map(s => <li key={s.step}><b>{s.step}</b> {s.value}</li>)}</ol>
        <table><thead><tr><th>Interval end</th><th>Meter</th><th>People</th><th>Quality</th></tr></thead><tbody>
          {rec.evidence.readings.map(r => <tr key={r.time}><td>{time(r.time)} IST</td><td>{kw(r.kw)}</td><td>{r.occupants}</td><td>{r.quality}</td></tr>)}</tbody></table>
        <p className="muted small">Meter, occupancy and telemetry are <b>Simulated</b>. Issued {stamp(rec.issued)}.</p>
      </div>
      <div>
        <h3>Plans to {time(rec.horizon)} IST</h3>
        <BarChart unit="kWh" height={210} label="Energy used and estimated saving for each plan over the same horizon"
          rows={rec.plans.map(p => ({label: p.action, values: {kwh: p.kwh, saving: p.saving}}))}
          series={[{key: 'kwh', label: 'Predicted energy', color: '#257de0'}, {key: 'saving', label: 'Estimated saving', color: '#00b894'}]}/>
      </div>
    </div>
    <div className="scroll"><table><thead><tr><th>Plan</th><th>Predicted energy (nobody returns)</th><th>Estimated saving</th><th>Saving in ₹ · CO₂</th><th>Expected energy (with return risk)</th><th>P(someone returns to switched-off kit)</th><th>Expected comfort cost</th><th>Expected total cost</th><th>What happens</th></tr></thead><tbody>
      {rec.plans.slice().sort((a, b) => b.kwh - a.kwh).map(p => <tr key={p.action} className={p.selected ? 'selected' : ''}>
        <td>{p.action}{p.selected && <span className="pill verified">Selected</span>}</td><td>{kwh(p.kwh)}</td><td>{kwh(p.saving)}</td><td>{impact(p.impact)}</td>
        <td>{kwh(p.expected_kwh)}</td><td>{pct(p.p_disrupt)}</td><td>{fmt(p.expected_comfort_minutes)} min wait</td><td><b>{inr(p.expected_cost_inr)}</b></td><td>{p.note}</td></tr>)}</tbody></table></div>
    <div className="grid two inner">
      <div><h3>Return risk from history</h3>
        <p className="small">Someone came back after the room had emptied on {rec.return_history.returns} of {rec.return_history.days} past scheduled days, so P(return before {time(rec.horizon)}) ≈ {pct(rec.return_history.p_return)} (Laplace-smoothed). Expected total cost = expected kWh × ₹{fmt(rec.factors.tariff_inr_per_kwh)}/kWh + P(return after switch-off) × ₹{fmt(rec.factors.comfort_penalty_inr, 0)}.</p>
        <p className="muted small">{rec.factors.sources.tariff}. {rec.factors.sources.emission}. {rec.factors.sources.comfort}.</p></div>
      <div><h3>When would a different plan win?</h3>
        <table><thead><tr><th>Situation</th><th>P(return)</th><th>Timing</th><th>Winner</th></tr></thead><tbody>
          {rec.sensitivity.map(r => <tr key={r.case}><td>{r.case}</td><td>{pct(r.p_return)}</td><td>{r.timing}</td><td><b>{r.selected}</b> <small className="muted">{Object.entries(r.costs).map(([k, v]) => k.split(' ')[0] + ' ' + inr(v)).join(' · ')}</small></td></tr>)}</tbody></table>
        <p className="muted small">Same equipment, horizon and cost model; only the return behaviour changes. The planner picks the minimum expected cost exactly by enumeration.</p></div>
    </div>
    <div className="grid two inner">
      <div><h3>Why the selected plan is feasible</h3><p>{rec.plans[0].why}</p>
        <ul className="small">{rec.plans[0].constraints.map(c => <li key={c}>{c}</li>)}</ul></div>
      <div><h3>Backend checks at decision time</h3>
        <ul className="checks">{rec.revalidation_preview.map(c => <li key={c.check} className={c.passed ? 'ok' : 'no'}>{c.passed ? '✓' : '✕'} {c.check} <small>{c.detail}</small></li>)}</ul>
        <p className="muted small">These are re-run on the server when you approve. Any failure blocks execution and is recorded.</p></div>
    </div>
    <div className="decide">
      <button className="primary big" disabled={busy} onClick={() => decide('approve')}>Approve: {rec.selected_action.toLowerCase()}</button>
      <button className="big" disabled={busy} onClick={() => decide('reject')}>Reject and keep running</button>
    </div>
  </Card>;
}

function History({d}) {
  if (!d.history.length) return <Card title="No decisions yet"><p>Approvals, rejections, expiries and blocked actions for the current run appear here, each with its interval-level savings.</p></Card>;
  return d.history.map(e => <Card key={e.recommendation} title={e.room_name + ' · ' + e.equipment} aside={<Status value={e.outcome}/>}>
    <p>{e.reason}</p>
    <p className="muted small">{stamp(e.time)} · actor {e.actor} · decision {e.decision} · action ID <code>{e.recommendation.slice(0, 8)}</code></p>
    {e.outcome === 'executed' && <>
      <div className="stats compact">
        <Stat label="Estimated (up front)" value={fmt(e.estimated_kwh)} unit="kWh" note={impact(e.estimated)}/>
        <Stat label="Measured so far" value={fmt(e.saved_kwh)} unit="kWh" tag={<Tag/>} note={impact(e.saved) + ' · ' + e.intervals.length + ' of ' + e.expected_intervals + ' intervals'}/>
      </div>
      {e.intervals.length ? <>
        <BarChart unit="kWh" height={200} label="Reference and post-action energy per measured interval"
          rows={e.intervals.map(i => ({label: time(i.time), values: {ref: i.reference_kwh, act: i.actual_kwh}}))}
          series={[{key: 'ref', label: 'Reference schedule', color: '#f47230'}, {key: 'act', label: 'After action (metered)', color: '#257de0'}]}/>
        <div className="scroll"><table><thead><tr><th>Action</th><th>Interval end (IST)</th><th>Reference</th><th>After action</th><th>Saved</th><th>₹ · CO₂</th><th>Running total</th></tr></thead><tbody>
          {e.intervals.map((i, n) => <tr key={i.time}><td><code>{i.recommendation.slice(0, 8)}</code></td><td>{stamp(i.time)}</td><td>{kwh(i.reference_kwh)}</td><td>{kwh(i.actual_kwh)}</td>
            <td>{kwh(i.saved_kwh)}</td><td>{inr(i.saved_inr)} · {co2(i.saved_co2_kg)}</td><td>{kwh(e.intervals.slice(0, n + 1).reduce((a, x) => a + x.saved_kwh, 0))}</td></tr>)}</tbody></table></div>
      </> : <p>Advance one interval to measure the first saving.</p>}
    </>}
  </Card>);
}


const VERB = {'Shut down now': ['Switch off', 'now'], 'Defer 15 min': ['Switch off', 'in 15 min'], 'Keep running': ['Keep', 'running']};

function Headline({d, act, busy}) {
  const rec = d.pending[0];
  if (!rec) {
    const last = d.history[0];
    return <section className="headline calm" aria-label="Current recommendation">
      <h2 className="headline-text">No action required. Every room is in use, protected or already at idle load.</h2>
      {last && <p className="headline-sub">Last decision: {last.room_name}, {last.equipment} <Status value={last.outcome}/></p>}
    </section>;
  }
  const plan = rec.plans.find(p => p.selected) || rec.plans[0];
  const equip = (rec.evidence.equipment.find(e => e.id === rec.equipment) || {}).label || rec.equipment;
  const [verb, when] = VERB[plan.action] || [plan.action, ''];
  const readings = rec.evidence.readings;
  const meter = readings.length ? readings[readings.length - 1].kw : null;
  const decide = decision => act('/recommendations/' + rec.id + '/decision', {decision});
  return <section className="headline" aria-label="Recommended action">
    <p className="eyebrow"><span className="status info">Awaiting approval</span> Expires {time(rec.expiry)} IST</p>
    <h2 className="headline-text">{verb} {equip.toLowerCase()} in {rec.room_name} {when}</h2>
    <dl className="headline-nums">
      <div><dt>Energy saved</dt><dd>{fmt(plan.saving, 1)} <small>kWh</small></dd></div>
      <div><dt>Cost saved</dt><dd>{inr(plan.impact.inr)}</dd></div>
      <div><dt>Emissions avoided</dt><dd>{fmt(plan.impact.co2_kg, 1)} <small>kg CO₂</small></dd></div>
      <div><dt>Horizon</dt><dd>{time(rec.horizon)} <small>IST</small></dd></div>
    </dl>
    <div className="decide">
      <button className="primary big" disabled={busy} onClick={() => decide('approve')}>Approve</button>
      <button className="big" disabled={busy} onClick={() => decide('reject')}>Reject</button>
    </div>
    <p className="headline-sub">Room empty after its scheduled session; meter {kw(meter)} against {kw(rec.evidence.idle_kw)} idle. Return risk {pct(rec.return_history.p_return)}.{d.pending.length > 1 ? ' ' + (d.pending.length - 1) + ' further recommendation(s) below.' : ''}</p>
  </section>;
}
