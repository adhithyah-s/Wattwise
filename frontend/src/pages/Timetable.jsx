import React, {useState} from 'react';
import {useData, Loader, Card, Tag} from '../components/common';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

export default function Timetable({revision}) {
  const [f, setF] = useState({department: '', semester: '', section: '', room: '', weekday: '', on: '', q: ''});
  const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v !== '')).toString();
  const state = useData('/college/timetable' + (query ? '?' + query : ''), revision);
  const set = key => e => setF({...f, [key]: e.target.value, ...(key === 'on' && e.target.value ? {weekday: ''} : {})});
  return <Loader state={state}>{d => <>
    <Card title="Searchable class timetable" aside={<Tag kind="verified"/>}>
      <div className="filters wrap">
        <label>Search<input value={f.q} onChange={set('q')} placeholder="Subject, room or section"/></label>
        <label>Department<select value={f.department} onChange={set('department')}><option value="">All</option>{d.facets.departments.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Semester<select value={f.semester} onChange={set('semester')}><option value="">All</option>{d.facets.semesters.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Section<select value={f.section} onChange={set('section')}><option value="">All</option>{d.facets.sections.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Room<select value={f.room} onChange={set('room')}><option value="">All</option>{d.facets.rooms.map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Weekday<select value={f.weekday} onChange={set('weekday')} disabled={!!f.on}><option value="">All</option>{DAYS.map((x, i) => <option key={x} value={i}>{x}</option>)}</select></label>
        <label>Date<input type="date" value={f.on} onChange={set('on')}/></label>
        <button onClick={() => setF({department: '', semester: '', section: '', room: '', weekday: '', on: '', q: ''})}>Clear</button>
      </div>
      {d.message && <p className="message" role="status">{d.message}</p>}
      {d.date_context && d.date_context.events.length > 0 && <p className="muted small">Calendar on {d.date_context.date}: {d.date_context.events.join('; ')}</p>}
      <p className="muted small">{d.count} entries. Activities that do not state a location on the sheet (placements, library, sports, projects, IIC) are listed but are not counted as room occupancy.</p>
      <div className="scroll tall"><table><thead><tr><th>Day</th><th>Time</th><th>Periods</th><th>Dept</th><th className="semester-col">Semester</th><th>Section</th><th>Subject</th><th>Room</th><th>Type</th><th>Academic year</th><th>Effective</th><th>Source</th><th>Status</th></tr></thead>
        <tbody>{d.rows.map(r => <tr key={r.id}><td>{r.weekday_name}</td><td>{r.start}–{r.end}</td><td>{r.periods}</td><td>{r.department}</td><td className="semester-col">Sem {r.semester}</td><td className="section-col">Section {r.section}</td>
          <td>{r.subject}</td><td>{r.kind === 'activity' ? 'Not stated' : r.room}</td><td>{r.kind === 'activity' ? 'Activity (location not stated)' : r.kind}</td><td>{r.academic_year}</td><td>{r.effective_from}</td>
          <td><a href={r.source} target="_blank" rel="noreferrer">PDF p.{r.source_page}</a></td><td><span className="pill verified">{r.status}</span></td></tr>)}
          {!d.rows.length && <tr><td colSpan="13">No verified published timetable entries match these filters. WattWise does not invent schedules.</td></tr>}</tbody></table></div>
    </Card>
    <Card title="Sources and coverage">
      <p className="small">{d.sources.verification_method} Retrieved {d.sources.retrieved}.</p>
      <ul className="small">{d.sources.timetables.map(t => <li key={t.source}><b>{t.department_name}, semester {t.semester}</b> ({t.academic_year}): <a href={t.source} target="_blank" rel="noreferrer">{t.source}</a> · {t.status}. {t.note}</li>)}</ul>
      <p className="small"><b>Not imported:</b></p>
      <ul className="small">{d.sources.not_imported.map(t => <li key={t.title}>{t.title}: {t.reason} <a href={t.source} target="_blank" rel="noreferrer">Index</a></li>)}</ul>
    </Card>
  </>}</Loader>;
}
