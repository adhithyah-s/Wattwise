# Privacy and security

## Data collected
- **Occupancy:** aggregate counts per room and 15-minute interval only. The ingestion API rejects any row with fields beyond `room, interval_end, kw, occupants, temperature_c`, so MAC addresses, device IDs, images or names cannot be submitted. A Wi-Fi-based counter must hash and discard identifiers on the device and send only the count.
- **Timetable and calendar:** published institutional records. Faculty names printed on the sheets are deliberately not imported.
- **Accounts:** one fictional admin. The Campus ID, display name, role and a PBKDF2-SHA256 password hash are stored in `config/admins.json`.

This follows the data-minimisation principle of India's Digital Personal Data Protection Act, 2023: collect only what the purpose needs. It is a design intent, not a legal compliance claim.

**Retention (planned, not implemented):** keep raw 15-minute measurements for 13 months and aggregate after that. Delete quarantined rows after 30 days. Session rows are already purged on every login.

## Authentication and authorization
- Login takes a Campus ID and password, checked on the server. Only the Campus Facilities Administrator role can sign in. Unknown IDs, student IDs and wrong passwords get the same generic error, and unknown IDs are hashed too so their response timing matches.
- Sessions are random tokens stored as SHA-256 on the server. The cookie is HttpOnly and SameSite=Strict, and is Secure automatically over HTTPS or when hosted. Sessions expire after 30 minutes idle or 8 hours in total. Logout deletes the server session. Expired sessions are purged at login.
- A CSRF token is required on every state-changing admin request.
- Throttling is stored in the database, so it survives restarts. A Campus ID is locked after 5 failures in 15 minutes from any address, and an address after 20 failures across any IDs.
- Devices authenticate with per-device keys, stored as SHA-256 in `config/devices.json`. Each device can write only to the rooms it is registered for.
- Every `/api` route except login, logout and device ingestion requires an admin session. The API docs and schema are disabled.

## Web hardening
- Responses carry Content-Security-Policy (`default-src 'self'`, `frame-ancestors 'none'`), X-Frame-Options DENY, X-Content-Type-Options nosniff, Referrer-Policy no-referrer, Permissions-Policy and COOP. API responses are `no-store`. HSTS is sent over HTTPS.
- All SQL is parameterised. Request bodies are validated by Pydantic or the ingestion validator, and ingestion batches are capped at 2 MB and 5,000 rows.

## Responsible operation
- WattWise never switches equipment on its own. Each recommendation needs an explicit admin approval, which is re-validated on the server (occupancy, freshness, permission, expiry). Every decision, block and expiry is written to the audit log with its actor.
- Occupied rooms and essential loads (servers, cooling, networking, room services) are protected by hard constraints.
- Simulated values are labelled "Simulated" in the UI. Estimates are kept apart from measured simulated savings.

## Known gaps
- The demo credentials and device key are fictional and published in the README. Replace them before any real deployment.
- There is no rate limiting on API reads and no `pip-audit` run in CI. SQLite is single-node. The login is a prototype, not BMSIT&M SSO.

## Roles (v3.3)

| Role | Can see | Can change |
| --- | --- | --- |
| Campus Facilities Administrator (approver) | Everything | Approve or reject actions, run the simulation |
| Campus Facilities Viewer | Every page, plus the what-if and schedule tools | Nothing. The server returns 403 for any change |
| Campus Energy Analyst | Only their own campus account | Their own campus data |
