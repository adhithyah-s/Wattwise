import React from 'react';
import {stamp} from '../api/client';
import {useData, Loader, Card, Tag} from '../components/common';

export default function DataQuality({revision}) {
  const state = useData('/data-quality', revision);
  return <Loader state={state}>{d => <>
    <Card title="Ingested meter and occupancy data" aside={<span className="muted">{d.ingested.measurements} validated measurements</span>}>
      <p className="small">Devices post aggregate readings to <code>POST /api/ingest/readings</code> (CSV or JSON) with a per-device key. Each row is validated, resends are deduplicated, and bad rows are quarantined with a reason. Only aggregate occupant counts are accepted; any extra field such as a MAC address rejects the row. Ingested data is stored separately: the demo forecasts and planner still run on the simulated meters.</p>
      <p className="small">Registered devices: {d.devices.map(x => x.device_id + ' → ' + x.rooms.join(', ')).join('; ') || 'none'}. Checks: {d.ingested.checks.join('; ')}.</p>
      {d.ingested.rooms.length ? <div className="scroll"><table><thead><tr><th>Room</th><th>Rows</th><th>First</th><th>Last</th><th>Missing intervals</th><th>Flatlines</th><th>Outliers</th><th>No occupancy</th><th>Quarantined</th></tr></thead><tbody>
        {d.ingested.rooms.map(r => <tr key={r.room}><td>{r.name}</td><td>{r.rows}</td><td>{r.first ? stamp(r.first) : '–'}</td><td>{r.last ? stamp(r.last) : '–'}</td><td>{r.missing_intervals}</td>
          <td>{r.flatline_runs}</td><td>{r.outlier_count}</td><td>{r.missing_occupancy}</td><td>{Object.entries(r.quarantined).map(([k, v]) => v + ' × ' + k).join('; ') || '0'}</td></tr>)}</tbody></table></div>
        : <p>No device data has been ingested yet. See <code>examples/README.md</code> to post the sample CSV.</p>}
    </Card>
    {d.ingested.recent_quarantine.length > 0 && <Card title="Recently quarantined rows">
      <div className="scroll"><table><thead><tr><th>Received</th><th>Source</th><th>Row</th><th>Reason</th><th>Raw</th></tr></thead><tbody>
        {d.ingested.recent_quarantine.map((q, i) => <tr key={i}><td>{stamp(q.received)}</td><td>{q.source}</td><td>{q.row}</td><td>{q.reason}</td><td><code>{q.raw}</code></td></tr>)}</tbody></table></div>
    </Card>}
    <Card title="Simulation data" aside={<Tag/>}>
      <p className="small">{d.simulation.readings} simulated readings in the current run · {d.simulation.missing_kw} missing values · {d.simulation.not_complete} incomplete.</p>
    </Card>
  </>}</Loader>;
}
