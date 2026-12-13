import React from 'react';
import {stamp} from '../api/client';
import {useData, Loader, Card, Tag} from '../components/common';

export default function DataQuality({revision, act, busy}) {
  const state = useData('/data-quality', revision);
  return <Loader state={state}>{d => <>
    <Card title="Simulated meter and occupancy data" aside={<Tag/>}>
      <p className="small">The demo dashboard, forecasts and optimizer run on these readings. Each room gets one reading every 15 minutes up to the simulation clock.
        {' '}{d.simulation.readings.toLocaleString()} readings in the current run · {d.simulation.missing_kw} missing meter values · {d.simulation.not_complete} incomplete.</p>
      <div className="scroll"><table><thead><tr><th>Room</th><th>Readings</th><th>From</th><th>To</th><th>Missing intervals</th><th>Missing kW</th><th>Missing occupancy</th><th>Incomplete</th><th>Status</th></tr></thead><tbody>
        {d.simulation.rooms.map(r => {
          const issues = r.missing_intervals + r.missing_kw + r.missing_occupancy + r.not_complete;
          return <tr key={r.room}><td>{r.name}</td><td>{r.rows.toLocaleString()}</td><td>{r.first ? stamp(r.first) : '–'}</td><td>{r.last ? stamp(r.last) : '–'}</td>
            <td>{r.missing_intervals}</td><td>{r.missing_kw}</td><td>{r.missing_occupancy}</td><td>{r.not_complete}</td>
            <td><span className={'status ' + (!r.rows ? 'bad' : issues ? 'warn' : 'good')}>{!r.rows ? 'No data' : issues ? 'Check gaps' : 'Complete'}</span></td></tr>;
        })}</tbody></table></div>
    </Card>
    <Card title="Real device data" aside={<span className="muted">{d.ingested.measurements} validated measurements</span>}>
      <p className="small">This section is for real meters and people counters. They post readings to <code>POST /api/ingest/readings</code> with a device key. Every row is checked, repeated rows are ignored, and bad rows are set aside with a reason. Device data is stored separately and does not change the simulated demo above.</p>
      <p className="small">Registered devices: {d.devices.map(x => x.device_id + ' → ' + x.rooms.join(', ')).join('; ') || 'none'}.</p>
      <p className="small">Checks: {d.ingested.checks.join('; ')}.</p>
      {d.ingested.rooms.length ? <div className="scroll"><table><thead><tr><th>Room</th><th>Rows</th><th>First</th><th>Last</th><th>Missing intervals</th><th>Flatlines</th><th>Outliers</th><th>No occupancy</th><th>Rejected</th></tr></thead><tbody>
        {d.ingested.rooms.map(r => <tr key={r.room}><td>{r.name}</td><td>{r.rows}</td><td>{r.first ? stamp(r.first) : '–'}</td><td>{r.last ? stamp(r.last) : '–'}</td><td>{r.missing_intervals}</td>
          <td>{r.flatline_runs}</td><td>{r.outlier_count}</td><td>{r.missing_occupancy}</td><td>{Object.entries(r.quarantined).map(([k, v]) => v + ' × ' + k).join('; ') || '0'}</td></tr>)}</tbody></table></div>
        : <div className="empty-note"><p><b>No real device has sent data yet.</b> No hardware is connected in this demo, so this section starts empty. Load a small sample batch to see how the checks work: four good readings for Computer Lab A and three bad rows (a time off the 15-minute mark, an extra MAC address field, and an impossible 999 kW).</p>
          <button className="primary" disabled={busy} onClick={() => act('/data-quality/sample', {}, 'Sample device data loaded.')}>Load sample device data</button></div>}
    </Card>
    {d.ingested.recent_quarantine.length > 0 && <Card title="Recently rejected rows">
      <div className="scroll"><table><thead><tr><th>Received</th><th>Source</th><th>Row</th><th>Reason</th><th>Room</th></tr></thead><tbody>
        {d.ingested.recent_quarantine.map((q, i) => <tr key={i}><td>{stamp(q.received)}</td><td>{q.source}</td><td>{q.row}</td><td>{q.reason}</td><td><code>{q.room || '—'}</code></td></tr>)}</tbody></table></div>
    </Card>}
  </>}</Loader>;
}
