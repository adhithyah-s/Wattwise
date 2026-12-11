import React, {useState} from 'react';
import {request, go} from '../api/client';

export default function Login({onSignedIn, expired}) {
  const [campusId, setCampusId] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      onSignedIn(await request('/auth/login', {campus_id: campusId, password}));
    } catch (err) {
      setError(err.message);
    } finally { setBusy(false); }
  }
  return <div className="welcome">
    <form className="welcome-card login" onSubmit={submit} aria-labelledby="login-title">
      <button type="button" className="link back" onClick={() => go('/')}>← Back</button>
      <span className="brand"><span className="mark" aria-hidden="true"/>WattWise</span>
      <h1 id="login-title">Admin login</h1>
      {expired && <p className="message" role="status">{expired}</p>}
      <label>Campus ID<input autoComplete="username" value={campusId} onChange={e => setCampusId(e.target.value)} required placeholder="e.g. BMSIT-DEMO-ADMIN-01"/></label>
      <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required/></label>
      {error && <p className="message bad" role="alert">{error}</p>}
      <button className="primary big" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      <p className="fine">Prototype authentication, not connected to BMSIT&amp;M's identity system. Administrator accounts only.</p>
    </form>
  </div>;
}
