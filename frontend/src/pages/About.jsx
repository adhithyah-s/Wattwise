import React from 'react';
import {Card, Stat} from '../components/common';

export function Trust() {
  return <>
    <p className="lede"><b>The AI never acts on its own.</b> It recommends, a person approves, and the server re-validates at execution. This page states what the models do and don't do, how people stay in control, and how data is protected.</p>
    <div className="grid two">
      <Card title="Human in the loop">
        <ol className="small">
          <li>The detector flags waste only with evidence: scheduled use, occupancy, meter reading against expected idle, and data freshness.</li>
          <li>The planner compares at least three plans over the same horizon and picks the lowest expected cost, including the risk of stranding someone.</li>
          <li>An administrator must approve or reject. Viewers can look but the server refuses their changes (403).</li>
          <li>At execution the server re-checks occupancy, data freshness, permissions and expiry. A returning occupant cancels a pending shutdown, and the reason is recorded.</li>
          <li>Essential loads (servers, networking, room services) are on an exclusion list and are never switched off.</li>
          <li>Every measured kWh of saving is traced to an action ID and a meter interval. Estimates and measurements are always shown separately.</li>
        </ol>
      </Card>
      <Card title="What the models do and don't do">
        <ul className="small">
          <li><b>Do:</b> forecast 15-minute demand per room (LightGBM) with a calibrated 80% interval, flag waste, rank plans by expected cost, and explain each forecast with TreeSHAP factor groups.</li>
          <li><b>Don't:</b> bill anyone, control safety-critical systems, identify people, or act without approval.</li>
          <li><b>No generative AI.</b> Explanations, work orders and answers to questions are fixed templates over stored numbers. A language model could invent a recommendation, so none is used.</li>
          <li><b>Known limits, stated openly.</b> On simulated rooms, accuracy measures how well the model recovers the generator, not the real world. Real-world accuracy is shown on the real La Trobe meter and the 188-day UNICON study (19.6% lower error than the weekly baseline). Tariff, demand-charge and kit costs are configurable assumptions.</li>
        </ul>
      </Card>
      <Card title="Privacy">
        <ul className="small">
          <li>Only aggregate occupant counts per room and interval are accepted. Any extra field, such as a MAC address or person ID, rejects the row.</li>
          <li>Raw ingested readings and quarantine records are deleted after the retention window (400 days by default, <code>WATTWISE_RETENTION_DAYS</code>), on every ingest.</li>
          <li>No student accounts or pages. Analyst workspaces are isolated per campus.</li>
        </ul>
      </Card>
      <Card title="Security controls">
        <ul className="small">
          <li>Server-side sessions in HttpOnly, SameSite cookies, with 30-minute idle and 8-hour absolute expiry.</li>
          <li>CSRF token on every state change; PBKDF2 password hashes kept outside the frontend.</li>
          <li>Database-backed login throttling that survives restarts, and a per-client read rate limit on the API.</li>
          <li>Role-based access: administrator, read-only viewer, and campus analyst.</li>
          <li>Security headers (CSP, frame denial, no-referrer). Device keys are stored only as SHA-256 hashes.</li>
          <li>Dependencies are checked with <code>pip-audit</code> and the 250+ tests run in GitHub Actions on every push.</li>
        </ul>
      </Card>
    </div>
  </>;
}

export function System() {
  const steps = ['Meters and occupancy counters', 'Ingestion (validate, de-duplicate, quarantine)', 'Store (SQLite or PostgreSQL)', 'Forecast (LightGBM + conformal)',
    'Detect waste (evidence)', 'Plan (expected cost, CP-SAT)', 'Human approves', 'Re-validate and act', 'Measure saving per interval'];
  return <>
    <Card title="Architecture: from sensor to measured saving">
      <svg viewBox="0 0 1000 150" role="img" aria-label="Data flow from sensors to measured savings" className="arch">
        {steps.map((s, i) => {
          const x = 8 + i * 110;
          const words = s.split(' ');
          const lines = [];
          let line = '';
          for (const w of words) { if ((line + ' ' + w).trim().length > 14) { lines.push(line); line = w; } else line = (line + ' ' + w).trim(); }
          lines.push(line);
          return <g key={s}>
            <rect x={x} y="30" width="96" height="90" rx="10" className={i === 6 ? 'arch-human' : 'arch-box'}/>
            {lines.map((l, j) => <text key={j} x={x + 48} y={62 + j * 15 - (lines.length - 1) * 6} textAnchor="middle" className="arch-text">{l}</text>)}
            {i < steps.length - 1 && <path d={`M${x + 97} 75 L${x + 109} 75`} className="arch-arrow" markerEnd="url(#arrow)"/>}
          </g>;
        })}
        <defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L10 5 L0 10 z"/></marker></defs>
      </svg>
      <p className="muted small">FastAPI backend, React frontend. The campus is also exported as a Brick Schema model so a building-management system can read it.</p>
    </Card>
    <div className="stats">
      <Stat label="Forecast 1,000 rooms × 96 intervals" value="118" unit="ms" note="One core, Python 3.13 (docs/BENCHMARK.md)"/>
      <Stat label="Train 1,000 room models" value="12.6" unit="s" note="Five weeks of 15-minute data each, single thread"/>
      <Stat label="GET /api/overview" value="21" unit="ms" note="Median; p95 30 ms (7 rooms)"/>
      <Stat label="Tests" value="250+" note="Run on every push in GitHub Actions"/>
    </div>
    <div className="grid two">
      <Card title="Concurrent use in a local test">
        <p>50 simultaneous demo sessions completed 400 requests with no failures on a temporary PostgreSQL database. Half the users were viewers. Each session had its own simulation.</p>
        <p className="small muted">95% of logins took at most 4.44 s. This in-process test used synthetic rooms and excluded internet latency, Vercel and Blob storage. Hosted capacity is still unverified.</p>
      </Card>
      <Card title="How it scales from 7 rooms to many campuses">
        <ul className="small">
          <li><b>Per-room models train independently</b>, so training is embarrassingly parallel across a job queue.</li>
          <li><b>Ingestion is idempotent and device-keyed</b>, so it scales horizontally behind a load balancer.</li>
          <li><b>The solver runs per block and evening</b>, not campus-wide, so its size stays bounded.</li>
          <li><b>Many campuses, one deployment.</b> Analyst accounts already isolate each campus's rooms, data and models.</li>
          <li><b>What changes:</b> PostgreSQL (adapter included, <code>docker compose up</code>), a job queue for training, a read replica. <b>What doesn't:</b> the models and the API contract.</li>
        </ul>
      </Card>
      <Card title="Run it yourself">
        <pre className="small">{`docker compose up --build
# app on http://localhost:8000 with PostgreSQL

python -m unittest discover -s tests
python -m scripts.benchmark`}</pre>
      </Card>
    </div>
  </>;
}
