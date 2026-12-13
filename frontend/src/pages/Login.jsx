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
      <h1 id="login-title">Account login</h1>
      {expired && <p className="message" role="status">{expired}</p>}
      <label>Campus ID or email<input autoComplete="username" value={campusId} onChange={e => setCampusId(e.target.value)} required placeholder="e.g. BMSIT-DEMO-ADMIN-01"/></label>
      <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required/></label>
      {error && <p className="message bad" role="alert">{error}</p>}
      <button className="primary big" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      <section aria-label="Demo credentials">
        <h2>Demo credentials</h2>
        <div>Campus ID <code>BMSIT-DEMO-ADMIN-01</code></div>
        <div>Password <code>WattWise-Demo-2026</code></div>
        <div className="small muted">Read-only viewer: <code>BMSIT-DEMO-VIEWER-01</code> / <code>WattWise-Viewer-2026</code></div>
      </section>
      <p><a href="#/reset">Forgot your password?</a></p>
      <p>New to WattWise? <a href="#/register">Create an analysis account</a></p>
    </form>
  </div>;
}


export function ResetPassword() {
  const [form, setForm] = useState({email: '', recovery_code: '', password: '', password2: ''});
  const [error, setError] = useState(''), [busy, setBusy] = useState(false), [code, setCode] = useState('');
  const set = key => e => setForm(f => ({...f, [key]: e.target.value}));
  async function submit(e) {
    e.preventDefault(); setError('');
    if (form.password !== form.password2) { setError('The two new passwords do not match.'); return; }
    setBusy(true);
    try { setCode((await request('/auth/reset', {email: form.email, recovery_code: form.recovery_code, password: form.password})).recovery_code); }
    catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  if (code) return <div className="welcome"><div className="welcome-card login">
    <span className="brand"><span className="mark" aria-hidden="true"/>WattWise</span>
    <h1>Password changed</h1>
    <p>Your old recovery code no longer works. Here is your new one. Save it now; it is shown only once.</p>
    <p className="recovery-code"><code>{code}</code></p>
    <button className="primary big" onClick={() => go('/login')}>Sign in with the new password</button>
  </div></div>;
  return <div className="welcome">
    <form className="welcome-card login" onSubmit={submit} aria-labelledby="reset-title">
      <button type="button" className="link back" onClick={() => go('/login')}>← Login</button>
      <span className="brand"><span className="mark" aria-hidden="true"/>WattWise</span>
      <h1 id="reset-title">Reset your password</h1>
      <p className="small muted">Use the recovery code you saved when you created the account. Admin demo accounts are reset by the site owner instead.</p>
      <label>Account email<input type="email" autoComplete="username" required value={form.email} onChange={set('email')}/></label>
      <label>Recovery code<input required placeholder="ABCD-EFGH-JKLM-NPQR" autoComplete="off" value={form.recovery_code} onChange={set('recovery_code')}/></label>
      <label>New password<input type="password" autoComplete="new-password" required minLength="10" value={form.password} onChange={set('password')}/></label>
      <label>New password again<input type="password" autoComplete="new-password" required minLength="10" value={form.password2} onChange={set('password2')}/></label>
      {error && <p className="message bad" role="alert">{error}</p>}
      <button className="primary big" disabled={busy}>{busy ? 'Checking…' : 'Set new password'}</button>
    </form>
  </div>;
}
