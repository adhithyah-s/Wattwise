import React, {useEffect, useState} from 'react';
import {request, fmt, kw, time, pct, inr} from '../api/client';
import {useData, Loader, Card, Status, Tag} from '../components/common';
import {LineChart} from '../components/charts';

// Floor-plan layout of the digital twin: blocks and room tiles (SVG units). Rooms come from scenarios/floor.json.
const BLOCKS = [
  {name: 'Main block (demo scenario rooms)', x: 10, y: 10, w: 470, h: 150, rooms: ['lab-a', 'class-b', 'server-c']},
  {name: 'CSE block (verified timetable)', x: 500, y: 10, w: 320, h: 150, rooms: ['lab-cr-202', 'eab-206']},
  {name: 'CVR block', x: 10, y: 180, w: 230, h: 150, rooms: ['cvr-411c']},
  {name: 'EEE block', x: 260, y: 180, w: 220, h: 150, rooms: ['eee-402']},
  {name: 'Real meter (replayed open data)', x: 500, y: 180, w: 320, h: 150, rooms: ['real']},
];

export const STATE_COLORS = {
  occupied: ['#d6e8fb', '#257de0', 'Occupied'],
  waste: ['#fde3c8', '#e06a00', 'Powered but empty: waste'],
  review: ['#fff1c2', '#b98900', 'Review needed'],
  protected: ['#e7e0ff', '#6a4ce2', 'Essential load (protected)'],
  off: ['#e4e4e4', '#6b6b6b', 'Switched off or idle'],
  class: ['#d6f3e7', '#008a5c', 'Class in session or just ended'],
  real: ['#fbe0ea', '#c2185b', 'Real meter'],
};

export function roomState(r) {
  if (!r) return 'off';
  if (r.real) return 'real';
  const s = r.status;
  if (s === 'Waste suspected') return 'waste';
  if (s === 'Review needed' || s === 'Check meter') return 'review';
  if (s === 'Protected') return 'protected';
  if (s === 'Class just ended') return 'class';
  if (r.occupants > 0 || s === 'Occupied' || s === 'After-hours occupancy') return 'occupied';
  return 'off';
}

export default function Twin({revision, act, busy, clock, viewer}) {
  const overview = useData('/overview', revision);
  const real = useData('/real-meter', revision);
  const [selected, setSelected] = useState('lab-a');
  return <Loader state={overview}>{d => {
    const rooms = Object.fromEntries(d.rooms.map(r => [r.id, r]));
    const r = real.data?.available ? real.data : null;
    if (r) rooms.real = {id: 'real', name: 'La Trobe meter 5', kw: r.latest.kw, real: true, status: r.flag.active ? 'Waste suspected' : 'Real meter', occupants: null};
    const counts = Object.values(rooms).reduce((a, x) => ({...a, [roomState(x)]: (a[roomState(x)] || 0) + 1}), {});
    return <>
      <div className="twin-head">
        <p className="lede">A live digital twin of the monitored campus. Each tile is a room, coloured by what the meters, timetable and occupancy say right now. Click a room to see its forecast, its waste evidence and a what-if. Use the scrubber to move the day forward and watch waste appear and get cleared.</p>
        <Scrubber clock={clock} act={act} busy={busy}/>
      </div>
      <div className="twin">
        <Card className="twin-map" title={'Campus at ' + time(d.clock) + ' IST'} aside={<span className="muted">{fmt(d.demand_kw)} kW across {d.rooms.length} simulated rooms</span>}>
          <svg viewBox="0 0 830 340" role="img" aria-label="Floor plan of the campus digital twin">
            {BLOCKS.map(b => <g key={b.name}>
              <rect x={b.x} y={b.y} width={b.w} height={b.h} rx="10" className="twin-block"/>
              <text x={b.x + 10} y={b.y + 20} className="twin-block-label">{b.name}</text>
              {b.rooms.map((id, i) => {
                const room = rooms[id];
                const n = b.rooms.length;
                const w = (b.w - 20 - (n - 1) * 10) / n;
                const x = b.x + 10 + i * (w + 10), y = b.y + 32, h = b.h - 42;
                const st = roomState(room);
                const [fill, stroke] = STATE_COLORS[st];
                const isSel = selected === id;
                return <g key={id} className={'twin-room' + (st === 'waste' ? ' pulse' : '')} tabIndex="0" role="button"
                  aria-label={(room?.name || id) + ': ' + STATE_COLORS[st][2]} onClick={() => setSelected(id)}
                  onKeyDown={e => (e.key === 'Enter' || e.key === ' ') && setSelected(id)}>
                  <rect x={x} y={y} width={w} height={h} rx="8" fill={fill} stroke={stroke} strokeWidth={isSel ? 4 : 1.5}/>
                  <text x={x + 10} y={y + 22} className="twin-name">{room?.name || (id === 'real' ? 'Real meter (loading…)' : id)}</text>
                  <text x={x + 10} y={y + 50} className="twin-kw">{room ? fmt(room.kw, 1) + ' kW' : ''}</text>
                  <text x={x + 10} y={y + 72} className="twin-sub">{room ? (room.real ? 'Real readings, replayed' : room.occupants + ' people · idle ' + fmt(room.idle_kw, 2) + ' kW') : ''}</text>
                  <text x={x + 10} y={y + 92} className="twin-sub" fill={stroke}>{STATE_COLORS[st][2]}</text>
                </g>;
              })}
            </g>)}
          </svg>
          <ul className="legend">{Object.entries(STATE_COLORS).map(([k, [fill, stroke, label]]) =>
            <li key={k}><i className="swatch" style={{'--c': stroke}}/>{label}{counts[k] ? <b>{counts[k]}</b> : null}</li>)}</ul>
        </Card>
        <RoomPanel id={selected} room={rooms[selected]} real={r} revision={revision} act={act} busy={busy} clock={clock} viewer={viewer}/>
      </div>
    </>;
  }}</Loader>;
}

function Scrubber({clock, act, busy}) {
  const [target, setTarget] = useState(null);
  if (!clock) return null;
  const now = new Date(clock.clock);
  const minutes = now.getUTCHours() * 60 + now.getUTCMinutes() + 330; // IST minutes since midnight
  const start = (Math.ceil(minutes / 15) + 1) % 96;
  const slots = [];
  for (let m = Math.max(start * 15, minutes + 15); m <= 23 * 60 + 45; m += 15) slots.push(m);
  const label = m => String(Math.floor(m / 60) % 24).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
  const value = target ?? slots[0];
  return <div className="scrubber" role="group" aria-label="Time scrubber">
    <button disabled={busy} onClick={() => act('/simulation/advance', clock)}>+15 min</button>
    {slots.length > 0 && <>
      <input type="range" min={slots[0]} max={slots[slots.length - 1]} step="15" value={value} aria-label="Scrub to a later time today"
        onChange={e => setTarget(+e.target.value)}/>
      <button className="primary" disabled={busy} onClick={() => { act('/simulation/jump', {...clock, until: label(value)}); setTarget(null); }}>Run to {label(value)} IST</button>
    </>}
  </div>;
}

function RoomPanel({id, room, real, revision, act, busy, clock, viewer}) {
  if (id === 'real') return <RealPanel real={real}/>;
  return <RoomDetail key={id} id={id} room={room} revision={revision} act={act} busy={busy} clock={clock} viewer={viewer}/>;
}

function RoomDetail({id, room, revision, act, busy, clock, viewer}) {
  const detail = useData('/rooms/' + id, revision);
  const [p, setP] = useState(null);
  const [whatIf, setWhatIf] = useState(null);
  useEffect(() => {
    const t = setTimeout(() => {
      request('/what-if?room=' + id + (p == null ? '' : '&p_return=' + p)).then(setWhatIf).catch(() => setWhatIf(null));
    }, 150);
    return () => clearTimeout(t);
  }, [id, p, revision]);
  if (!room) return <Card title="Room"><p>Select a room.</p></Card>;
  const flag = room.flag;
  const best = whatIf?.plans?.find(pl => pl.action === whatIf.selected) || whatIf?.plans?.[0];
  return <Card className="twin-panel" title={room.name} aside={<Status value={room.status}/>}>
    <dl className="evidence">
      <div><dt>Now</dt><dd>{kw(room.kw)} vs idle {kw(room.idle_kw)} <Tag/></dd></div>
      <div><dt>People</dt><dd>{room.occupants} <Tag/></dd></div>
      <div><dt>Scheduled today</dt><dd>{room.sessions.length ? room.sessions.map(s => time(s[0]) + '–' + time(s[1])).join(', ') : 'None'}</dd></div>
      <div><dt>Equipment</dt><dd>{room.equipment.map(e => e.label + (e.essential ? ' (protected)' : '') + ': ' + e.state).join(' · ')}</dd></div>
      {flag && <div><dt>Waste evidence</dt><dd>{flag.stage}</dd></div>}
    </dl>
    {detail.data && <LineChart height={170} unit="kW" points={detail.data.series} label={'Demand in ' + room.name}
      nowIndex={detail.data.series.findIndex(pt => pt.time === clock?.clock)}
      series={[{key: 'actual', label: 'Actual', color: '#191919'}, {key: 'predicted', label: 'Forecast', color: '#257de0'}]}/>}
    <h3 className="small-head">What if the room were empty?</h3>
    {room.occupants > 0 && <p className="small"><b>Keep running now.</b> This room is occupied. The example below assumes everyone has left.</p>}
    {whatIf?.plans ? <>
      <label className="slider">Chance someone returns: <b>{pct(p ?? whatIf.inputs.p_return)}</b>
        <input type="range" min="0" max="0.95" step="0.05" value={p ?? whatIf.inputs.p_return} onChange={e => setP(+e.target.value)}/></label>
      <p>Empty-room scenario · <b>{best?.action}</b> · potential saving of {fmt(best?.saving)} kWh · expected cost {inr(best?.expected_cost_inr)}.
        {p != null && p >= 0.5 && best?.action === 'Keep running' && ' At this return risk the planner keeps the room on, so nobody is stranded.'}</p>
      <p className="muted small">Re-runs the expected-cost planner live. Nothing is stored or switched.</p>
    </> : <p className="muted small">{whatIf?.excluded?.length ? 'No switchable equipment: ' + whatIf.excluded.map(e => e.label + ' (' + e.reason + ')').join(', ') : 'No switchable equipment in this room.'}</p>}
    <div className="row-actions">
      {flag?.actionable && <a className="button primary" href="#/optimization">Compare plans and approve</a>}
      <button disabled={busy || viewer} onClick={() => act('/simulation/occupancy', {...clock, room: id, occupants: room.occupants ? 0 : 1},
        room.occupants ? 'Occupancy cleared in ' + room.name + ' (simulated).' : 'Someone walked into ' + room.name + ' (simulated).')}>
        {room.occupants ? 'Simulate: room empties' : 'Simulate: someone walks in'}</button>
      <a className="button" href={'#/dashboard/room/' + id}>Room detail</a>
    </div>
  </Card>;
}

function RealPanel({real}) {
  if (!real) return <Card title="Real meter"><p>Loading real readings…</p></Card>;
  const ev = real.evaluation;
  return <Card className="twin-panel" title="La Trobe University meter 5" aside={<span className="pill real">Real meter · replayed</span>}>
    <p>These are real 15-minute readings from a university building meter (UNICON open dataset), replayed onto the simulation clock with the same weekday and time of day. They go through ingestion, forecasting, the waste check and the planner.</p>
    <dl className="evidence">
      <div><dt>Now</dt><dd>{kw(real.latest.kw)} · learned after-hours base {kw(real.base_load_kw)}</dd></div>
      <div><dt>After-hours waste today</dt><dd>{real.flag.intervals_today} intervals above base · {fmt(real.flag.excess_kwh_today)} kWh</dd></div>
      {ev && <div><dt>Forecast error (held-out week)</dt><dd>{kw(ev.model_mae_kw)} vs {kw(ev.baseline_mae_kw)} same-time-last-week ({pct(ev.improvement)} lower)</dd></div>}
    </dl>
    <a className="button primary" href="#/dashboard/real">Open the real-meter view</a>
  </Card>;
}
