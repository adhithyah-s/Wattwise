import React, {useEffect, useState} from 'react';
import {go, request, setCsrf} from '../api/client';

import {DeviceConnections,SignalTable} from './DeviceConnections';
import OutdoorWeather, {WeatherSummary} from './OutdoorWeather';

const examples = {
  rooms: 'lab-1,Computer Lab,Teaching lab,30,0.4',
  equipment: 'lab-1,Workstations,Computing,2.0,2.0,on,false,true',
  timetable: 'lab-1,Monday,09:00,16:00,CSE,5,A,Computer Networks,2026-08-01',
  calendar: '2026-12-25,Winter break,holiday',
  readings: 'lab-1,2026-12-10T16:30:00+05:30,2.4,0,28',
  weather: '2026-12-11T09:00:00+05:30,26'
};
const help = {
  rooms: 'Add each monitored room, its capacity and the power needed when idle (kW). Use the same room IDs throughout.',
  equipment: 'Include rated and current power in kW, operating state and whether equipment is essential or permits shutdown. Use true or false.',
  timetable: 'List one weekly class per row. Include start and end time in campus local time. Effective date is optional.',
  calendar: 'List teaching dates, holidays and assessments with their names and types.',
  readings: 'Optional historical import. Connected devices send new readings automatically. For older readings, provide 15-minute interval ends with timezone offsets and average power in kW. Occupancy and temperature in °C are optional. Leave unknown values empty.',
  weather: 'Provide forecast timestamps with timezone offsets and predicted temperatures in °C.'
};
const blank = {campus:'', timezone:'Asia/Kolkata', tariff:'', emissions:'', datasets:{}};

function RowEntry({columns, csv, append}) {
  const [row, setRow] = useState({});
  const [message, setMessage] = useState('');
  const keys = columns.split(',');
  function add() {
    const missing = keys.find(k=>!k.endsWith('?') && !row[k]?.trim());
    if (missing) {setMessage('Enter '+missing.replaceAll('_',' ')+'.'); return;}
    const header = keys.map(k=>k.replace('?','')).join(',');
    if (csv.trim() && csv.trim().split(/\r?\n/)[0] !== header) {
      setMessage('Your uploaded column order differs. Add this row in the CSV box below.'); return;
    }
    const cells = keys.map(k=>'"'+(row[k]||'').replaceAll('"','""')+'"');
    append((csv.trim() || header)+'\n'+cells.join(','));
    setRow({}); setMessage('Row added.');
  }
  return <details><summary>Enter a row by hand</summary>
    <div className="account-fields">{keys.map(k=><label key={k}>{k.replace('?',' (optional)').replaceAll('_',' ')}
      <input value={row[k]||''} onChange={e=>{setRow({...row,[k]:e.target.value});setMessage('');}}/></label>)}</div>
    <button type="button" onClick={add}>Add row</button> <span role="status">{message}</span>
  </details>;
}

export function CampusForm({initial, revision, onComplete}) {
  const editing = !!initial;
  const [values,setValues] = useState(initial || blank);
  const [fields,setFields] = useState([]);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  useEffect(()=>{request('/account/fields').then(setFields).catch(e=>setError(e.message));},[]);
  function change(key,value) {setValues(v=>({...v,[key]:value}));}
  function dataset(key,text) {setValues(v=>({...v,datasets:{...v.datasets,[key]:text}}));}
  async function save(event) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const profile = Object.fromEntries(new FormData(event.currentTarget));
      const result = await request(editing ? '/account/workspace?revision='+revision : '/auth/register',
        {...values,...profile,tariff:Number(values.tariff),emissions:Number(values.emissions)});
      if (!editing) setCsrf(result.csrf);
      onComplete(result);
    } catch(e) {setError(e.message);} finally {setBusy(false);}
  }
  return <main className="page account-page"><a href={editing?'#/dashboard':'#/login'}>← {editing?'Workspace':'Login'}</a>
    <h1>{editing?'Edit campus data':'Create an analysis account'}</h1>
    <p>{editing?'Update your records or replace a dataset with a CSV.':'Create a private campus workspace. Start with one room. Connect meters and occupancy counters from your dashboard after signup.'}</p>
    <form onSubmit={save}>
      {!editing && <fieldset><legend>Account details</legend>
        <label>Full name<input name="name" required maxLength="100" autoComplete="name"/></label>
        <label>Email<input name="email" type="email" required maxLength="64" autoComplete="email"/></label>
        <label>Password (at least 10 characters)<input name="password" type="password" required minLength="10" maxLength="256" autoComplete="new-password"/></label>
      </fieldset>}
      <fieldset><legend>Campus details</legend>
        {[['campus','Campus name'],['timezone','Time zone'],['tariff','Electricity tariff (₹/kWh)'],['emissions','Emissions factor (kg CO₂/kWh)']].map(([key,label],i)=>
          <label key={key}>{label}<input required type={i>1?'number':'text'} step="any" min="0" value={values[key]} onChange={e=>change(key,e.target.value)}/></label>)}
      </fieldset>
      <OutdoorWeather value={values.outdoor_weather} onChange={v=>change('outdoor_weather',v)}/>
      {fields.filter(({key})=>key!=='weather' && (editing || key!=='readings')).map(({key,label,columns})=>{
        const header=columns.replaceAll('?','');
        return <fieldset key={key}><legend>{label}{key==='rooms'?' · required':''}</legend><p>{help[key]}</p>
          <RowEntry columns={columns} csv={values.datasets[key]||''} append={text=>dataset(key,text)}/>
          <label>Upload {label.toLowerCase()} CSV<input type="file" accept=".csv,text/csv" onChange={async e=>{
            const file=e.target.files[0]; if(!file)return;
            if(file.size>2000000){setError('Choose a CSV smaller than 2 MB.');return;}
            try {dataset(key,await file.text());} catch {setError('Could not read this file.');}
          }}/></label>
          <label>{label} CSV<textarea required={key==='rooms'} rows={3} spellCheck={false} placeholder={header+'\n'+examples[key]} value={values.datasets[key]||''} onChange={e=>dataset(key,e.target.value)}/></label>
          <small>Columns: {header}</small>
        </fieldset>;
      })}
      {error && <p role="alert" className="message bad">{error}</p>}
      <button className="primary big" disabled={busy || !fields.length}>{busy?'Saving…':editing?'Save campus data':'Create account'}</button>
    </form></main>;
}

function Records({rows}) {
  if(!rows.length)return <p>No records yet.</p>;
  const columns=[...new Set(rows.slice(0,300).flatMap(Object.keys))];
  return <div className="scroll tall"><table><thead><tr>{columns.map(c=><th key={c}>{c.replaceAll('_',' ')}</th>)}</tr></thead>
    <tbody>{rows.slice(0,300).map((r,i)=><tr key={i}>{columns.map(c=><td key={c}>{r[c]??'—'}</td>)}</tr>)}</tbody></table>
    {rows.length>300 && <p>Showing the first 300 of {rows.length} records.</p>}</div>;
}

export function AnalystWorkspace({admin,path,signOut}) {
  const [data,setData]=useState(null), [error,setError]=useState('');
  const refresh=async()=>{const next=await request('/account/workspace');setData(next);setError('');};
  useEffect(()=>{
    let active=true,timer;
    async function poll(){
      try {const next=await request('/account/workspace');if(active){setData(next);setError('');}}
      catch(e){if(active)setError(e.message);}
      finally {if(active && path!=='/setup')timer=setTimeout(poll,30000);}
    }
    poll();
    return ()=>{active=false;clearTimeout(timer);};
  },[admin.campus_id,path]);
  if(!data)return <p role="status">{error || 'Loading campus…'}</p>;
  const edit=path==='/setup';
  return <><header className="taskbar"><a className="brand" href="#/dashboard"><span className="mark"/>WattWise</a>
    <nav>{[['/dashboard','Dashboard'],['/forecasting','Forecasting'],['/optimization','Optimization']].map(([url,title])=><a key={url} href={'#'+url} aria-current={path===url?'page':undefined}>{title}</a>)}</nav>
    <details className="utility"><summary>{admin.name}</summary><div className="account-popup"><p>{admin.role}</p><a href="#/setup">Edit campus data</a><button onClick={signOut}>Log out</button></div></details></header>
    {edit?<CampusForm initial={data.setup} revision={data.revision} onComplete={async()=>{await refresh();go('/dashboard');}}/>:
      <main className="page">{error && <p role="alert">Refresh failed. Showing the last loaded data. {error}</p>}<h1>{data.setup.campus}</h1><p>{data.setup.timezone} · <a href="#/setup">Edit campus data</a></p>
      {path==='/forecasting'?<section className="card"><h2>Next 24 hours · weekly baseline</h2><p>Each estimate uses the same room’s reading one week earlier, starting after the latest recorded interval. Collect or upload a week of history to fill more slots.</p><Records rows={data.forecast}/></section>:
      path==='/optimization'?<section className="card"><h2>Intervals to review</h2><p>The latest reading for each room is checked against its weekly timetable. An empty room outside its schedule with demand more than 0.15 kW above idle appears here.</p><Records rows={data.flags}/></section>:
      <>
      <section className="card"><h2>Current campus weather</h2>{data.current_weather ? <><WeatherSummary value={data.current_weather} timezone={data.setup.timezone}/>
      <p>{data.current_weather.source==='Manual'?'Manual reading. Set the campus location in Edit campus data for automatic updates.':
        data.weather_failed?'Weather refresh unavailable. Showing the last available reading.':
        Date.now()-Date.parse(data.current_weather.as_of)>1800000?'Stale provider reading. Weather is checked every 15 minutes.':'Weather and hourly forecasts refresh every 15 minutes.'}</p></> : <p><a href="#/setup">Set your campus location</a> in the Campus weather section to see current conditions here.</p>}</section>
      <div className="stats">{[['Energy in recorded intervals',data.kwh,'kWh'],['Estimated cost',data.cost,'₹'],['Estimated emissions',data.co2,'kg CO₂']].map(([title,num,unit])=><div className="stat" key={title}><span>{title}</span><strong>{num.toLocaleString(undefined,{maximumFractionDigits:2})} {unit}</strong></div>)}</div>
      <SignalTable rows={data.signals} timezone={data.setup.timezone}/>
      <DeviceConnections rooms={data.tables.rooms} devices={data.devices} refresh={refresh}/>

      {Object.entries(help).map(([key])=><section className="card" key={key}><h2>{({rooms:'Rooms',readings:'Meter readings',equipment:'Equipment',timetable:'Timetable',calendar:'Academic calendar',weather:'Weather forecast'})[key]}</h2><Records rows={data.tables[key]||[]}/></section>)}</>}</main>}</>;
}
