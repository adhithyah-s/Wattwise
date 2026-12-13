# Privacy and security

## Data collected
- **Occupancy:** aggregate counts per room and 15-minute interval only. The ingestion API rejects any row with fields beyond `room, interval_end, kw, occupants, temperature_c`. Quarantine keeps the receipt time, authenticated source, row number, recognized room and a generic reason. It discards submitted payloads and unknown field names. Existing raw rejections are redacted on local startup or on the next hosted write after an upgrade. A Wi-Fi-based counter must hash and discard identifiers on the device and send only the count.
- **Timetable and calendar:** published institutional records. Faculty names printed on the sheets are deliberately not imported.
- **Accounts** include the fictional facilities administrator configured in `config/admins.json` and campus analysts who register with an email address. Analyst records in SQLite contain the normalized email as the account identifier, name, password hash, campus and setup data. Keep the database and exported files private.
- **Local reports** use compressed snapshots in SQLite. A snapshot is readable only during its active session and demo run, where applicable. The default lifetime is 15 minutes. Expired copies are removed on startup or when a report is saved. Logout or reset removes the associated copies. A file exported to disk has its own lifetime and can include room names, costs, occupancy evidence and decision baselines.
- **Local forecast jobs** keep one request per analyst account. A replacement supersedes the previous request. Results are checked against the campus revision and changes to readings, rates and decisions. Account deletion removes the request and rate history. A portfolio compares only reports provided as files. It grants no access to another account.

This follows the data-minimisation principle of India's Digital Personal Data Protection Act, 2023: collect only what the purpose needs. It is a design intent, not a legal compliance claim.

**Retention (planned, not implemented):** keep raw 15-minute measurements for 13 months and aggregate after that. Delete quarantined rows after 30 days. Session rows are already purged on every login.

## Authentication and authorization
- A campus ID or registered analyst email and password are checked on the server. Administrators use a simulated campus. Each analyst account has its own setup, readings and operational records.
- Sessions are random tokens stored as SHA-256 on the server. The cookie is HttpOnly and SameSite=Strict, and is Secure automatically over HTTPS or when hosted. Sessions expire after 30 minutes idle or 8 hours in total. Logout deletes the server session. Expired sessions are purged at login.
- A CSRF token is required on every state-changing admin request.
- Throttling is stored in the database, so it survives restarts. A Campus ID is locked after 5 failures in 15 minutes from any address, and an address after 20 failures across any IDs.
- Devices authenticate with per-device keys, stored as SHA-256 in `config/devices.json`. Each device can write only to the rooms it is registered for.
- Access depends on the route. Registration and recovery are separate from signed-in operations. The local impact report uses the signed-in account. Historical rate replacement requires an analyst with recent password confirmation. The demo calendar is restricted to administrators. API documentation and the schema are disabled.

## Web hardening
- Responses carry Content-Security-Policy (`default-src 'self'`, `frame-ancestors 'none'`), X-Frame-Options DENY, X-Content-Type-Options nosniff, Referrer-Policy no-referrer, Permissions-Policy and COOP. API responses are `no-store`. HSTS is sent over HTTPS.
- All SQL is parameterised. Request bodies are validated by Pydantic or the ingestion validator, and ingestion batches are capped at 2 MB and 5,000 rows.

## Responsible operation
- WattWise never switches equipment on its own. Each recommendation needs an explicit admin approval, which is re-validated on the server (occupancy, freshness, permission, expiry). Every decision, block and expiry is written to the audit log with its actor.
- Occupied rooms and essential loads (servers, cooling, networking, room services) are protected by hard constraints.
- Simulated values are labelled "Simulated" in the UI. Estimates are kept apart from measured simulated savings.

## Known gaps
- The demo credentials and device key are fictional and published in the README. Replace them before any real deployment.
- API reads are rate-limited in memory per instance (v3.6); `pip-audit` runs in CI. SQLite is single-node (PostgreSQL via `docker compose`). The login is a prototype, not BMSIT&M SSO.

## Roles (v3.3)

| Role | Can see | Can change |
| --- | --- | --- |
| Campus Facilities Administrator (approver) | Everything | Approve or reject actions, run the simulation |
| Campus Facilities Viewer | Every page, plus the what-if and schedule tools | Nothing. The server returns 403 for any change |
| Campus Energy Analyst | Only their own campus account | Their own campus data |

## v3.6 additions

- **Retention:** raw ingested readings and quarantine records older than `WATTWISE_RETENTION_DAYS` (default 400) are deleted on every ingest batch (`ingestion.purge`).
- **Read rate limit:** more than `WATTWISE_READ_LIMIT_PER_MINUTE` (default 600) API reads a minute from one client get HTTP 429. It is in memory per instance; login throttling stays database-backed and survives restarts.
- **Dependency audit:** `pip-audit -r requirements.txt -r requirements-optimizer.txt` reported no known vulnerabilities on 13 Dec 2026, and runs in GitHub Actions with the tests on every push.
- **Question layer:** `GET /api/ask` answers a fixed list of questions from stored numbers. It uses no language model, cannot change anything, and is available to viewers.
