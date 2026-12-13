import React from 'react';
import demand from '../assets/home/demand.webp?inline';
import share from '../assets/home/share.webp?inline';
import energy from '../assets/home/energy.webp?inline';
import equipment from '../assets/home/equipment.webp?inline';
import './welcome.css';

const views = [
  ['Dashboard', 'See which rooms are drawing power. Compare meter readings with class schedules and occupancy to find equipment running after a room empties.'],
  ['Forecasting', 'Forecast demand in 15-minute intervals using your timetable, holidays and past meter readings. See which rooms have enough history.'],
  ['Optimization', 'Review possible waste, record a switch-off and check subsequent meter readings. The demo also compares three plans and their return risks.']
];
const figures = [
  [demand, 'Campus demand', 'Meter readings alongside the forecast'],
  [energy, 'Room energy', 'Today and the same period last week'],
  [share, 'Energy share', 'Each room’s contribution to daily use'],
  [equipment, 'Equipment demand', 'Current power by room and equipment type']
];
export default function Welcome() {
  return <div className="ww-home">
    <header><span className="brand"><span className="mark" aria-hidden="true"/>WattWise</span><nav className="ww-actions"><a className="ww-signup" href="#/register">Create account</a><a className="ww-login" href="#/login">Login</a></nav></header>
    <main>
      <section className="ww-hero"><h1>WattWise</h1><p>Campus energy monitoring, forecasting and optimization.</p><p className="ww-frame">A campus wastes most energy not through inefficient equipment but through rooms left powered after the timetable says they're empty. The hard part is switching them off without ever stranding a person.</p></section>
      <section className="ww-story"><h2>Where does the campus use <em>energy</em> after class?</h2>
        <p>In the demo, when Computer Lab A empties, its workstations can still draw 2 kW. WattWise brings the timetable, room readings and equipment status together so facilities teams can see what is running and decide what to switch off.</p><p>A timer can't tell an empty lab from a late class, and a fixed rule can't learn how often people come back. WattWise predicts demand, compares plans by expected cost and return risk, and asks a person to approve. One meter in the demo is real open data from a university building, so you can see the same pipeline on real readings.</p>
      </section>
      <section className="ww-views" aria-label="Explore WattWise">{views.map(([title,copy])=><section key={title}><h2>{title}</h2><p>{copy}</p></section>)}</section>
      <section className="ww-show"><h2>Inside the dashboard</h2><p>Simulated campus readings from the WattWise demo.</p>
        <div className="ww-gallery">{figures.map(([src,title,caption])=><figure key={title}><div><img src={src} alt={caption}/></div><figcaption><strong>{title}</strong>{caption}</figcaption></figure>)}</div>
      </section>
    </main>
    <footer><strong>WattWise</strong><span>Campus energy prototype</span><span>The demo uses published schedules and simulated readings and savings. The weather card uses Open-Meteo. Your account uses your own campus data.</span><a href="#/register">Create an account →</a><a href="#/login">Account login →</a></footer>
  </div>;
}
