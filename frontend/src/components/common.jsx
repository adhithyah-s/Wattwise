import React, {useEffect, useState} from 'react';
import {request, AuthError} from '../api/client';

export function useData(path, revision) {
  const [state, setState] = useState({data: null, error: '', loading: true});
  useEffect(() => {
    let live = true;
    setState(s => ({...s, loading: true}));
    request(path).then(data => live && setState({data, error: '', loading: false}))
      .catch(e => live && setState(s => ({...s, error: e instanceof AuthError ? '' : e.message, loading: false})));
    return () => { live = false; };
  }, [path, revision]);
  return state;
}

export function Loader({state, children}) {
  if (state.error) return <div className="message bad" role="alert">{state.error}</div>;
  if (!state.data) return <SlowLoading/>;
  return children(state.data);
}

export function Tabs({items, current}) {
  return <nav className="tabs" aria-label="Section views">{items.map(([href, label]) =>
    <a key={href} href={'#' + href} aria-current={current === href ? 'page' : undefined}>{label}</a>)}</nav>;
}

export function Status({value}) {
  const tone = {'Review needed': 'warn', 'Check meter': 'bad', 'Waste suspected': 'warn status-centered', 'Protected': 'info',
    'After-hours occupancy': 'info', 'Class just ended': 'info', blocked: 'bad', executed: 'good', rejected: '', expired: ''}[value] ?? '';
  return <span className={'status ' + tone}>{value}</span>;
}

export const Tag = ({kind}) => kind === 'verified'
  ? <span className="pill verified">Verified source</span>
  : <span className="pill sim">Simulated</span>;

export function Card({title, aside, children, className = ''}) {
  return <section className={'card ' + className}>
    {(title || aside) && <div className="card-head"><h2>{title}</h2>{aside}</div>}
    {children}
  </section>;
}

export function Method({title = 'Why this is hard', children}) {
  return <aside className="method"><b>{title}.</b> {children}</aside>;
}

export function Stat({label, value, unit, note, tag}) {
  return <div className="stat"><span className="stat-label">{label}{tag}</span>
    <span className="stat-value">{value}{unit && <small> {unit}</small>}</span>{note && <span className="stat-note">{note}</span>}</div>;
}

/** Loading text that explains itself if the wait gets long (the forecast model trains once after start-up). */
export function SlowLoading() {
  const [slow, setSlow] = useState(false);
  useEffect(() => { const t = setTimeout(() => setSlow(true), 2500); return () => clearTimeout(t); }, []);
  return <p className="loading" aria-live="polite">{slow ? 'Preparing the forecast model. The first load after starting WattWise takes about 15 seconds…' : 'Loading…'}</p>;
}
