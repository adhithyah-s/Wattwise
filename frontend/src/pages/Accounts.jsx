import React, {useEffect, useState} from 'react';
import {go, request, setCsrf} from '../api/client';

import OutdoorWeather from './OutdoorWeather';
import {OccupancyChoice} from './SetupWizard';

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
  readings: 'Importing replaces the previous CSV. Device and manual readings are kept. For older readings, provide 15-minute interval ends with timezone offsets and average power in kW. Occupancy and temperature in °C are optional. Leave unknown values empty.',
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

export function CampusForm({initial, revision, onComplete, embedded}) {
  const editing = !!initial;
  const [values,setValues] = useState(initial || blank);
  const [fields,setFields] = useState([]);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [weatherBusy,setWeatherBusy] = useState(false);
  useEffect(()=>{request('/account/fields').then(setFields).catch(e=>setError(e.message));},[]);
  function change(key,value) {setValues(v=>({...v,[key]:value}));}
  function dataset(key,text) {setValues(v=>({...v,datasets:{...v.datasets,[key]:text}}));}
  async function save(event) {
    event.preventDefault();
    if (weatherBusy || busy) return;
    setBusy(true); setError('');
    try {
      const profile = Object.fromEntries(new FormData(event.currentTarget));
      const result = await request(editing ? '/account/workspace?revision='+revision : '/auth/register',
        {...values,...profile,tariff:Number(values.tariff),emissions:Number(values.emissions)});
      if (!editing) setCsrf(result.csrf);
      await onComplete(result);
    } catch(e) {setError(e.message);} finally {setBusy(false);}
  }
  const Wrap = embedded ? React.Fragment : 'main';
  return <Wrap {...(embedded ? {} : {className: 'page account-page'})}>{!embedded && <><a href={editing?'#/dashboard':'#/login'}>← {editing?'Workspace':'Login'}</a>
    <h1>{editing?'Edit campus data':'Create an analysis account'}</h1>
    <p>{editing?'Update your records or replace a dataset with a CSV.':'Create a private campus workspace. Start with one room. Connect meters and occupancy counters from your dashboard after signup.'}</p></>}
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
      <OutdoorWeather timezone={values.timezone} onBusy={setWeatherBusy} value={values.outdoor_weather} onChange={v=>change('outdoor_weather',v)}/>
      <fieldset><legend>Occupancy source</legend><OccupancyChoice value={values.occupancy_mode||'timetable'} onChange={v=>change('occupancy_mode',v)}/></fieldset>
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
      <button className="primary big" disabled={busy || weatherBusy || !fields.length}>{busy?'Saving…':editing?'Save campus data':'Create account'}</button>
    </form></Wrap>;
}
