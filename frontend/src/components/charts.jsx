import React, {useLayoutEffect, useRef, useState} from 'react';
import {fmt, time, day} from '../api/client';

function useWidth(initial = 640) {
  const ref = useRef(null);
  const [width, setWidth] = useState(initial);
  useLayoutEffect(() => {
    const resize = () => ref.current && setWidth(Math.max(260, ref.current.clientWidth));
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

const niceTop = max => {
  if (!(max > 0)) return 1;
  const step = Math.pow(10, Math.floor(Math.log10(max)));
  return [1, 2, 2.5, 5, 10].map(m => m * step).find(v => v >= max) ;
};

export function Legend({items}) {
  return <ul className="legend" aria-label="Legend">{items.map(item =>
    <li key={item.label}><i className={item.dash ? 'swatch dash' : 'swatch'} style={{'--c': item.color}}/>{item.label}
      {item.value != null && <b>{item.value}</b>}</li>)}</ul>;
}

/** Line chart with a crosshair tooltip. One y-axis, one unit. */
export function LineChart({points, series, unit, nowIndex, height = 260, label, band, clock}) {
  const localTime = clock?.time || time;
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const values = points.flatMap(p => [...series.map(s => p[s.key]), band ? p.hi : null]).filter(v => v != null);
  const top = niceTop(Math.max(...values, 0.1) * 1.08);
  const left = 44, right = width - 12, bottom = height - 28, plotTop = 12;
  const x = i => left + i * (right - left) / Math.max(1, points.length - 1);
  const y = v => bottom - v * (bottom - plotTop) / top;
  const path = key => points.map((p, i) => p[key] == null ? '' :
    ((i && points[i - 1][key] != null) ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(p[key]).toFixed(1)).join(' ');
  // Label whole clock hours (every 6 h, or 12 h on narrow screens) so axis times never look offset from the clock.
  const tickHours = width < 520 ? 12 : 6;
  const ticks = points.map((p, i) => i).filter(i => {
    const t = localTime(points[i].time);
    return t.endsWith(':00') && Number(t.slice(0, 2)) % tickHours === 0;
  });
  function move(e) {
    const box = e.currentTarget.getBoundingClientRect();
    const i = Math.round((e.clientX - box.left - left) / (right - left) * (points.length - 1));
    setHover(i >= 0 && i < points.length ? i : null);
  }
  const hp = hover != null ? points[hover] : null;
  return <div className="chart" ref={ref}>
    <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}
      onMouseMove={move} onMouseLeave={() => setHover(null)}>
      <text x="0" y="-8" className="axis-unit">{unit}</text>
      {[0, .25, .5, .75, 1].map(f => <g key={f}><line x1={left} x2={right} y1={y(top * f)} y2={y(top * f)} className="grid"/>
        <text x={left - 6} y={y(top * f) + 4} textAnchor="end" className="tick">{fmt(top * f, 1)}</text></g>)}
      {nowIndex != null && nowIndex >= 0 && <g><line x1={x(nowIndex)} x2={x(nowIndex)} y1={plotTop} y2={bottom} className="now-line"/>
        <text x={x(nowIndex) + 4} y={plotTop + 10} className="tick now-label">Simulation now · {time(points[nowIndex].time)}</text></g>}
      {band && (() => {
        const idx = points.map((p, i) => i).filter(i => points[i].lo != null);
        if (!idx.length) return null;
        const d = idx.map((i, k) => (k ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(points[i].hi).toFixed(1)).join(' ') + ' ' +
          idx.slice().reverse().map(i => 'L' + x(i).toFixed(1) + ' ' + y(points[i].lo).toFixed(1)).join(' ') + 'Z';
        return <path d={d} fill={band.color} opacity="0.18"/>;
      })()}
      {series.map(s => <path key={s.key} d={path(s.key)} fill="none" stroke={s.color} strokeWidth="2"
        strokeDasharray={s.dash ? '5 4' : undefined} strokeLinejoin="round"/>)}
      {ticks.map(i => <text key={i} x={x(i)} y={height - 8} textAnchor="middle" className="tick">{localTime(points[i].time)}</text>)}
      {hp && <g><line x1={x(hover)} x2={x(hover)} y1={plotTop} y2={bottom} className="crosshair"/>
        {series.map(s => hp[s.key] != null && <circle key={s.key} cx={x(hover)} cy={y(hp[s.key])} r="4" fill={s.color} stroke="var(--surface)" strokeWidth="2"/>)}</g>}
    </svg>
    {hp && <div className="tooltip" style={{left: Math.min(x(hover) + 12, width - 190)}}>
      <strong>{clock ? 'Interval ending ' + clock.stamp(hp.time) : day(hp.time) + ' · interval ending ' + time(hp.time) + ' IST'}</strong>
      {series.map(s => <span key={s.key}><i className="swatch" style={{'--c': s.color}}/>{s.label}: {hp[s.key] == null ? 'no data' : fmt(hp[s.key], 3) + ' ' + unit}</span>)}
      {band && hp.lo != null && <span><i className="swatch" style={{'--c': band.color}}/>{band.label}: {fmt(hp.lo, 3)}–{fmt(hp.hi, 3)} {unit}</span>}
    </div>}
    <Legend items={[...series.map(s => ({label: s.label, color: s.color, dash: s.dash})), ...(band ? [{label: band.label, color: band.color}] : [])]}/>
  </div>;
}

/** Vertical grouped or stacked bars with exact value labels. */
export function BarChart({rows, series, unit, stacked = false, height = 240, label}) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const totals = rows.map(r => stacked ? series.reduce((a, s) => a + (r.values[s.key] || 0), 0) : Math.max(0, ...series.map(s => r.values[s.key] || 0)));
  const top = niceTop(Math.max(...totals, 0.1) * 1.15);
  const narrow = (width - 52) / rows.length < 80;
  const left = 44, right = width - 8, bottom = height - (narrow ? 64 : 40), plotTop = 16;
  const band = (right - left) / rows.length;
  const inner = Math.min(band * 0.72, stacked ? 46 : 28 * series.length);
  const barW = stacked ? inner : (inner - 2 * (series.length - 1)) / series.length;
  const y = v => bottom - v * (bottom - plotTop) / top;
  const dp = top <= 1 ? 2 : 1;
  return <div className="chart" ref={ref}>
    <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <text x="0" y="-8" className="axis-unit">{unit}</text>
      {[0, .5, 1].map(f => <g key={f}><line x1={left} x2={right} y1={y(top * f)} y2={y(top * f)} className="grid"/>
        <text x={left - 6} y={y(top * f) + 4} textAnchor="end" className="tick">{fmt(top * f, 1)}</text></g>)}
      {rows.map((r, ri) => {
        const x0 = left + ri * band + (band - inner) / 2;
        let acc = 0;
        return <g key={r.label} onMouseEnter={() => setHover(ri)} onMouseLeave={() => setHover(null)}>
          <rect x={left + ri * band} y={plotTop} width={band} height={bottom - plotTop} fill="transparent"/>
          {series.map((s, si) => {
            const v = r.values[s.key] || 0;
            if (stacked) {
              const y1 = y(acc + v), h = Math.max(0, y(acc) - y1 - (acc > 0 && v > 0 ? 2 : 0));
              acc += v;
              return v > 0 && <rect key={s.key} x={x0} y={y1} width={barW} height={h} fill={s.color} rx="2"/>;
            }
            const bx = x0 + si * (barW + 2);
            return <g key={s.key}><rect x={bx} y={y(v)} width={barW} height={Math.max(0, bottom - y(v))} fill={s.color} rx="2"/>
              {barW > 18 && <text x={bx + barW / 2} y={y(v) - 4} textAnchor="middle" className="bar-value">{fmt(v, dp)}</text>}</g>;
          })}
          {stacked && <text x={x0 + inner / 2} y={y(totals[ri]) - 4} textAnchor="middle" className="bar-value">{fmt(totals[ri], 2)}</text>}
          {narrow
            ? <text transform={`translate(${left + ri * band + band / 2},${bottom + 10}) rotate(-35)`} textAnchor="end" className="tick">{r.label.length > 16 ? r.label.slice(0, 15) + '…' : r.label}</text>
            : <text x={left + ri * band + band / 2} y={bottom + 16} textAnchor="middle" className="tick">{r.label.length > 14 && band < 110 ? r.label.slice(0, 12) + '…' : r.label}</text>}
        </g>;
      })}
    </svg>
    {hover != null && <div className="tooltip" style={{left: Math.min(left + hover * band + band / 2, width - 200)}}>
      <strong>{rows[hover].label}</strong>
      {series.map(s => <span key={s.key}><i className="swatch" style={{'--c': s.color}}/>{s.label}: {fmt(rows[hover].values[s.key] || 0, 3)} {unit}</span>)}
    </div>}
    <Legend items={series.map(s => ({label: s.label, color: s.color}))}/>
  </div>;
}

/** Doughnut for part-to-whole, with an exact-value legend. */
export function Doughnut({items, unit, label, center}) {
  const total = items.reduce((a, b) => a + b.value, 0);
  const [hover, setHover] = useState(null);
  let angle = -Math.PI / 2;
  const R = 80, r = 50, cx = 90, cy = 90;
  const arcs = items.map(item => {
    const sweep = total ? item.value / total * Math.PI * 2 : 0;
    const a0 = angle + 0.01, a1 = angle + sweep - 0.01;
    angle += sweep;
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const p = (rad, ang) => [cx + rad * Math.cos(ang), cy + rad * Math.sin(ang)];
    const [x0, y0] = p(R, a0), [x1, y1] = p(R, a1), [x2, y2] = p(r, a1), [x3, y3] = p(r, a0);
    return {...item, d: sweep > 0.03 ? `M${x0} ${y0}A${R} ${R} 0 ${large} 1 ${x1} ${y1}L${x2} ${y2}A${r} ${r} 0 ${large} 0 ${x3} ${y3}Z` : ''};
  });
  const shown = hover != null ? items[hover] : null;
  return <div className="doughnut">
    <svg width="180" height="180" viewBox="0 0 180 180" role="img" aria-label={label}>
      {arcs.map((a, i) => a.d && <path key={a.label} d={a.d} fill={a.color} opacity={hover == null || hover === i ? 1 : .35}
        onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}/>)}
      <text x={cx} y={cy - 4} textAnchor="middle" className="donut-value">{fmt(shown ? shown.value : total, 1)}</text>
      <text x={cx} y={cy + 14} textAnchor="middle" className="tick">{shown ? shown.label.slice(0, 16) : center || unit}</text>
    </svg>
    <ul className="legend vertical">{items.map((item, i) =>
      <li key={item.label} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
        <i className="swatch" style={{'--c': item.color}}/>{item.label}
        <b>{fmt(item.value, 2)} {unit} · {total ? fmt(100 * item.value / total, 1) : 0}%</b></li>)}</ul>
  </div>;
}
