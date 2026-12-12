import React, {useState} from 'react';
import {request} from '../api/client';

export function condition(code) {
  if (code == null) return '';
  if (code <= 3) return ['Clear sky','Mainly clear','Partly cloudy','Overcast'][code];
  if (code < 50) return 'Fog';
  if (code < 60) return 'Drizzle';
  if (code < 70) return 'Rain';
  if (code < 80) return 'Snow';
  if (code < 85) return 'Rain showers';
  if (code < 90) return 'Snow showers';
  return 'Thunderstorm';
}

export function WeatherSummary({value, timezone}) {
  if (!value) return null;
  return <p><strong>{value.temperature_c} °C</strong> {condition(value.weather_code)} · {value.source === 'Open-Meteo' ?
    <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a> : 'Manual entry'} · {new Date(value.as_of).toLocaleString(undefined, timezone ? {timeZone:timezone,timeZoneName:"short"} : undefined)}</p>;
}

export default function OutdoorWeather({value, onChange}) {
  const [coords,setCoords]=useState([value?.latitude ?? '', value?.longitude ?? '']);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  async function lookup(useDevice) {
    setBusy(true); setError('');
    try {
      let point=coords;
      if (useDevice) {
        const position=await new Promise((resolve,reject)=>navigator.geolocation.getCurrentPosition(resolve,reject,{timeout:10000}));
        point=[position.coords.latitude.toFixed(4), position.coords.longitude.toFixed(4)];
        setCoords(point);
      }
      if(point.some(v=>String(v).trim()==='' || !Number.isFinite(Number(v))) || Math.abs(point[0])>90 || Math.abs(point[1])>180)
        throw new Error('Enter valid campus coordinates or use your location.');
      const reading=await request('/account/weather?'+new URLSearchParams({latitude:point[0],longitude:point[1]}));
      onChange(reading);
    } catch(e) {setError(useDevice && e.code ? 'Location unavailable. Enter campus coordinates or type the temperature.' : e.message);}
    finally {setBusy(false);}
  }
  return <fieldset><legend>Campus weather</legend>
    <p>Set the campus location once. After you fetch and save it, WattWise updates current conditions and the hourly forecast every 15 minutes.</p>
    <div className="account-fields">{['Campus latitude','Campus longitude'].map((label,i)=><label key={label}>{label}
      <input type="number" step="any" disabled={busy} value={coords[i]} onChange={e=>setCoords(coords.map((v,j)=>i===j?e.target.value:v))}/></label>)}</div>
    <div><button type="button" disabled={busy} onClick={()=>lookup(false)}>Fetch campus weather</button>{' '}
    <button type="button" disabled={busy} onClick={()=>lookup(true)}>Use my current location</button></div>
    {busy && <span role="status">Fetching weather…</span>}{error && <p role="alert">{error}</p>}
    <details><summary>Enter a one-time temperature instead</summary><label>Outdoor temperature (°C)<input type="number" min="-100" max="75" step="any" disabled={busy}
      value={value?.temperature_c ?? ''} onChange={e=>onChange(e.target.value===''?null:{temperature_c:e.target.value,as_of:new Date().toISOString(),source:'Manual'})}/></label></details>
    <WeatherSummary value={value}/>
  </fieldset>;
}
