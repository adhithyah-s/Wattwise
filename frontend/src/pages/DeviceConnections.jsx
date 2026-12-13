import React, {useState} from 'react';
import {request} from '../api/client';

export function SignalTable({rows, timezone}) {
  const time = value => value ? new Date(value).toLocaleString(undefined,{timeZone:timezone}) : '—';
  return <section className="card"><h2>Latest meter and occupancy readings</h2>
    <p>Times in {timezone}. Readings older than 30 minutes are marked stale.</p>
    <div className="scroll"><table><thead><tr>{['Room','Signal','Value','Reading time','Received','Source','Status'].map(h=><th key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map(r=>{
      const age=Date.now()-Date.parse(r.last_reading);
      const status=r.source==='Timetable estimate'?'Estimated':!r.last_reading?'Awaiting data':age<0?'Future timestamp':age>1800000?'Stale':'Current';
      return <tr key={r.room+r.signal}><td>{r.room}</td><td>{r.signal}</td><td>{r.value??'—'}</td><td>{time(r.last_reading)}</td>
        <td>{time(r.received)}</td><td>{r.source??'—'}{r.basis?' · '+r.basis:''}</td><td>{status}</td></tr>;
    })}</tbody></table></div></section>;
}

export function DeviceConnections({rooms,devices,refresh,open}) {
  const [room,setRoom]=useState(''),[token,setToken]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const selected=room || rooms[0]?.room;
  const connected=devices.includes(selected);
  async function connect() {
    if(connected && !window.confirm('Replace this room’s key? Devices using its old key will need the new one.'))return;
    setBusy(true); setError('');
    try {
      const result=await request('/account/devices/key?room='+encodeURIComponent(selected),{});
      setToken(result.key); await refresh();
    } catch(e){setError(e.message);} finally {setBusy(false);}
  }
  const end=new Date(Math.floor(Date.now()/900000)*900000).toISOString();
  return <details className="card" open={open || !!token}><summary>Connect a room meter or occupancy counter</summary>
    <p>Choose a room and give its key to the device or meter gateway that sends readings.</p>
    <label>Room <select disabled={busy} value={selected} onChange={e=>{setRoom(e.target.value);setToken('');setError('');}}>
      {rooms.map(r=><option key={r.room} value={r.room}>{r.name} ({r.room})</option>)}</select></label>{' '}
    <button disabled={busy||!selected} onClick={connect}>{connected?'Replace room key':'Create room key'}</button>
    {token && <p>Copy this key now. <code>{token}</code> <button onClick={()=>setToken('')}>Hide key</button></p>}
    {error && <p role="alert">{error}</p>}
    <p>Send JSON to <code>POST {location.origin}/api/campus/readings</code> with the <code>X-Device-Key</code> header.
    A physical device needs a reachable server address. Use average kW for a completed 15-minute interval. Send occupancy whenever the count changes and at least every 30 minutes to keep it current. A count-only reading can use the actual timestamp.</p>
    <pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify({interval_end:end,kw:2.4,occupants:0},null,2)}</pre>
  </details>;
}
