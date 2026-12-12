import React, {useCallback, useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {request, setCsrf, AuthError, go} from './api/client';
import Welcome from './pages/Welcome';
import Login from './pages/Login';
import {AnalystWorkspace} from './pages/Workspace';
import SetupWizard from './pages/SetupWizard';
import Dashboard from './pages/Dashboard';
import Forecasting from './pages/Forecasting';
import Optimization from './pages/Optimization';
import './style.css';

function useHash() {
  const [hash, setHash] = useState(window.location.hash.slice(1) || '/');
  useEffect(() => {
    const on = () => setHash(window.location.hash.slice(1) || '/');
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);
  return hash;
}

const MENUS = [['/dashboard', 'Dashboard'], ['/forecasting', 'Forecasting'], ['/optimization', 'Optimization']];

function AccountMenu({admin, signOut}) {
  const [open, setOpen] = useState(false);
  const container = useRef(null);
  const trigger = useRef(null);

  useEffect(() => {
    if (!open) return;
    function dismiss(event) {
      if (!container.current.contains(event.target)) setOpen(false);
    }
    function escape(event) {
      if (event.key === 'Escape') {
        setOpen(false);
        trigger.current.focus();
      }
    }
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('focusin', dismiss);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('focusin', dismiss);
      document.removeEventListener('keydown', escape);
    };
  }, [open]);

  return <div className="utility" ref={container}>
    <button className="ghost account-trigger" ref={trigger} aria-expanded={open}
      aria-controls={open ? 'account-popup' : undefined} onClick={() => setOpen(!open)}>
      {admin.name}
    </button>
    {open && <div id="account-popup" className="account-popup">
      <details><summary>Basic profile</summary>
        <dl><dt>Name</dt><dd>{admin.name}</dd><dt>Role</dt><dd>{admin.role}</dd></dl>
      </details>
      <button className="ghost" onClick={signOut}>Log out</button>
    </div>}
  </div>;
}

function Shell({admin, signOut, path, children, sim}) {
  const section = '/' + path.split('/')[1];
  return <div className="app">
    <header className="taskbar">
      <a className="brand" href="#/dashboard" aria-label="WattWise dashboard"><span className="mark" aria-hidden="true"/>WattWise</a>
      <nav aria-label="Primary">{MENUS.map(([href, label]) =>
        <a key={href} href={'#' + href} aria-current={section === href ? 'page' : undefined}>{label}</a>)}</nav>
      <AccountMenu key={path} admin={admin} signOut={signOut}/>
    </header>
    <SimulationBar sim={sim}/>
    <main className="page">{children}</main>
    <footer className="foot">Prototype for Code Red 2026 PS-09. Meter readings, occupancy, weather, equipment telemetry and savings are <b>Simulated</b>.
      Timetable and calendar records are imported from BMSIT&amp;M's published PDFs with source links. Login is a prototype and is not connected to BMSIT&amp;M's identity system.</footer>
  </div>;
}

const clockFormat = {
  timeZone: 'Asia/Kolkata', weekday: 'long', day: 'numeric', month: 'long',
  year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
};
const simulationFormat = new Intl.DateTimeFormat('en-GB', clockFormat);
function SimulationBar({sim}) {
  const {clock, busy, act, notice, error} = sim;
  return <div className="simbar" role="region" aria-label="Simulation controls">
    <span className="pill sim">Simulated data</span>
    <span>Simulation clock <b>{clock ? simulationFormat.format(new Date(clock.clock)) + ' IST' : 'loading…'}</b> · Bangalore</span>
    <span className="spacer"/>
    {notice && <span role="status" className="notice">{notice}</span>}
    {error && <span role="alert" className="notice bad">{error}</span>}
    <button disabled={!clock || busy} onClick={() => act('/simulation/reset', clock, 'Simulation reset.')}>Reset</button>
    <button disabled={!clock || busy} onClick={() => act('/simulation/occupancy', {...clock, room: 'lab-a', occupants: 1}, 'Returning occupant simulated in Computer Lab A.')}>Returning occupant (Lab A)</button>
    <button className="primary" disabled={!clock || busy} onClick={() => act('/simulation/advance', clock)}>Advance 15 min</button>
  </div>;
}

function App() {
  const path = useHash();
  const [admin, setAdmin] = useState(undefined);
  const [expired, setExpired] = useState('');
  const [clock, setClock] = useState(null);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const lock = useRef(false);

  useEffect(() => {
    request('/auth/session').then(a => { setCsrf(a.csrf); setAdmin(a); }).catch(() => setAdmin(null));
    const out = e => { setAdmin(null); setCsrf(''); setExpired(e.detail || 'Sign in again.'); };
    window.addEventListener('wattwise:signed-out', out);
    return () => window.removeEventListener('wattwise:signed-out', out);
  }, []);

  const isPublic = path === '/' || path === '/login' || path === '/register';
  useEffect(() => {
    if (admin === null && !isPublic && window.location.hash !== '#/') go('/login');
    if (admin && isPublic) go('/dashboard');
  }, [admin, isPublic]);

  const refresh = useCallback(() => setRevision(n => n + 1), []);
  useEffect(() => {
    if (!admin || admin.role === "Campus Energy Analyst") return;
    request('/overview').then(o => setClock({run: o.run, clock: o.clock})).catch(e => { if (!(e instanceof AuthError)) setError(e.message); });
  }, [admin, revision]);

  async function act(api, body, message) {
    if (lock.current) return null;
    lock.current = true; setBusy(true); setNotice(''); setError('');
    try {
      const result = await request(api, body);
      if (result.reason) setNotice(result.reason); else if (message) setNotice(message);
      return result;
    } catch (e) {
      if (!(e instanceof AuthError)) setError(e.message);
      return null;
    } finally {
      lock.current = false; setBusy(false); refresh();
    }
  }

  async function signOut() {
    await request('/auth/logout', {}).catch(() => {});
    setCsrf(''); setAdmin(null); setExpired(''); go('/');
  }

  if (admin === undefined) return <p className="loading">Checking session…</p>;
  if (path === '/' && !admin) return <Welcome/>;
  if (path === '/register' && !admin) return <SetupWizard onComplete={a => { setAdmin(a); setExpired(''); go('/dashboard'); }}/>;
  if (admin?.role === 'Campus Energy Analyst') return <AnalystWorkspace admin={admin} path={path} signOut={signOut}/>;
  if (!admin) return <Login expired={expired} onSignedIn={a => { setCsrf(a.csrf); setExpired(''); setAdmin(a); go('/dashboard'); }}/>;
  const sim = {clock, busy, act, notice, error};
  const parts = path.split('/').filter(Boolean);
  const props = {revision, act, busy, clock, path: parts};
  return <Shell admin={admin} signOut={signOut} path={path} sim={sim}>
    {parts[0] === 'forecasting' ? <Forecasting {...props}/> :
     parts[0] === 'optimization' ? <Optimization {...props}/> : <Dashboard {...props}/>}
  </Shell>;
}

createRoot(document.getElementById('root')).render(<App/>);
