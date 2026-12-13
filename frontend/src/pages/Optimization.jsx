import React, {useEffect, useState} from 'react';
import {fmt, kw, kwh, stamp, time, inr, co2, impact, pct, request} from '../api/client';
import {useData, Loader, Card, Stat, Status, Tag, Tabs, Method} from '../components/common';
import {BarChart} from '../components/charts';

export default function Optimization(props) {
  const history = props.path[1] === 'history';
  const whatIf = props.path[1] === 'what-if';
  const schedule = props.path[1] === 'schedule';
  const consolidate = props.path[1] === 'timetable';
  const tonight = props.path[1] === 'tonight';
  const state = useData('/optimization', props.revision);
  const tabs = <Tabs items={[['/optimization', 'Plan comparison'], ['/optimization/tonight', "Tonight's list"], ['/optimization/schedule', 'Campus schedule'], ['/optimization/timetable', 'Timetable consolidation'], ['/optimization/what-if', 'What-if simulator'], ['/optimization/history', 'Action history']]}
    current={tonight ? '/optimization/tonight' : history ? '/optimization/history' : whatIf ? '/optimization/what-if' : schedule ? '/optimization/schedule' : consolidate ? '/optimization/timetable' : '/optimization'}/>;
  if (tonight) return <>
    <div className="page-head"><div><p className="eyebrow">Optimization</p><h1>Tonight's switch-off list</h1></div>{tabs}</div>
    <Tonight state={state} revision={props.revision}/>
  </>;
  if (consolidate) return <>
    <div className="page-head"><div><p className="eyebrow">Optimization</p><h1>Timetable consolidation</h1></div>{tabs}</div>
    <Consolidation revision={props.revision}/>
  </>;
  if (schedule) return <>
    <div className="page-head"><div><p className="eyebrow">Optimization</p><h1>Campus switch-off schedule</h1></div>{tabs}</div>
    <Schedule revision={props.revision}/>
  </>;
  if (whatIf) return <>
    <div className="page-head"><div><p className="eyebrow">Optimization</p><h1>What-if simulator</h1></div>{tabs}</div>
    <WhatIf revision={props.revision}/>
  </>;
  return <>
    <div className="page-head"><div><p className="eyebrow">Optimization</p><h1>{history ? 'Action history' : 'Plan comparison'}</h1></div>
      {tabs}</div>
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
        <p>A shutdown needs two complete empty intervals above idle after scheduled use, eligible equipment and a plan that saves energy. Use “Jump to a demo case” in the bar above: 13:00 IST for the BMSIT lab CVR 411C and Room 402, or 16:30 IST for Computer Lab A.</p>
        {d.history[0] && <p>Latest decision: <b>{d.history[0].room_name}</b> · <Status value={d.history[0].outcome}/> · {d.history[0].reason} <a href="#/optimization/history">Open action history →</a></p>}
      </Card>}
    <Card title="Rooms without a pending approval" aside={<span className="muted">Checked against every room right now</span>}>
      <div className="scroll"><table className="readable"><thead><tr><th>Room</th><th>People</th><th>Protected loads</th><th>Decision</th><th>Why</th></tr></thead><tbody>
        {d.cases.filter(c => !c.actionable).map(c => {
          const why = [...new Set(c.plans.flatMap(p => p.constraints))];
          const decision = (c.stage || c.status === 'Check meter') ? c.status : 'Keep running';
          return <tr key={c.room}><td><a href={'#/dashboard/room/' + c.room}>{c.name}</a></td><td>{c.occupants}</td><td>{c.protected.join(', ') || 'None'}</td>
            <td><span className="status good status-centered">{decision}</span></td><td>{c.stage || why.join('; ') || 'No shutdown recommended'}</td></tr>;
        })}
      </tbody></table></div>
      <p className="muted small">For each room the planner compared keep running, defer 15 min and shut down now. A shutdown requires fresh evidence and approval. Occupied rooms keep their services, and essential equipment (servers, cooling, networking, room services) is on the exclusion list: it is never switched, whatever the saving. Equipment without a shutdown permission is monitor-only.</p>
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
    <div className="scroll"><table><thead><tr><th>Plan</th><th>Predicted energy (nobody returns)</th><th>Estimated saving</th><th>Saving in ₹ · CO₂</th><th>Expected energy (with return risk)</th><th>P(someone returns to switched-off kit)</th><th>Comfort-impact score</th><th>Expected total cost</th><th>At time-of-day tariff and hourly carbon</th><th>What happens</th></tr></thead><tbody>
      {rec.plans.slice().sort((a, b) => b.kwh - a.kwh).map(p => <tr key={p.action} className={p.selected ? 'selected' : ''}>
        <td>{p.action}{p.selected && <span className="pill verified">Selected</span>}</td><td>{kwh(p.kwh)}</td><td>{kwh(p.saving)}</td><td>{impact(p.impact)}</td>
        <td>{kwh(p.expected_kwh)}</td><td>{pct(p.p_disrupt)}</td><td>{comfort(p)}</td><td><b>{inr(p.expected_cost_inr)}</b></td><td>{p.tod ? inr(p.tod.inr) + ' · ' + co2(p.tod.co2_kg) + ' (' + p.tod.band + ')' : '–'}</td><td>{p.note}</td></tr>)}</tbody></table></div>
    <Method title="Why the planner can change its own advice">It learns each room's return behaviour from history (Laplace-smoothed, with a Beta posterior for the saving range) and prices a return as a comfort penalty. When the chance of someone coming back is high, "Keep running" becomes the cheapest plan, so nobody is stranded. Try it in the What-if simulator: set the return chance to 60%.</Method>
    {rec.saving_range && <p className="message small"><b>Saving with confidence range:</b> {kwh(rec.saving_range.expected_kwh)} expected, range {fmt(rec.saving_range.low_kwh)}–{fmt(rec.saving_range.high_kwh)} kWh ({inr(rec.saving_range.low.inr)}–{inr(rec.saving_range.high.inr)}). {rec.saving_range.method} <b>Comfort-impact score:</b> {comfort(rec.plans[0])} (expected minutes someone waits for switched-off equipment to restart).</p>}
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
    <p className="muted small">{stamp(e.time)} · {e.selected_action}{e.execute_at && ' · approved ' + time(e.approved_at) + ' IST'} · actor {e.actor} · decision {e.decision} · action ID <code>{e.recommendation.slice(0, 8)}</code></p>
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
    const deferred = d.cases.some(c => c.status === 'Deferred');
    const monitoring = d.cases.some(c => c.stage || c.status === 'Check meter');
    return <section className="headline calm" aria-label="Current recommendation">
      <h2 className="headline-text">{deferred ? 'Shutdown scheduled. Occupancy and meter checks will run again.' :
        monitoring ? 'Monitoring room demand. No approval needed now.' : 'No action awaiting approval.'}</h2>
      {last && <p className="headline-sub">Last decision: {last.room_name}, {last.equipment} <Status value={last.outcome}/></p>}
    </section>;
  }
  const plan = rec.plans.find(p => p.action === rec.selected_action);
  const equip = (rec.evidence.equipment.find(e => e.id === rec.equipment) || {}).label || rec.equipment;
  const [verb, when] = VERB[plan.action] || [plan.action, ''];
  const readings = rec.evidence.readings;
  const meter = readings.length ? readings[readings.length - 1].kw : null;
  const decide = decision => act('/recommendations/' + rec.id + '/decision', {decision});
  return <section className="headline" aria-label="Recommended action">
    <p className="eyebrow"><span className="status info">Awaiting approval</span> Expires {time(rec.expiry)} IST</p>
    <h2 className="headline-text">{verb} {equip.toLowerCase()} in {rec.room_name} {when}</h2>
    <dl className="headline-nums">
      <div><dt>Potential savings</dt><dd>{fmt(plan.saving, 1)} <small>kWh</small></dd></div>
      <div><dt>Estimated value</dt><dd>{inr(plan.impact.inr)}</dd></div>
      <div><dt>Likely range</dt><dd>{rec.saving_range ? fmt(rec.saving_range.low_kwh, 1) + '–' + fmt(rec.saving_range.high_kwh, 1) : '–'} <small>kWh</small></dd></div>
      <div><dt>Comfort impact</dt><dd>{(plan.comfort_impact || {}).rating || '–'} <small>{fmt(plan.expected_comfort_minutes, 1)} min</small></dd></div>
      <div><dt>Potential CO₂ cut</dt><dd>{fmt(plan.impact.co2_kg, 1)} <small>kg CO₂</small></dd></div>
      <div><dt>Horizon</dt><dd>{time(rec.horizon)} <small>IST</small></dd></div>
    </dl>
    <div className="decide">
      <button className="primary big" disabled={busy} onClick={() => decide('approve')}>Approve</button>
      <button className="big" disabled={busy} onClick={() => decide('reject')}>Reject</button>
    </div>
    <p className="headline-sub">Room empty after its scheduled session; meter {kw(meter)} against {kw(rec.evidence.idle_kw)} idle. Return risk {pct(rec.return_history.p_return)}.{d.pending.length > 1 ? ' ' + (d.pending.length - 1) + ' further recommendation(s) below.' : ''}</p>
  </section>;
}

function comfort(p) {
  const c = p.comfort_impact;
  return c ? c.rating + ' · ' + fmt(c.minutes) + ' min' : fmt(p.expected_comfort_minutes) + ' min wait';
}

const ROOM_OPTIONS = [['lab-a', 'Computer Lab A'], ['cvr-411c', 'CVR 411C (BMSIT lab)'], ['lab-cr-202', 'Lab-CR-202'], ['eab-206', 'EAB-206'],
  ['eee-402', 'Room 402 (EEE)'], ['class-b', 'Classroom B (monitor-only)'], ['server-c', 'Server Room C (essential)']];

function Slider({label, value, min, max, step, onChange, show}) {
  return <label className="slider"><span>{label}: <b>{show(value)}</b></span>
    <input type="range" min={min} max={max} step={step} value={value} onChange={e => onChange(Number(e.target.value))}/></label>;
}

function WhatIf({revision}) {
  const [v, setV] = useState({room: 'lab-a', p_return: null, tariff: 7.2, penalty: 50, hours: 2, labs: 40, classrooms: 150, kit_cost: 6000, recovery: 1});
  const [d, setD] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const q = Object.entries(v).filter(([, x]) => x !== null).map(([k, x]) => k + '=' + encodeURIComponent(x)).join('&');
    let current = true;
    setD(null);
    const timer = setTimeout(() => request('/what-if?' + q).then(r => {
      if (current) { setD(r); setError(''); }
    }).catch(e => { if (current) setError(e.message); }), 200);
    return () => { current = false; clearTimeout(timer); };
  }, [JSON.stringify(v), revision]);  // eslint-disable-line react-hooks/exhaustive-deps
  const set = key => value => setV(s => ({...s, [key]: value}));
  const p = v.p_return ?? (d ? d.inputs.observed_p_return : 0);
  return <>
    <Card title="Change the assumptions, see the decision change" aside={<span className="muted">Nothing is saved and no equipment changes</span>}>
      <div className="whatif-controls">
        <label className="slider"><span>Room</span><select value={v.room} onChange={e => setV(s => ({...s, room: e.target.value, p_return: null}))}>
          {ROOM_OPTIONS.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>
        <Slider label="Chance someone returns" value={p} min={0} max={0.9} step={0.01} onChange={set('p_return')} show={pct}/>
        <Slider label="Energy tariff" value={v.tariff} min={3} max={15} step={0.1} onChange={set('tariff')} show={x => '₹' + fmt(x, 1) + '/kWh'}/>
        <Slider label="Comfort penalty per return" value={v.penalty} min={0} max={300} step={5} onChange={set('penalty')} show={x => '₹' + fmt(x, 0)}/>
        <Slider label="Time until the room's day ends" value={v.hours} min={0.5} max={4} step={0.25} onChange={set('hours')} show={x => fmt(x, 2) + ' h'}/>
      </div>
      {d && v.p_return !== null && <p className="small"><button onClick={() => setV(s => ({...s, p_return: null}))}>Reset to observed return risk ({pct(d.inputs.observed_p_return)}, {d.inputs.history.returns} returns on {d.inputs.history.days} days)</button></p>}
      {error && <p className="message">{error}</p>}
      {d && <>
        <h2 className="headline-text">{d.plans ? 'Decision: ' + d.selected : 'Decision: keep running (excluded)'} <small className="muted">for {d.room_name}</small></h2>
        {d.plans ? <div className="scroll"><table><thead><tr><th>Plan</th><th>Saving</th><th>Saving in ₹</th><th>P(return to switched-off kit)</th><th>Comfort-impact score</th><th>Expected total cost</th></tr></thead><tbody>
          {d.plans.map(pl => <tr key={pl.action} className={pl.selected ? 'selected' : ''}><td>{pl.action}{pl.selected && <span className="pill verified">Selected</span>}</td>
            <td>{kwh(pl.saving)}</td><td>{inr(pl.impact.inr)}</td><td>{pct(pl.p_disrupt)}</td><td>{comfort(pl)}</td><td><b>{inr(pl.expected_cost_inr)}</b></td></tr>)}</tbody></table></div>
          : <p>No equipment in this room may be switched off, so the only plan is to keep running.</p>}
        {d.excluded.length > 0 && <p className="small"><b>Exclusion list for this room:</b> {d.excluded.map(x => x.label + ' (' + x.reason.toLowerCase() + ')').join('; ')}.</p>}
        <p className="muted small">Same planner as Plan comparison: expected cost = expected kWh × tariff + P(return) × comfort penalty. The room is treated as empty with its non-essential equipment on.</p>
      </>}
    </Card>
    <div className="grid two">
      <Card title="Campus business case" aside={<span className="muted">Annual, from the simulated history</span>}>
        <div className="whatif-controls">
          <Slider label="Labs like Computer Lab A" value={v.labs} min={0} max={200} step={5} onChange={set('labs')} show={x => fmt(x, 0)}/>
          <Slider label="Classrooms like the timetable rooms" value={v.classrooms} min={0} max={500} step={10} onChange={set('classrooms')} show={x => fmt(x, 0)}/>
          <Slider label="Share of avoidable use recovered" value={v.recovery} min={0} max={1} step={0.05} onChange={set('recovery')} show={pct}/>
          <Slider label="Kit and installation per room" value={v.kit_cost} min={1000} max={20000} step={500} onChange={set('kit_cost')} show={x => inr(x)}/>
        </div>
        {d && <div className="stats compact">
          <Stat label="Projected energy reduction" value={fmt(d.campus.annual_kwh, 0)} unit="kWh/yr" note={fmt(d.campus.annual_co2_kg / 1000, 1) + ' t CO₂ a year'}/>
          <Stat label="Projected cost reduction" value={inr(d.campus.annual_inr)} unit="/yr" note={'at ₹' + fmt(v.tariff, 1) + '/kWh, ' + d.campus.teaching_days_per_year + ' teaching days'}/>
          <Stat label="Payback" value={d.campus.payback_months == null ? '–' : fmt(d.campus.payback_months, 1)} unit="months" note={'kit cost ' + inr(d.campus.kit_total_inr)}/>
        </div>}
        <p className="muted small">Full recovery assumes every eligible switch-off happens. Reduce the share to allow for missed actions and returning occupants. These figures use simulated demand and exclude fixed charges. {d && d.sources.kit}</p>
      </Card>
      <Card title="Peak demand and the maximum-demand charge" aside={<span className="muted">Next 24 h, 7 monitored rooms</span>}>
        {d && <>
          <div className="stats compact">
            <Stat label="Forecast peak" value={fmt(d.demand.peak_kw, 1)} unit="kW" note={fmt(d.demand.peak_kva, 1) + ' kVA at ' + time(d.demand.peak_time) + ' IST'}/>
            <Stat label="Peak without predicted waste" value={fmt(d.demand.peak_after_kw, 1)} unit="kW" note={'at ' + time(d.demand.peak_after_time) + ' IST'}/>
            <Stat label="Demand charge" value={inr(d.demand.demand_charge_inr_month)} unit="/month" note={'₹' + fmt(d.demand.rate_inr_per_kva_month, 0) + '/kVA, PF ' + d.demand.power_factor}/>
          </div>
          <p className="small">{d.demand.finding}</p>
          <p className="muted small">{d.sources.demand}</p>
        </>}
      </Card>
    </div>
  </>;
}

function Schedule({revision}) {
  const [v, setV] = useState({staff: 1, tariff: 7.2, penalty: 50, tod_surcharge: 0});
  const [d, setD] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const q = Object.entries(v).map(([k, x]) => k + '=' + x).join('&');
    const timer = setTimeout(() => request('/campus-plan?' + q).then(r => { setD(r); setError(''); }).catch(e => setError(e.message)), 200);
    return () => clearTimeout(timer);
  }, [JSON.stringify(v), revision]);  // eslint-disable-line react-hooks/exhaustive-deps
  const set = key => value => setV(s => ({...s, [key]: value}));
  return <>
    <Card title="Constraints and prices" aside={<span className="muted">Re-solved on every change and every simulated interval</span>}>
      <div className="whatif-controls">
        <Slider label="Switch-offs one staff round can do per 15 min" value={v.staff} min={1} max={5} step={1} onChange={set('staff')} show={x => fmt(x, 0)}/>
        <Slider label="Energy tariff" value={v.tariff} min={3} max={15} step={0.1} onChange={set('tariff')} show={x => '₹' + fmt(x, 1) + '/kWh'}/>
        <Slider label="Comfort penalty per return" value={v.penalty} min={0} max={300} step={5} onChange={set('penalty')} show={x => '₹' + fmt(x, 0)}/>
        <Slider label="Time-of-day surcharge 18:00–22:00" value={v.tod_surcharge} min={0} max={0.5} step={0.05} onChange={set('tod_surcharge')} show={pct}/>
      </div>
      {d && <p className="small"><b>Formulation.</b> {d.formulation}</p>}
      <Method title="Why this is a solver, not a rule">The switch-off plan is a CP-SAT constraint model (Google OR-Tools). It chooses one switch-off slot per room to minimise expected cost, while never exceeding the number of rooms one staff round can physically visit per 15 minutes and never touching protected equipment. A timer can't respect staff capacity or return risk.</Method>
    </Card>
    {error && <p className="message">{error}</p>}
    {d && <>
      <div className="stats">
        <Stat label="Saving if approved" value={fmt(d.totals.saving_kwh)} unit="kWh" note={impact(d.totals.saving)}/>
        <Stat label="Expected cost" value={inr(d.totals.expected_cost_inr)} note={'vs ' + inr(d.totals.keep_cost_inr) + ' if everything keeps running'}/>
        <Stat label="Rooms scheduled" value={d.rows.length} note={d.excluded.length + ' not schedulable now'}/>
        <Stat label="Solver" value={d.solver.startsWith('OR-Tools') ? 'CP-SAT' : 'Fallback'} note={d.solver}/>
      </div>
      <Card title={'Schedule from ' + time(d.clock) + ' IST'}>
        {d.rows.length ? <div className="scroll"><table><thead><tr><th>Room</th><th>Switch off</th><th>Equipment</th><th>Kept on (exclusion list)</th><th>Saving</th><th>₹ · CO₂</th><th>P(return)</th><th>Comfort-impact</th><th>Expected cost</th></tr></thead><tbody>
          {d.rows.map(r => <tr key={r.room}><td><a href={'#/dashboard/room/' + r.room}>{r.name}</a></td><td><b>{r.switch_off ? time(r.switch_off) + ' IST' : 'Keep running to ' + time(r.day_end)}</b></td>
            <td>{r.equipment.join(', ')} ({kw(r.kw)})</td><td>{r.kept_on.join(', ') || '–'}</td><td>{kwh(r.saving_kwh)}</td><td>{impact(r.impact)}</td><td>{pct(r.p_return)}</td><td>{fmt(r.comfort_minutes)} min</td><td>{inr(r.expected_cost_inr)}</td></tr>)}</tbody></table></div>
          : <p>No room can be scheduled right now. Use “Jump to a demo case”: 13:00 IST schedules the BMSIT lab CVR 411C and Room 402 together, 16:30 IST schedules Computer Lab A.</p>}
        {d.excluded.length > 0 && <><h3>Not scheduled</h3><ul className="small">{d.excluded.map(e => <li key={e.room}><b>{e.name}</b>: {e.reason}</li>)}</ul></>}
        <p className="muted small">{d.note} With one staff round per 15 minutes, two rooms that end together cannot both be switched in the same slot, so the solver delays the one that costs least to delay.</p>
      </Card>
    </>}
  </>;
}

function Consolidation({revision}) {
  const state = useData('/consolidation', revision);
  return <Loader state={state}>{d => <>
    <div className="stats">
      <Stat label="Room-days freed per week" value={d.room_days_freed_per_week} note={d.moves.length + ' lecture moves, same block, same time'}/>
      <Stat label="Saving per week" value={fmt(d.weekly.kwh, 1)} unit="kWh" note={impact(d.weekly)}/>
      <Stat label={'Saving per semester (' + d.semester_weeks + ' weeks)'} value={fmt(d.semester.kwh, 0)} unit="kWh" note={impact(d.semester)}/>
    </div>
    <Card title="Finding">
      <p className="lede-sm">The verified CSE V semester timetable is already tightly packed. Emptying a classroom for a whole day is possible on {d.room_days_freed_per_week} room-day(s) a week, by moving {d.moves.length} lectures to a free room in the same block at the same time. The saving is small, so switching rooms off after class (Plan comparison and Campus schedule) matters far more than reshuffling this timetable.</p>
      <p className="muted small">{d.method}</p>
    </Card>
    <Card title="Proposed moves" aside={<span className="muted">For the timetable committee, not automatic</span>}>
      {d.moves.length ? <div className="scroll"><table><thead><tr><th>Day</th><th>Section</th><th>Lecture</th><th>Time</th><th>From</th><th>To</th><th>Source</th></tr></thead><tbody>
        {d.moves.map((m, i) => <tr key={i}><td>{m.day}</td><td>{m.section}</td><td>{m.subject}</td><td>{m.time}</td><td>{m.from}</td><td><b>{m.to}</b></td><td><a href={m.source + '#page=' + m.source_page} target="_blank" rel="noreferrer">PDF p.{m.source_page}</a></td></tr>)}</tbody></table></div>
        : <p>No room can be emptied for a whole day without moving lectures into occupied rooms.</p>}
    </Card>
    <Card title="Rooms in use by block and day">
      <div className="scroll"><table><thead><tr><th>Day</th><th>Block</th><th>Lectures</th><th>Rooms used now</th><th>Rooms after</th><th>Room kept off all day</th></tr></thead><tbody>
        {d.days.map(x => <tr key={x.day + x.block}><td>{x.day}</td><td>{x.block}</td><td>{x.classes}</td><td>{x.rooms_now.length}</td><td>{x.rooms_after.length}</td><td>{x.freed.join(', ') || '–'}</td></tr>)}</tbody></table></div>
      <ul className="small muted">{d.assumptions.map(a => <li key={a}>{a}</li>)}</ul>
    </Card>
  </>}</Loader>;
}

function Tonight({state, revision}) {
  const plan = useData('/campus-plan', revision);
  const wo = useData('/insights', revision);
  const orders = wo.data?.work_orders?.items || [];
  function csv() {
    const rows = [['id', 'room', 'priority', 'status', 'title', 'body'], ...orders.map(w => [w.id, w.room, w.priority, w.status, w.title, w.body])];
    const text = rows.map(r => r.map(x => '"' + String(x).replaceAll('"', '""') + '"').join(',')).join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], {type: 'text/csv'}));
    a.download = 'wattwise-work-orders.csv';
    a.click();
    URL.revokeObjectURL(a.href);
  }
  const mail = 'mailto:?subject=' + encodeURIComponent('WattWise work orders') + '&body=' + encodeURIComponent(orders.map(w => w.id + ' · ' + w.title + '\n' + w.body).join('\n\n'));
  return <Loader state={state}>{d => <>
    <p className="lede">The facilities manager's daily view: every switch-off the system recommends right now, ranked by rupees saved, each with its evidence and a one-click decision. The AI never acts on its own: it recommends, a person approves, and the server re-checks occupancy, freshness, permissions and expiry at execution.</p>
    <Card title="Awaiting your approval" aside={<span className="muted">{d.pending.length} pending</span>}>
      {d.pending.length ? <div className="scroll"><table><thead><tr><th>Room</th><th>Recommended</th><th>Saving</th><th>₹ · CO₂</th><th>Expires</th><th></th></tr></thead><tbody>
        {d.pending.slice().sort((a, b) => (b.estimated_kwh || 0) - (a.estimated_kwh || 0)).map(r => <tr key={r.id}><td>{r.room_name}</td><td>{r.selected_action}</td><td>{kwh(r.estimated_kwh)}</td>
          <td>{impact(r.impact)}</td><td>{time(r.expiry)} IST</td><td><a className="button primary" href="#/optimization">Review and approve</a></td></tr>)}</tbody></table></div>
        : <p>No switch-off is awaiting approval at this time. Use the demo case selector: 16:30 IST for Computer Lab A.</p>}
    </Card>
    <Card title="Rest of the evening, ranked by ₹ saved" aside={<span className="muted">From the CP-SAT campus schedule</span>}>
      {plan.data ? (plan.data.rows.length ? <div className="scroll"><table><thead><tr><th>#</th><th>Room</th><th>Switch off</th><th>Equipment</th><th>Saving</th><th>₹ · CO₂</th><th>Return risk</th></tr></thead><tbody>
        {plan.data.rows.slice().sort((a, b) => b.impact.inr - a.impact.inr).map((r, i) => <tr key={r.room}><td>{i + 1}</td><td>{r.name}</td><td><b>{r.switch_off ? time(r.switch_off) + ' IST' : 'Keep running'}</b></td>
          <td>{r.equipment.join(', ')}</td><td>{kwh(r.saving_kwh)}</td><td>{impact(r.impact)}</td><td>{pct(r.p_return)}</td></tr>)}</tbody></table></div>
        : <p>Nothing else to schedule now. {plan.data.excluded.map(e => e.name + ': ' + e.reason).join('; ')}.</p>) : <p className="loading">Loading…</p>}
    </Card>
    <Card title="Work orders for the facilities team" aside={<div className="row-actions"><button onClick={csv} disabled={!orders.length}>Export CSV</button><a className="button" href={mail}>Email draft</a></div>}>
      {orders.length ? <ul className="small">{orders.map(w => <li key={w.id}><code>{w.id}</code> <b>{w.title}</b> · {w.status}. {w.body}</li>)}</ul> : <p>No work orders yet.</p>}
      <p className="muted small">Drafted from recorded evidence with fixed templates. Export goes to your own computer or email client; WattWise sends nothing itself.</p>
    </Card>
  </>}</Loader>;
}
