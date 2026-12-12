import React, {useEffect, useRef, useState} from 'react';
import {request} from '../api/client';

/** Password prompt. Opens whenever the server answers 428, or when a page calls askPassword(). */
export function PasswordPrompt() {
  const [pending, setPending] = useState(null);
  const [password, setPassword] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const input = useRef(null);
  useEffect(() => {
    const open = e => { setPending(p => { if (p) p.reject(new Error('Cancelled.')); return e.detail; }); setPassword(''); setError(''); };
    window.addEventListener('wattwise:confirm', open);
    return () => window.removeEventListener('wattwise:confirm', open);
  }, []);
  useEffect(() => { if (pending) input.current?.focus(); }, [pending]);
  if (!pending) return null;
  function cancel() { pending.reject(new Error('Cancelled. Nothing was changed.')); setPending(null); }
  async function submit(e) {
    e.preventDefault(); setBusy(true); setError('');
    try {
      await request('/account/confirm', {password});
      pending.resolve(); setPending(null);
      window.dispatchEvent(new Event('wattwise:confirmed'));
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <div className="modal-backdrop" onKeyDown={e => e.key === 'Escape' && cancel()}>
    <form className="modal card" role="dialog" aria-modal="true" aria-labelledby="confirm-title" onSubmit={submit}>
      <h2 id="confirm-title">Confirm it’s you</h2>
      <p className="small muted">Enter your account password to change or delete campus data. You won’t be asked again for 10 minutes.</p>
      <label>Password<input ref={input} type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)}/></label>
      {error && <p role="alert" className="message bad">{error}</p>}
      <div className="modal-actions"><button type="button" onClick={cancel}>Cancel</button>
        <button className="primary" disabled={busy || !password}>{busy ? 'Checking…' : 'Confirm'}</button></div>
    </form>
  </div>;
}
