import React, {useState} from 'react';
import {useData, Loader, Card, Tag} from '../components/common';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function Month({m, compact}) {
  const first = new Date(Date.UTC(m.year, m.month - 1, 1)).getUTCDay();
  const pad = (first + 6) % 7;
  return <div className={'month' + (compact ? ' compact' : '')}>
    {compact && <h3>{MONTHS[m.month - 1]}</h3>}
    {!m.verified && <p className="muted small">{m.message}</p>}
    <div className="cal-grid">
      {WD.map(w => <span key={w} className="wd">{compact ? w[0] : w}</span>)}
      {Array.from({length: pad}).map((_, i) => <span key={'p' + i}/>)}
      {m.days.map(d => {
        const cls = !d.covered ? 'none' : d.holiday ? 'holiday' : d.assessment ? 'assessment' : d.instructional ? 'teach' : 'off';
        return <div key={d.date} className={'cal-day ' + cls} title={d.events.join('; ') || (d.covered ? (d.instructional ? 'Instructional day' : 'No classes') : 'No verified data')}>
          <b>{Number(d.date.slice(8))}</b>
          {!compact && d.events.map(e => <span key={e} className="cal-ev">{e}</span>)}
        </div>;
      })}
    </div>
  </div>;
}

export default function Calendar({revision}) {
  const [view, setView] = useState('month');
  const [year, setYear] = useState(2026);
  const [month, setMonth] = useState(12);
  const path = view === 'month' ? `/college/calendar?year=${year}&month=${month}` : `/college/calendar?year=${year}`;
  function shift(n) { let m = month + n, y = year; if (m < 1) { m = 12; y--; } if (m > 12) { m = 1; y++; } setMonth(m); setYear(y); }
  return <Card title="Academic calendar" aside={<Tag kind="verified"/>}>
    <div className="filters">
      <div className="seg"><button aria-pressed={view === 'month'} onClick={() => setView('month')}>Month</button><button aria-pressed={view === 'year'} onClick={() => setView('year')}>Year</button></div>
      {view === 'month' ? <><button onClick={() => shift(-1)} aria-label="Previous month">←</button><b>{MONTHS[month - 1]} {year}</b><button onClick={() => shift(1)} aria-label="Next month">→</button></>
        : <><button aria-label="Previous year" onClick={() => setYear(year - 1)}>←</button><b>{year}</b><button aria-label="Next year" onClick={() => setYear(year + 1)}>→</button></>}
    </div>
    <ul className="legend"><li><i className="swatch" style={{'--c': '#cfe3f9'}}/>Instructional day</li><li><i className="swatch" style={{'--c': '#fbd3c0'}}/>Holiday</li>
      <li><i className="swatch" style={{'--c': '#fde7a6'}}/>Assessment</li><li><i className="swatch" style={{'--c': '#ececec'}}/>No classes (Sunday / outside term)</li><li><i className="swatch" style={{'--c': '#fff'}}/>No verified data</li></ul>
    <CalendarResults key={path} path={path} revision={revision}/>
  </Card>;
}

// Month and year have different response shapes. A new date starts with its own loading state.
function CalendarResults({path, revision}) {
  const state = useData(path, revision);
  return <Loader state={state}>{d => <>
    {d.days ? <Month m={d}/> : <>
      <div className="year">{d.months.map(m => <Month key={m.month} m={m} compact/>)}</div>
      <h3>Verified events in {d.year}</h3>
      {d.events.length ? <div className="scroll"><table><thead><tr><th>Dates</th><th>Event</th><th>Type</th><th>Source</th></tr></thead><tbody>
        {d.events.map(e => <tr key={e.start + e.title}><td>{e.start}{e.end !== e.start && ' → ' + e.end}</td><td>{e.title}</td><td>{e.kind}</td><td><a href={e.source} target="_blank" rel="noreferrer">PDF</a></td></tr>)}</tbody></table></div>
        : <p>No verified published calendar information is imported for {d.year}.</p>}
    </>}
    <p className="muted small">Source: <a href={d.meta.source} target="_blank" rel="noreferrer">{d.meta.title}</a> · approved {d.meta.approved} · {d.meta.academic_year} · {d.meta.status}. {d.meta.note} Used as forecasting inputs: instructional days, holidays and assessment days.</p>
  </>}</Loader>;
}
