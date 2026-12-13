import React, {useEffect, useRef, useState} from 'react';
import {fmt, kw, kwh, stamp, time, date, inr, co2, pct, request, AuthError} from '../api/client';
import {Loader, Card, Stat, Tag, Tabs, Method} from '../components/common';
import {LineChart, BarChart} from '../components/charts';

// Each room is a separate server request, and on the hosted build every request has to load the
// database first, so switching rooms used to wait about a second. Keep every room's answer for the
// current simulation clock and fetch the other rooms in the background once the first one is shown.
function useForecasts(room, revision) {
  const [store, setStore] = useState({revision, data: {}, error: ''});
  const pending = useRef(new Set());
  const current = store.revision === revision ? store : {revision, data: {}, error: ''};
  useEffect(() => { pending.current = new Set(); setStore(s => s.revision === revision ? s : {revision, data: {}, error: ''}); }, [revision]);

  function load(key) {
    if (pending.current.has(key)) return Promise.resolve();
    pending.current.add(key);
    return request('/forecasting?room=' + key)
      .then(d => setStore(s => s.revision === revision ? {...s, data: {...s.data, [key]: d}} : s))
      .catch(e => { pending.current.delete(key); if (key === room && !(e instanceof AuthError)) setStore(s => ({...s, error: e.message})); });
  }

  useEffect(() => { if (!current.data[room]) load(room); }, [room, revision]);  // eslint-disable-line react-hooks/exhaustive-deps

  const shown = current.data[room];
  useEffect(() => {
    if (!shown) return;
    const rest = ['all', ...shown.rooms.map(r => r.id)].filter(k => k !== room && !current.data[k]);
    let stop = false;
    (async () => { for (const key of rest) { if (stop) return; await load(key); } })();  // one at a time, to stay light on the server
    return () => { stop = true; };
  }, [!!shown, revision]);  // eslint-disable-line react-hooks/exhaustive-deps

  return {data: shown || null, error: shown ? '' : current.error, loading: !shown};
}

export default function Forecasting({revision, path}) {
  const room = path[1] || 'all';
  const state = useForecasts(room, revision);
  return <>
    <div className="page-head"><div><p className="eyebrow">Forecasting</p><h1>Next-day demand forecast</h1></div>
      <Tabs items={[['/forecasting', 'Forecast and waste prediction']]} current="/forecasting"/></div>
    <Loader state={state}>{d => <Body d={d} room={d.room}/>}</Loader>
  </>;
}

function Body({d, room}) {
  const nowIndex = d.series.findIndex(p => p.time === d.issued);
  const ev = d.evaluation;
  const selected = d.rooms.find(r => r.id === room);
  const contributions = d.contributions;
  return <>
    <div className="stats">
      <Stat label="Forecast issued" value={time(d.issued)} unit="IST" note={date(d.issued) + ' · simulation clock'}/>
      <Stat label="Model version" value="LightGBM v2" note={d.model + ' · one model per room'}/>
      <Stat label="Horizon" value={d.horizon.intervals} unit="× 15 min" note={stamp(d.horizon.from) + ' → ' + stamp(d.horizon.to)}/>
      <Stat label="Training period" value={dm(ev.train_from) + ' – ' + dm(ev.train_through)} note={ev.train_from.slice(0, 4) + ' · simulated readings'}/>
      <Stat label="Held-out evaluation" value={dm(ev.test_from) + ' – ' + dm(ev.test_through)} note="Final week, never used in training"/>
      {d.peak && <Stat label="Next-24 h campus peak" value={fmt(d.peak.kw, 1)} unit="kW" note={'80% range ' + fmt(d.peak.lo_kw, 1) + '–' + fmt(d.peak.hi_kw, 1) + ' kW · ' + fmt(d.peak.kva, 1) + ' kVA at ' + time(d.peak.time) + ' IST'}/>}
    </div>
    <Card title="Actual vs forecast vs weekly baseline" aside={<div className="filters"><label>Room<select value={room} onChange={e => { location.hash = e.target.value === 'all' ? '/forecasting' : '/forecasting/' + e.target.value; }}>
      <option value="all">Campus total (all rooms)</option>{d.rooms.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div>}>
      <LineChart points={d.series} unit="kW" nowIndex={nowIndex} label="Demand in kilowatts: actual, forecast and same-room same-time weekly baseline"
        band={room !== 'all' ? {label: '80% prediction interval', color: '#257de0'} : null}
        series={[{key: 'actual', label: 'Actual (simulated meter)', color: '#191919'}, {key: 'predicted', label: 'LightGBM forecast', color: '#257de0'},
                 {key: 'baseline', label: 'Weekly baseline (same room, same time)', color: '#f47230', dash: true}]}/>
      <p className="muted small">{room === 'all' ? 'Select a single room to see its 80% prediction interval. ' : ''}{d.guardrail} Right of the marker: the 96 predictions issued at {time(d.issued)} IST. Left: reconstructed model estimates for past intervals, alongside actual readings.</p>
      <Method title="Why the uncertainty band can be trusted">We don't just predict, we promise calibrated uncertainty, so an operator knows when to trust the forecast. Raw quantile models covered only about 70–78% of held-out readings with their "80%" band. Split-conformal calibration on a separate week widens the band just enough, and coverage moves to 75–84%. The same method on the real La Trobe meter (Dashboard → Real meter) lifts coverage from about 66% to 90%.</Method>
    </Card>
    <div className="grid two">
      <Card title="Held-out error (MAE)" aside={<span className="muted">kW, lower is better</span>}>
        <BarChart unit="kW" label="Mean absolute error per room for LightGBM and the weekly baseline"
          rows={d.rooms.map(r => ({label: r.name, values: {model: r.mae.model_mae_kw, base: r.mae.baseline_mae_kw}}))}
          series={[{key: 'model', label: 'LightGBM MAE', color: '#257de0'}, {key: 'base', label: 'Weekly baseline MAE', color: '#f47230'}]}/>
        <div className="scroll"><table><thead><tr><th>Room</th><th>MAE model / base</th><th>RMSE model / base</th><th>CV-RMSE model / base</th><th>sMAPE model</th><th>80% interval coverage (calibrated)</th><th>3-fold CV MAE model / base</th></tr></thead><tbody>
          {d.rooms.map(r => <tr key={r.id}><td>{r.name}</td><td>{fmt(r.mae.model_mae_kw, 3)} / {fmt(r.mae.baseline_mae_kw, 3)} kW</td>
            <td>{fmt(r.mae.model_rmse_kw, 3)} / {fmt(r.mae.baseline_rmse_kw, 3)} kW</td><td>{pct(r.mae.model_cv_rmse)} / {pct(r.mae.baseline_cv_rmse)}</td>
            <td>{pct(r.mae.model_smape)}</td><td>{pct(r.mae.interval_coverage_80)}{r.mae.interval_coverage_80_uncalibrated != null && <small className="muted"> (raw {pct(r.mae.interval_coverage_80_uncalibrated)})</small>}</td>
            <td>{fmt(r.mae.cv_mean.model_mae_kw, 3)} / {fmt(r.mae.cv_mean.baseline_mae_kw, 3)} kW</td></tr>)}</tbody></table></div>
        <h3>Rolling-origin evaluation, campus total</h3>
        <div className="scroll"><table><thead><tr><th>Fold (test week)</th><th>Model MAE</th><th>Baseline MAE</th><th>Model CV-RMSE</th><th>Baseline CV-RMSE</th></tr></thead><tbody>
          {ev.campus_folds.map((f, i) => <tr key={f.fold}><td>{f.fold}: {dm(ev.rooms[d.rooms[0].id].folds[i].test_from)} – {dm(ev.rooms[d.rooms[0].id].folds[i].test_through)}</td>
            <td>{fmt(f.model.mae_kw, 3)} kW</td><td>{fmt(f.baseline.mae_kw, 3)} kW</td><td>{pct(f.model.cv_rmse)}</td><td>{pct(f.baseline.cv_rmse)}</td></tr>)}</tbody></table></div>
        <p className="message small"><b>Read this before quoting the numbers.</b> {ev.data_note}</p>
      </Card>
      <Card title={'What drives the forecast' + (selected ? ': ' + selected.name : '')} aside={<span className="muted">kW, average over 96 intervals</span>}>
        {contributions ? <>
          <BarChart unit="kW" label="Average absolute contribution of each input group" height={210}
            rows={contributions.groups.map(g => ({label: g.group.replace(' (same time last week)', ''), values: {abs: g.mean_abs_kw}}))}
            series={[{key: 'abs', label: 'Average absolute contribution', color: '#6a4ce2'}]}/>
          <div className="scroll"><table><thead><tr><th>Input group</th><th>Net effect</th><th>Typical size</th></tr></thead><tbody>
            {contributions.groups.map(g => <tr key={g.group}><td>{g.group}</td><td>{g.mean_kw >= 0 ? '+' : ''}{fmt(g.mean_kw, 3)} kW</td><td>{fmt(g.mean_abs_kw, 3)} kW</td></tr>)}
            <tr><td>Model base value</td><td colSpan="2">{fmt(contributions.base_kw, 3)} kW</td></tr></tbody></table></div>
          <p className="muted small">{contributions.method}.</p></>
          : <p>{d.room === 'all' ? 'Select a single room to see TreeSHAP contributions for its forecast.'
              : 'Feature contributions are not available in this deployment: it runs an exported copy of the LightGBM trees, which cannot compute TreeSHAP values.'}</p>}
      </Card>
    </div>
    {ev.ablation && <Ablation a={ev.ablation} rooms={d.rooms}/>}
    <Card title="Forecast inputs and calendar assumptions">
      <div className="grid two inner">
        <ul className="inputs">{d.inputs.map(i => <li key={i.name}><b>{i.name}.</b> {i.detail}</li>)}</ul>
        <div>
          <div className="scroll"><table><thead><tr><th>Target date</th><th>Calendar</th><th>Events</th></tr></thead><tbody>
            {d.calendar.map(c => <tr key={c.date}><td>{c.date}</td><td>{!c.covered ? 'No verified calendar' : c.holiday ? 'Holiday: ' + c.holiday : c.instructional ? (c.assessment ? 'Instructional, assessment day' : 'Instructional day') : 'No classes'}</td>
              <td>{c.events.join('; ') || '–'}</td></tr>)}</tbody></table></div>
          <p className="small">Weather: {d.weather.label}, {fmt(d.weather.min_c, 1)}–{fmt(d.weather.max_c, 1)} °C.</p>
        </div>
      </div>
    </Card>
    <Card title="Predicted waste in the next 24 hours" aside={<span className="muted">kWh above expected idle load while no class is scheduled</span>}>
      <BarChart unit="kWh" label="Forecast energy, baseline energy and predicted waste per room for the next 24 hours"
        rows={d.rooms.map(r => ({label: r.name, values: {f: r.forecast_kwh, b: r.baseline_kwh, w: r.waste.kwh}}))}
        series={[{key: 'f', label: 'Forecast energy', color: '#257de0'}, {key: 'b', label: 'Weekly baseline energy', color: '#f47230'}, {key: 'w', label: 'Predicted waste', color: '#ec4647'}]}/>
      <div className="scroll"><table><thead><tr><th>Room</th><th>Schedule source</th><th>Scheduled intervals</th><th>Forecast energy</th><th>Peak</th><th>Predicted waste</th><th>Cost · CO₂</th><th>Likely waste windows (IST)</th></tr></thead><tbody>
        {d.rooms.map(r => <tr key={r.id}><td>{r.name}</td><td>{r.source === 'timetable' ? 'Verified timetable' : 'Demo scenario'}</td><td>{r.scheduled_intervals} of 96</td>
          <td>{kwh(r.forecast_kwh)}</td><td>{kw(r.peak_kw)}</td><td><b>{kwh(r.waste.kwh)}</b></td><td>{inr(r.waste.impact.inr)} · {co2(r.waste.impact.co2_kg)}</td>
          <td>{r.waste.windows.length ? r.waste.windows.slice(0, 3).map(w => time(w.start) + '–' + time(w.end) + ' (' + fmt(w.kwh) + ' kWh)').join(', ') + (r.waste.windows.length > 3 ? ` +${r.waste.windows.length - 3} more` : '')
            : r.id === 'server-c' ? 'Essential load, not waste' : 'None predicted'}</td></tr>)}</tbody></table></div>
      <p className="muted small">A predicted waste window is a forecast interval whose load exceeds the room's expected idle load by more than 0.15 kW when the timetable and calendar schedule no use. It is a prediction: the detector confirms waste only with metered readings and simulated occupancy.</p>
    </Card>
    <details className="card"><summary>All 96 predictions{selected ? ' for ' + selected.name : ' per room'}</summary>
      {Object.entries(d.per_room).map(([key, series]) => <div key={key} className="scroll tall"><h3>{d.rooms.find(r => r.id === key).name}</h3>
        <table><thead><tr><th>#</th><th>Interval end (IST)</th><th>Forecast</th><th>Weekly baseline</th></tr></thead><tbody>
          {series.map((p, i) => <tr key={p.time}><td>{i + 1}</td><td>{stamp(p.time)}</td><td>{kw(p.kw)}</td><td>{kw(p.baseline_kw)}</td></tr>)}</tbody></table></div>)}
    </details>
  </>;
}

const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function dm(iso) { return +iso.slice(8, 10) + ' ' + MON[+iso.slice(5, 7) - 1]; }

function Ablation({a, rooms}) {
  const c = a.campus;
  const rows = [['LightGBM with timetable and calendar', c.with_schedule], ['LightGBM without timetable and calendar', c.without_schedule],
                ['Weekly baseline (same time last week)', c.baseline]];
  return <Card title="Ablation: does the timetable improve the forecast?" aside={<span className="muted">Held-out week, campus total</span>}>
    <p className="lede-sm">Without the timetable and academic calendar, campus forecast error is <b>{pct(a.mae_increase_without_schedule)} higher</b> (MAE {fmt(c.with_schedule.mae_kw, 2)} → {fmt(c.without_schedule.mae_kw, 2)} kW).</p>
    <div className="grid two inner">
      <BarChart unit="kW" height={210} label="Campus MAE with and without schedule inputs, and the weekly baseline"
        rows={rows.map(([label, m]) => ({label: label.replace('LightGBM ', '').replace(' (same time last week)', ''), values: {mae: m.mae_kw}}))}
        series={[{key: 'mae', label: 'Campus MAE (kW)', color: '#257de0'}]}/>
      <div className="scroll"><table><thead><tr><th>Model</th><th>MAE</th><th>CV-RMSE</th><th>sMAPE</th></tr></thead><tbody>
        {rows.map(([label, m]) => <tr key={label}><td>{label}</td><td>{fmt(m.mae_kw, 3)} kW</td><td>{pct(m.cv_rmse)}</td><td>{pct(m.smape)}</td></tr>)}</tbody></table>
        <table><thead><tr><th>Room</th><th>MAE with</th><th>MAE without</th></tr></thead><tbody>
          {rooms.map(r => a.rooms[r.id] && <tr key={r.id}><td>{r.name}</td><td>{fmt(a.rooms[r.id].with_schedule.mae_kw, 3)} kW</td><td>{fmt(a.rooms[r.id].without_schedule.mae_kw, 3)} kW</td></tr>)}</tbody></table></div>
    </div>
    <p className="muted small">Removed inputs: {a.removed_features.join(', ')}. {a.note}</p>
  </Card>;
}
