let csrf = '';
export function setCsrf(token) { csrf = token || ''; }

export class AuthError extends Error {}

// Changes to campus data need the password. A 428 answer opens the password prompt, then the request is sent again once.
export function askPassword() {
  return new Promise((resolve, reject) => window.dispatchEvent(new CustomEvent('wattwise:confirm', {detail: {resolve, reject}})));
}

export async function request(path, body, retried = false) {
  return (await send(path, body, retried)).json();
}

// Keep the exact server representation for evidence downloads. Serializing a
// parsed object again can change numeric types in a hashed impact snapshot.
export async function requestSnapshot(path) {
  const text = await (await send(path)).text();
  return {text, report: JSON.parse(text)};
}

async function send(path, body, retried = false) {
  const options = {credentials: 'same-origin', headers: {}};
  if (body !== undefined) {
    options.method = 'POST';
    options.headers = {'Content-Type': 'application/json', 'X-CSRF-Token': csrf};
    options.body = JSON.stringify(body);
  }
  let response = await fetch('/api' + path, options);
  // Concurrent reads can race when the hosted session records its last activity.
  if (body === undefined && response.status === 409) {
    response = await fetch('/api' + path, options);
  }
  if (response.status === 401) {
    const problem = await response.json().catch(() => ({}));
    window.dispatchEvent(new CustomEvent('wattwise:signed-out', {detail: problem.detail}));
    throw new AuthError(problem.detail || 'Sign in required.');
  }
  if (response.status === 428 && !retried) {
    await askPassword();
    return send(path, body, true);
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    const error = new Error(Array.isArray(problem.detail) ? problem.detail.map(v => v.loc.slice(1).join('.') + ': ' + v.msg).join(' · ') : problem.detail || 'Request failed (' + response.status + ').');
    error.status = response.status;
    throw error;
  }
  return response;
}

const ist = (opts) => new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Kolkata', ...opts});
export const time = iso => iso ? ist({hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).format(new Date(iso)) : '–';
export const date = iso => ist({day: '2-digit', month: 'short', year: 'numeric'}).format(new Date(iso));
export const day = iso => ist({weekday: 'short', day: '2-digit', month: 'short'}).format(new Date(iso));
export const stamp = iso => iso ? day(iso) + ', ' + time(iso) + ' IST' : '–';
export const fmt = (n, digits = 2) => n == null ? 'Unavailable' : Number(n).toLocaleString('en-GB', {maximumFractionDigits: digits, minimumFractionDigits: Math.min(1, digits)});
export const kw = n => n == null ? 'Unavailable' : fmt(n) + ' kW';
export const kwh = n => n == null ? 'Unavailable' : fmt(n) + ' kWh';
export const ROOM_COLORS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
export function roomColor(rooms, id) { return ROOM_COLORS[Math.max(0, rooms.findIndex(r => (r.id || r.room) === id)) % 8]; }
export const go = path => { window.location.hash = path; };
export const inr = n => n == null ? '–' : '₹' + Number(n).toLocaleString('en-IN', {maximumFractionDigits: n >= 1000 ? 0 : 2, minimumFractionDigits: n >= 1000 ? 0 : 2});
export const co2 = n => n == null ? '–' : (n >= 1000 ? fmt(n / 1000, 2) + ' t' : fmt(n, 2) + ' kg') + ' CO₂';
export const impact = i => i ? inr(i.inr) + ' · ' + co2(i.co2_kg) : '';
export const pct = n => n == null ? '–' : fmt(100 * n, 1) + '%';
