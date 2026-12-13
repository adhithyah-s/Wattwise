import React from 'react';
import {fmt, kw, kwh, time, stamp, pct, inr, co2} from '../api/client';
import {useData, Loader, Card, Stat} from '../components/common';
import {LineChart} from '../components/charts';

export default function RealMeter({revision, clock}) {
  const state = useData('/real-meter', revision);
  return <Loader state={state}>{d => !d.available ? <Card title="Real meter"><p>{d.message}</p></Card> : <>
    <div className="message real-banner"><span className="pill real">Real meter · replayed</span> Every other room in this demo is simulated and labelled so. This meter is not: its readings are real 15-minute demand from La Trobe University meter 5 (UNICON open dataset). They are replayed onto the simulation clock with the same weekday and time of day, then pass through the same ingestion checks as device data. The reading shown now was taken at {d.real_time.replace('T', ' ')} Melbourne time.</div>
    <div className="stats">
      <Stat label="Demand now (real)" value={fmt(d.latest.kw, 1)} unit="kW" note={'Interval ending ' + time(d.latest.time) + ' on the simulation clock'}/>
      <Stat label="Learned after-hours base" value={fmt(d.base_load_kw, 1)} unit="kW" note={'Flag above ' + fmt(d.threshold_kw, 1) + ' kW after 19:00, before 07:00 and at weekends'}/>
      <Stat label="After-hours excess today" value={fmt(d.flag.excess_kwh_today, 1)} unit="kWh" note={d.flag.intervals_today + ' intervals above base' + (d.flag.active ? ' · flagged now' : '')}/>
      {d.evaluation && <Stat label="Forecast error, held-out week" value={fmt(d.evaluation.model_mae_kw, 1)} unit="kW" note={'vs ' + fmt(d.evaluation.baseline_mae_kw, 1) + ' kW same-time-last-week · ' + pct(d.evaluation.improvement) + ' lower'}/>}
      {d.evaluation && <Stat label="80% interval coverage" value={pct(d.evaluation.interval_coverage_80)} note={'Raw quantile models: ' + pct(d.evaluation.interval_coverage_80_raw) + '. Split-conformal calibration on the week before the test week.'}/>}
      <Stat label="Readings ingested" value={d.ingestion.stored.toLocaleString('en-GB')} note={d.ingestion.accepted + ' new this request · ' + d.ingestion.duplicates + ' duplicates · ' + d.ingestion.rejected + ' rejected'}/>
    </div>
    <Card title="Real demand vs forecast, today" aside={<span className="muted">kW · issued {stamp(d.forecast.issued)}</span>}>
      <LineChart points={d.forecast.points} unit="kW" label="Real meter demand against the day-ahead forecast"
        nowIndex={d.forecast.points.findIndex(p => p.time === d.latest.time)}
        band={{label: '80% interval (calibrated)', color: '#c2185b'}}
        series={[{key: 'actual', label: 'Actual (real meter)', color: '#191919'},
                 {key: 'predicted', label: 'LightGBM forecast', color: '#c2185b'},
                 {key: 'baseline', label: 'Same time last week', color: '#f47230', dash: true}]}/>
      <p className="muted small">{d.forecast.model}. Inputs: {d.forecast.features.join(', ')}. Trained on {d.forecast.train_intervals.toLocaleString('en-GB')} real intervals before today, never on today's readings. What drives the forecast: {d.forecast.factors.map(f => f.name + ' ' + pct(f.share)).join(' · ')} (mean |TreeSHAP|).</p>
    </Card>
    <div className="grid two">
      <Card title="Plan for tonight (advisory)">
        <div className="scroll"><table><thead><tr><th>Plan</th><th>Saving</th><th>Time-of-day ₹</th><th>CO₂</th><th>How</th></tr></thead>
          <tbody>{d.plans.map(p => <tr key={p.name}><td>{p.name}</td><td>{kwh(p.kwh_saved)}</td><td>{inr(p.inr)}</td><td>{co2(p.co2_kg)}</td><td className="small">{p.note}</td></tr>)}</tbody></table></div>
        <p className="muted small">{d.verification}</p>
      </Card>
      <Card title="How this closes the real-data loop">
        <ol className="small">
          <li><b>Ingest.</b> Each real reading up to the clock passes the device checks (15-minute boundary, not in the future, plausible range, no duplicates) into the database.</li>
          <li><b>Forecast.</b> LightGBM trains only on stored readings before today; the interval is conformal-calibrated on a separate week.</li>
          <li><b>Flag.</b> After-hours demand above the learned base load is flagged as waste.</li>
          <li><b>Plan.</b> A setback to the base load is priced with the time-of-day tariff and hourly carbon.</li>
          <li><b>Verify.</b> On a live meter, an approved action is verified against this forecast counterfactual.</li>
        </ol>
        <p className="muted small">Source: {d.citation}. Stream further readings from a device or the replay script <code>scripts/replay_real_meter.py</code> with <code>POST /api/ingest/real-meter</code>.</p>
      </Card>
    </div>
  </>}</Loader>;
}
