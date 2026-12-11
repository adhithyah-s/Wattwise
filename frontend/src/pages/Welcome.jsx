import React from 'react';
import {go} from '../api/client';

export default function Welcome() {
  return <div className="welcome">
    <div className="welcome-card">
      <span className="brand"><span className="mark" aria-hidden="true"/>WattWise</span>
      <h1>Campus energy operations</h1>
      <p className="lede">Forecast demand, find avoidable load and approve savings across campus rooms.</p>
      <button className="primary big" onClick={() => go('/login')}>Login with Campus ID</button>
      <p className="fine">Prototype for Code Red 2026 · PS-09. Administrator access only.</p>
    </div>
  </div>;
}
