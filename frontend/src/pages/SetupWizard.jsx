import React, {useState} from 'react';
import {request, setCsrf} from '../api/client';
import OutdoorWeather from './OutdoorWeather';

const STEPS = ['Account', 'Rooms', 'Class schedule', 'Holidays', 'Occupancy', 'Equipment', 'Review'];
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const ROOM_TYPES = ['Classroom', 'Lab', 'Seminar hall', 'Office', 'Library', 'Other'];

export const OCCUPANCY_MODES = [
  ['timetable', 'Estimate from my timetable', 'During a scheduled class a room counts as full (its capacity). Outside class hours and on holidays it counts as empty. A sensor or a count you type on the dashboard replaces the estimate for 30 minutes.'],
  ['sensor', 'I will connect a sensor', 'A people counter sends counts to WattWise with a room key. Send an update at least every 30 minutes. You can generate keys at signup or later under Campus data. No external occupancy API key is required.'],
  ['csv', 'I will upload counts as a CSV', 'Upload past or daily counts in an “occupants” column with your meter readings. You can add more later under Edit campus data.'],
];

export function OccupancyChoice({value, onChange}) {
  return <div className="choice-list" role="radiogroup" aria-label="Occupancy source">
    {OCCUPANCY_MODES.map(([key, title, text]) => <label key={key} className={'choice' + (value === key ? ' selected' : '')}>
      <input type="radio" name="occupancy_mode" value={key} checked={value === key} onChange={() => onChange(key)}/>
      <span><b>{title}</b>{key === 'timetable' && <em className="pill">Recommended</em>}<br/><span className="muted small">{text}</span></span>
    </label>)}
  </div>;
}

let nextUid = 1;
const uid = () => nextUid++;
const cell = v => '"' + String(v ?? '').replaceAll('"', '""') + '"';
const csv = (header, rows) => rows.length ? header + '\n' + rows.map(r => r.map(cell).join(',')).join('\n') : '';
const slug = s => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'room';

export function parseCsv(text) {
  const rows = [[]]; let value = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { value += '"'; i++; } else if (c === '"') quoted = false; else value += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { rows.at(-1).push(value); value = ''; }
    else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; rows.at(-1).push(value); value = ''; rows.push([]); }
    else value += c;
  }
  rows.at(-1).push(value);
  const [head, ...body] = rows.filter(r => r.some(v => v.trim()));
  return (body || []).map(r => Object.fromEntries((head || []).map((h, i) => [h.trim().replace(/^﻿/, ''), (r[i] || '').trim()])));
}

function roomIds(rooms) {
  const used = new Set();
  return rooms.map(r => {
    let id = r.id || slug(r.name), n = 2;
    while (used.has(id)) id = slug(r.name) + '-' + n++;
    used.add(id); return id;
  });
}

function CsvUpload({label, value, onChange, onError}) {
  return <div className="csv-upload">
    {value ? <p className="small">Using your uploaded file ({value.trim().split(/\r?\n/).length - 1} rows). <button type="button" className="link" onClick={() => onChange('')}>Remove it and use the form</button></p> :
      <label>Or upload {/^[aeiou]/.test(label) ? "an" : "a"} {label} CSV instead<input type="file" accept=".csv,text/csv" onChange={async e => {
        const file = e.target.files[0]; if (!file) return;
        if (file.size > 2000000) { onError('Choose a CSV smaller than 2 MB.'); return; }
        onChange(await file.text());
      }}/></label>}
  </div>;
}

export default function SetupWizard({onComplete}) {
  const [step, setStep] = useState(0);
  const [account, setAccount] = useState({name: '', email: '', email2: '', password: ''});
  const [campus, setCampus] = useState({campus: '', timezone: 'Asia/Kolkata', tariff: '8', emissions: '0.71', outdoor_weather: undefined});
  const [rooms, setRooms] = useState([{uid: uid(), name: '', type: 'Classroom', capacity: ''}]);
  const [blocks, setBlocks] = useState([]);
  const [noSchedule, setNoSchedule] = useState([]);
  const [holidays, setHolidays] = useState([]);
  const [mode, setMode] = useState('timetable');
  const [equipment, setEquipment] = useState([]);
  const [files, setFiles] = useState({timetable: '', calendar: '', equipment: '', readings: ''});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [weatherBusy, setWeatherBusy] = useState(false);
  const [keys, setKeys] = useState(null);
  const [makeKeys, setMakeKeys] = useState(null);
  const [saved, setSaved] = useState(false);
  const wantKeys = makeKeys ?? mode === 'sensor';
  const [session, setSession] = useState(null);

  const ids = roomIds(rooms);
  const idOf = u => ids[rooms.findIndex(r => r.uid === u)];
  const nameOf = u => rooms.find(r => r.uid === u)?.name || 'Room';
  const file = (key, text) => setFiles(f => ({...f, [key]: text}));
  const editRoom = (u, patch) => setRooms(rs => rs.map(r => r.uid === u ? {...r, ...patch} : r));
  const editBlock = (i, patch) => setBlocks(bs => bs.map((b, j) => j === i ? {...b, ...patch} : b));

  function datasets() {
    return {
      rooms: csv('room,name,type,capacity,idle_kw', rooms.map((r, i) => [ids[i], r.name.trim(), r.type, r.capacity, r.idle_kw || ''])),
      timetable: files.timetable || csv('room,weekday,start,end,department,semester,section,subject,effective_from',
        blocks.flatMap(b => b.days.map(d => [idOf(b.room), d, b.start, b.end, '', '', '', 'Class', '']))),
      calendar: files.calendar || csv('date,event,type', holidays.map(h => [h.date, h.name.trim(), 'holiday'])),
      equipment: files.equipment || csv('room,equipment,category,rated_kw,current_kw,state,essential,shutdown_permitted',
        equipment.map(e => {const kw = Number(e.watts) / 1000; return [idOf(e.room), e.name.trim(), 'General', kw, kw, 'on', String(e.alwaysOn), String(!e.alwaysOn)];})),
      ...(mode === 'csv' && files.readings ? {readings: files.readings} : {}),
    };
  }

  function check() {
    if (step === 0) {
      if (!account.name.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(account.email.trim())) return 'Enter your full name and a valid email.';
      if (account.email2.trim().toLowerCase() !== account.email.trim().toLowerCase()) return 'The two email addresses do not match. Your email is your login, so check it carefully.';
      if (account.password.length < 10) return 'Use a password of at least 10 characters.';
      if (!campus.campus.trim()) return 'Enter your campus name.';
      if (!(Number(campus.tariff) >= 0) || !(Number(campus.emissions) >= 0) || campus.tariff === '' || campus.emissions === '') return 'Enter the tariff and emissions factor as numbers.';
    }
    if (step === 1) {
      if (!rooms.length) return 'Add at least one room.';
      const bad = rooms.find(r => !r.name.trim() || !/^\d+$/.test(String(r.capacity)) || Number(r.capacity) < 1);
      if (bad) return 'Give every room a name and a capacity of at least 1 person.';
      if (new Set(rooms.map(r => r.name.trim().toLowerCase())).size !== rooms.length)
        return 'Give each room a different name so you can tell them apart on the dashboard.';
      if (ids.some(id => id.length > 80)) return 'Use room IDs of at most 80 characters. Shorten the name or upload a rooms CSV with shorter IDs.';
    }
    if (step === 2 && !files.timetable) {
      const bad = blocks.find(b => !b.days.length || !b.start || !b.end || b.end <= b.start);
      if (bad) return 'Each class block for ' + nameOf(bad.room) + ' needs at least one day, and must end after it starts.';
    }
    if (step === 3 && !files.calendar && holidays.some(h => !h.date || !h.name.trim())) return 'Give every holiday a date and a name, or remove it.';
    if (step === 5 && !files.equipment && equipment.some(e => !e.name.trim() || !(Number(e.watts) > 0))) return 'Give every item a name and its power in watts, or remove it.';
    return '';
  }

  function next() {
    const problem = check();
    setError(problem);
    if (problem) return;
    if (step === 1) {
      // Every room starts with a weekday 9:00 to 16:00 schedule unless the person already set or removed one.
      const live = new Set(rooms.map(r => r.uid));
      setBlocks(bs => [...bs.filter(b => live.has(b.room)), ...rooms.filter(r => !bs.some(b => b.room === r.uid) && !noSchedule.includes(r.uid))
        .map(r => ({room: r.uid, days: DAYS.slice(0, 5), start: '09:00', end: '16:00'}))]);
      setEquipment(es => es.filter(e => live.has(e.room)));
    }
    setStep(s => s + 1);
  }

  async function create() {
    setBusy(true); setError('');
    try {
      const {email2, ...details} = account;
      const result = await request('/auth/register', {...details, ...campus, tariff: Number(campus.tariff), emissions: Number(campus.emissions),
        occupancy_mode: mode, datasets: datasets()});
      setCsrf(result.csrf);
      const made = [];
      if (wantKeys) {
        for (const [i, r] of rooms.entries()) {
          try {
            const {key} = await request('/account/devices/key?room=' + encodeURIComponent(ids[i]), {});
            made.push({name: r.name, room: ids[i], key});
          } catch {
            setError('Your account was created. Key setup stopped at ' + r.name + '. Finish connecting rooms under Campus data → Device keys.');
            break;
          }
        }
      }
      setSession(result); setKeys(made);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  if (keys) return <main className="page account-page">
    <h1>Your account is ready</h1>
    <section className="card recovery"><h2>Save your recovery code</h2>
      <p>If you forget your password, this code lets you set a new one from the login page. Write it down or store it in a password manager. It is shown only now.</p>
      <p className="recovery-code"><code>{session.recovery_code}</code> <button type="button" onClick={() => navigator.clipboard?.writeText(session.recovery_code)}>Copy</button></p>
      <label className="choice-inline"><input type="checkbox" checked={saved} onChange={e => setSaved(e.target.checked)}/><span>I have saved my recovery code</span></label>
    </section>
    {error && <p role="alert" className="message bad">{error}</p>}
    {keys.length > 0 && <section className="card"><h2>Your room device keys</h2>
      <p>Copy each key into the meter or people counter for that room now. Keys are shown only once. You can make a new key, or delete one, any time from the profile menu under Campus data.</p>
      <div className="scroll"><table><thead><tr><th>Room</th><th>Room ID</th><th>Key</th></tr></thead>
        <tbody>{keys.map(k => <tr key={k.room}><td>{k.name}</td><td><code>{k.room}</code></td><td><code className="key">{k.key}</code></td></tr>)}</tbody></table></div>
      <p className="small">Each sensor sends JSON such as <code>{'{"interval_end": "<time>", "occupants": 12}'}</code> to <code>POST {location.origin}/api/campus/readings</code> with the header <code>X-Device-Key</code>.</p></section>}
    <button className="primary big" disabled={!saved} onClick={() => onComplete(session)}>Go to my dashboard</button>
  </main>;

  const field = (obj, set, key, label, props = {}) => <label>{label}
    <input value={obj[key] ?? ''} onChange={e => set(o => ({...o, [key]: e.target.value}))} {...props}/></label>;

  return <main className="page account-page">
    <a href="#/login">← Login</a>
    <h1>Set up your campus</h1>
    <p>Seven short steps. Enter your account details, campus name and at least one room. You can review the defaults now and edit campus data later.</p>
    <ol className="wizard-steps">{STEPS.map((s, i) => <li key={s} aria-current={i === step ? 'step' : undefined} className={i < step ? 'done' : ''}>
      {i < step ? <button type="button" className="link" disabled={busy} onClick={() => { setError(''); setStep(i); }}>{s}</button> : s}</li>)}</ol>

    <form onSubmit={e => { e.preventDefault(); if (busy || weatherBusy) return; step === STEPS.length - 1 ? create() : next(); }}>
      {step === 0 && <>
        <fieldset><legend>Your account</legend>
          <div className="form-grid">
            {field(account, setAccount, 'name', 'Full name', {required: true, maxLength: 100, autoComplete: 'name'})}
            {field(account, setAccount, 'email', 'Email (this is your login)', {type: 'email', required: true, maxLength: 64, autoComplete: 'email'})}
            {field(account, setAccount, 'email2', 'Type your email again', {type: 'email', required: true, maxLength: 64, autoComplete: 'off'})}
            <label>Password<input type="password" value={account.password} required minLength="10" maxLength="256" autoComplete="new-password"
              aria-describedby="password-hint" onChange={e => setAccount(a => ({...a, password: e.target.value}))}/>
              <span id="password-hint" className="hint">At least 10 characters.</span></label>
          </div>
        </fieldset>
        <fieldset><legend>Your campus</legend>
          <div className="form-grid">
            {field(campus, setCampus, 'campus', 'Campus name', {required: true, maxLength: 120, placeholder: 'e.g. BMSIT Yelahanka'})}
            {field(campus, setCampus, 'timezone', 'Time zone', {required: true})}
            {field(campus, setCampus, 'tariff', 'Electricity tariff (₹ per kWh)', {type: 'number', step: 'any', min: 0, required: true})}
            {field(campus, setCampus, 'emissions', 'Emissions factor (kg CO₂ per kWh)', {type: 'number', step: 'any', min: 0, required: true})}
          </div>
          <p className="hint">These are example values. Use the tariff on your electricity bill and the emissions factor for your grid.</p>
        </fieldset>
        <OutdoorWeather timezone={campus.timezone} onBusy={setWeatherBusy} value={campus.outdoor_weather} onChange={v => setCampus(c => ({...c, outdoor_weather: v}))}/>
      </>}

      {step === 1 && <fieldset><legend>Rooms · required</legend>
        <p>List each room you want to watch. Capacity is the number of people it seats. It is used to estimate how full the room is during class.</p>
        <div className="scroll"><table className="edit-table"><thead><tr><th>Room name</th><th>Type</th><th>Capacity (people)</th><th/></tr></thead>
          <tbody>{rooms.map(r => <tr key={r.uid}>
            <td><input aria-label="Room name" value={r.name} placeholder="e.g. Computer Lab 1" onChange={e => editRoom(r.uid, {name: e.target.value, id: undefined})}/></td>
            <td><select aria-label="Room type" value={r.type} onChange={e => editRoom(r.uid, {type: e.target.value})}>{[...new Set([...ROOM_TYPES, r.type])].map(t => <option key={t}>{t}</option>)}</select></td>
            <td><input aria-label="Capacity" type="number" min="1" step="1" value={r.capacity} onChange={e => editRoom(r.uid, {capacity: e.target.value})}/></td>
            <td><button type="button" className="ghost" disabled={rooms.length < 2} onClick={() => setRooms(rs => rs.filter(x => x.uid !== r.uid))}>Remove</button></td>
          </tr>)}</tbody></table></div>
        <div><button type="button" onClick={() => setRooms(rs => [...rs, {uid: uid(), name: '', type: 'Classroom', capacity: ''}])}>Add a room</button></div>
        <CsvUpload label="rooms" value="" onError={setError} onChange={text => {
          const rows = parseCsv(text);
          if (!rows.length || !('name' in rows[0]) || !('capacity' in rows[0])) { setError('The rooms CSV needs at least name and capacity columns.'); return; }
          const supplied = rows.map(r => r.room).filter(Boolean);
          if (new Set(supplied).size !== supplied.length) { setError('Use a unique room ID for each row.'); return; }
          setError(''); setBlocks([]); setEquipment([]);
          setRooms(rows.map(r => ({uid: uid(), id: r.room || undefined, name: r.name, type: r.type || 'Classroom', capacity: r.capacity, idle_kw: r.idle_kw})));
        }}/>
        <small>CSV columns: name, capacity, and optionally room (an ID), type and idle_kw.</small>
      </fieldset>}

      {step === 2 && <fieldset><legend>Class schedule</legend>
        <p>When is each room normally in use? We filled in weekdays 9:00 to 16:00 for every room. Change the days and hours, add a second block, or mark a room as having no fixed schedule.</p>
        {!files.timetable && rooms.map(r => {
          const mine = blocks.map((b, i) => [b, i]).filter(([b]) => b.room === r.uid);
          return <div key={r.uid} className="room-block"><h3>{r.name}</h3>
            {!mine.length && <p className="small muted">No fixed schedule. A measured count is needed to flag an empty room.</p>}
            {mine.map(([b, i]) => <div key={i} className="block-row">
              <div className="day-picks" role="group" aria-label={'Days for ' + r.name}>{DAYS.map(d => <label key={d} className="day">
                <input type="checkbox" checked={b.days.includes(d)} onChange={e => editBlock(i, {days: e.target.checked ? DAYS.filter(x => x === d || b.days.includes(x)) : b.days.filter(x => x !== d)})}/>{d.slice(0, 3)}</label>)}</div>
              <label>From<input type="time" value={b.start} onChange={e => editBlock(i, {start: e.target.value})}/></label>
              <label>To<input type="time" value={b.end} onChange={e => editBlock(i, {end: e.target.value})}/></label>
              <button type="button" className="ghost" onClick={() => { setBlocks(bs => bs.filter((_, j) => j !== i)); if (mine.length === 1) setNoSchedule(n => [...n, r.uid]); }}>Remove</button>
            </div>)}
            <button type="button" onClick={() => { setNoSchedule(n => n.filter(x => x !== r.uid)); setBlocks(bs => [...bs, {room: r.uid, days: DAYS.slice(0, 5), start: '09:00', end: '16:00'}]); }}>
              {mine.length ? 'Add another block' : 'Add a schedule'}</button>
          </div>;
        })}
        <CsvUpload label="timetable" value={files.timetable} onError={setError} onChange={t => file('timetable', t)}/>
        <small>CSV columns: room, weekday, start, end, and optionally department, semester, section, subject, effective_from. Room IDs: {ids.join(', ')}.</small>
      </fieldset>}

      {step === 3 && <fieldset><legend>Holidays · optional</legend>
        <p>Mark days the campus is closed. The timetable estimates zero people on these days. Fresh counts still take priority.</p>
        {!files.calendar && <>
          {holidays.length ? <div className="scroll"><table className="edit-table"><thead><tr><th>Date</th><th>Name</th><th/></tr></thead>
            <tbody>{holidays.map((h, i) => <tr key={i}>
              <td><input aria-label="Holiday date" type="date" value={h.date} onChange={e => setHolidays(hs => hs.map((x, j) => j === i ? {...x, date: e.target.value} : x))}/></td>
              <td><input aria-label="Holiday name" value={h.name} placeholder="e.g. Winter break" onChange={e => setHolidays(hs => hs.map((x, j) => j === i ? {...x, name: e.target.value} : x))}/></td>
              <td><button type="button" className="ghost" onClick={() => setHolidays(hs => hs.filter((_, j) => j !== i))}>Remove</button></td></tr>)}</tbody></table></div> :
            <p className="small muted">No holidays yet. You can skip this step.</p>}
          <div><button type="button" onClick={() => setHolidays(hs => [...hs, {date: '', name: ''}])}>Add a holiday</button></div></>}
        <CsvUpload label="calendar" value={files.calendar} onError={setError} onChange={t => file('calendar', t)}/>
        <small>CSV columns: date, event, type. Use the type “holiday” for closed days.</small>
      </fieldset>}

      {step === 4 && <fieldset><legend>Occupancy · how many people are in each room</legend>
        <p>WattWise flags power used in empty rooms, so it needs to know when a room is empty. Pick where that comes from. You can switch at any time, and you can always type a count for a room from your dashboard.</p>
        <OccupancyChoice value={mode} onChange={setMode}/>
        {mode === 'csv' && <>
          <CsvUpload label="readings" value={files.readings} onError={setError} onChange={t => file('readings', t)}/>
          <small>CSV columns: room, interval_end, kw, occupants, temperature_c. Times need a time zone offset and must end on a 15-minute mark, for example 2026-12-10T16:30:00+05:30.</small></>}
      </fieldset>}

      {step === 5 && <fieldset><legend>Equipment · optional</legend>
        <p>List the main things that use power in each room with a rough wattage. Tick “Always on” for anything that must never be switched off, such as a network switch. Those items set the room’s normal idle power. Without any, a room is assumed to idle at 0.3 kW.</p>
        {!files.equipment && <>
          {equipment.length ? <div className="scroll"><table className="edit-table"><thead><tr><th>Room</th><th>Item</th><th>Power (watts)</th><th>Always on</th><th/></tr></thead>
            <tbody>{equipment.map((e, i) => {const set = p => setEquipment(es => es.map((x, j) => j === i ? {...x, ...p} : x)); return <tr key={i}>
              <td><select aria-label="Room" value={e.room} onChange={ev => set({room: Number(ev.target.value)})}>{rooms.map(r => <option key={r.uid} value={r.uid}>{r.name}</option>)}</select></td>
              <td><input aria-label="Item" value={e.name} placeholder="e.g. Projector" onChange={ev => set({name: ev.target.value})}/></td>
              <td><input aria-label="Power in watts" type="number" min="1" value={e.watts} onChange={ev => set({watts: ev.target.value})}/></td>
              <td><input aria-label="Always on" type="checkbox" checked={e.alwaysOn} onChange={ev => set({alwaysOn: ev.target.checked})}/></td>
              <td><button type="button" className="ghost" onClick={() => setEquipment(es => es.filter((_, j) => j !== i))}>Remove</button></td></tr>;})}</tbody></table></div> :
            <p className="small muted">No equipment yet. You can skip this step.</p>}
          <div className="row-actions"><button type="button" onClick={() => setEquipment(es => [...es, {room: rooms[0].uid, name: '', watts: '', alwaysOn: false}])}>Add an item</button>
            <button type="button" onClick={() => setEquipment(es => [...es, ...rooms.flatMap(r => [
              {room: r.uid, name: 'Lights', watts: '400', alwaysOn: false}, {room: r.uid, name: 'Fans', watts: '300', alwaysOn: false}])])}>Add lights and fans to every room</button></div></>}
        <CsvUpload label="equipment" value={files.equipment} onError={setError} onChange={t => file('equipment', t)}/>
        <small>CSV columns: room, equipment, category, rated_kw, current_kw, state, essential, shutdown_permitted.</small>
      </fieldset>}

      {step === 6 && <fieldset><legend>Review</legend>
        <dl className="review">
          <dt>Account</dt><dd>{account.name} · {account.email}</dd>
          <dt>Campus</dt><dd>{campus.campus} · {campus.timezone} · ₹{campus.tariff}/kWh · {campus.emissions} kg CO₂/kWh</dd>
          <dt>Weather</dt><dd>{campus.outdoor_weather?.source === 'Open-Meteo'
            ? 'Open-Meteo · ' + campus.outdoor_weather.latitude + ', ' + campus.outdoor_weather.longitude
            : campus.outdoor_weather ? 'Manual · ' + campus.outdoor_weather.temperature_c + ' °C' : 'No location or temperature set'}</dd>
          <dt>Rooms</dt><dd>{rooms.map(r => r.name + ' (' + r.capacity + ')').join(', ')}</dd>
          <dt>Class schedule</dt><dd>{files.timetable ? 'Uploaded CSV' : blocks.length ? blocks.map(b => nameOf(b.room) + ': ' + b.days.map(d => d.slice(0, 3)).join(' ') + ' ' + b.start + '–' + b.end).join('; ') : 'None'}</dd>
          <dt>Holidays</dt><dd>{files.calendar ? 'Uploaded CSV' : holidays.length ? holidays.map(h => h.date + ' ' + h.name).join(', ') : 'None'}</dd>
          <dt>Occupancy</dt><dd>{OCCUPANCY_MODES.find(m => m[0] === mode)[1]}{mode === 'csv' && !files.readings ? ' (no file yet)' : ''}</dd>
          <dt>Equipment</dt><dd>{files.equipment ? 'Uploaded CSV' : equipment.length ? equipment.length + ' items' : 'None. Rooms idle at 0.3 kW.'}</dd>
        </dl>
        <label className="choice-inline"><input type="checkbox" checked={wantKeys} onChange={e => setMakeKeys(e.target.checked)}/>
          <span><b>Make a device key for each room now</b><br/><span className="small muted">A device key (API key) lets a smart meter or people counter send readings to WattWise by itself. You can also make keys later. You don’t need to supply a weather key.</span></span></label>
        <p className="small muted">Without a device, power readings can come from a readings CSV or a value you type with a room’s count.</p>
      </fieldset>}

      {error && <p role="alert" className="message bad">{error}</p>}
      <div className="wizard-nav">
        {step > 0 && <button type="button" disabled={busy} onClick={() => { setError(''); setStep(s => s - 1); }}>Back</button>}
        <button className="primary big" disabled={busy || weatherBusy}>{step === STEPS.length - 1 ? (busy ? 'Creating…' : 'Create account') : [3, 5].includes(step) && !(step === 3 ? holidays.length || files.calendar : equipment.length || files.equipment) ? 'Skip' : 'Next'}</button>
      </div>
    </form>
  </main>;
}
