# WattWise local integration guide

13 December 2026 · [Results and remaining work](PHASE_3C_LOCAL_REPORT.md)

The default app keeps using its local SQLite database and existing login. The optional database and identity integrations need separate configuration. The tests below work without university infrastructure. No test needs to use the campus database, a live identity provider or a hosted account.

## Reproduce the local checks

Run from the project folder in a fresh PowerShell window, with no application database, institutional provider or hosted credentials configured. This machine already has the optional wheels in `runtime/phase3c-deps`. On a fresh checkout, the optional installation is `.\.venv\Scripts\python.exe -m pip install --target runtime/phase3c-deps -r scripts/requirements-integrations.txt`. The following commands only set the dependency search path for the current shell.

```powershell
$env:PYTHONPATH = (Resolve-Path 'runtime/phase3c-deps').Path
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
.\.venv\Scripts\python.exe -B -m scripts.check_room_trial
.\.venv\Scripts\python.exe -B -m scripts.check_runtime_postgres
.\.venv\Scripts\python.exe -B -m scripts.rehearse_postgres
node scripts/check_companion.mjs
```

The PostgreSQL checks need the local PostgreSQL command-line tools on PATH, including `initdb`, `pg_ctl`, `psql`, `pg_dump` and `pg_restore`. They create disposable loopback databases, set synthetic account details and shut the server down afterwards. Both checks create their own databases. Never aim a test at a working service.

## Assess meter and forecast coverage

The authenticated analyst endpoint `GET /api/impact/trials/readiness?room=R001` examines the analyst's own room. Use the actual room code. It selects the 28 dates ending at the most recent campus midnight for which one hour has elapsed. The issue time in the response uses UTC. A nonstandard local day is excluded.

| Result | Interpretation |
| --- | --- |
| `meter_days` | All 96 power intervals came from devices and arrived by the one-hour settlement deadline. |
| `weather_days` | Each target has an archived forecast available at the issue time. At least 192 historical training intervals also match an eligible weather forecast. |
| `paired_input_days` | Meter, forecast, recent 192-slot history and previous-week coverage coincide. Historical device inputs are checked against the end of the issue window. |
| `days` | Each regular date lists missing meter intervals, late arrivals, missing forecast coverage and counts of usable training inputs. |
| `inputs_ready` | All 28 dates meet the input check. This cannot establish that a forecast was actually made ahead of time. |

The check excludes manually entered values and CSV uploads from device evidence. It uses the current configured location and the hourly archive for that location. The history check looks back up to 28 days from each issue. The weather archive must contain forecasts recorded when they were available. Later observed weather cannot fill those gaps.

For a field trial, verify room-to-meter mapping, campus timezone, sampling interval, clock accuracy, location and weather feed first. Collect warm-up history, including a full comparison week and enough comparable weekdays and weekends. Start an analyst trial only when the campus is ready. Enrollment starts at the next local midnight. Keep the separate collection and forecasting processes running through settlement. Changing the setup revision ends future trial days. Use `GET /api/impact/trials/{id}` for the original predictions, actuals, exclusions and paired scores. [Trial protocol and endpoints](PHASE_3B_LOCAL_REPORT.md).

## Institutional sign-in

OpenID Connect lets a university verify the identity of an existing analyst. The local operator still chooses which campus account is linked. The existing login form, password confirmation for sensitive actions and local logout remain in place. There is no automatic account creation, email matching, institution-wide password replacement or administrator sign-in through this integration.

The operator would need an approved registration with an exact HTTPS callback, a client ID and issuer, the institution's trusted endpoints, an approved subject-to-analyst mapping and an HTTPS app origin. The provider must support the authorization code flow with PKCE S256, a single audience and RS256 signatures. This integration currently handles one issuer. The routes are disabled in hosted-demo mode.

The file named by `WATTWISE_OIDC_CONFIG` must be a private JSON file. This non-working example uses reserved domains and fictitious IDs.

```json
{
  "issuer": "https://identity.example.org",
  "authorization_endpoint": "https://identity.example.org/authorize",
  "token_endpoint": "https://identity.example.org/token",
  "jwks_uri": "https://identity.example.org/keys",
  "client_id": "campus-wattwise-test",
  "redirect_uri": "https://console.example.org/api/auth/oidc/callback",
  "accounts": {
    "institution-assigned-subject": "0123456789abcdef0123456789abcdef"
  }
}
```

Use the issuer's stable subject and the analyst's directory reference from `POST /api/impact/memberships/identity` after confirming both identities independently. Keep any confidential-client secret in `WATTWISE_OIDC_CLIENT_SECRET` outside source control. Do not put it in the JSON example, the frontend or a report. Avoid logging redirect query strings. No credentials were provisioned here.

The entry route is `GET /api/auth/oidc/start`. After verification the callback returns to the existing root page. Changes to the approved mapping affect the next institutional session check. Removing the mapping leaves the local password account intact. Institution-wide session revocation, logout at the provider, real browser behavior through the university proxy and the university's role policy still require review before rollout.

## PostgreSQL runtime

[Version 1](../scripts/phase3_runtime_v1.sql) is a one-time installation for an empty `ww_runtime` schema by a separate migration owner. It expects a pre-existing `wattwise_app` role. A runtime login should have that role's data permissions, without ownership, superuser or schema creation permissions. The script has no embedded login details. Do not run it over the historical reporting rehearsal or an existing application schema.

The app selects the PostgreSQL adapter only when `WATTWISE_POSTGRES_DSN` is set. It requires an explicit host, database and role. A non-loopback database requires `sslmode=verify-full`. Do not combine that variable with an explicit `WATTWISE_DB` or hosted-demo mode. Connection failure does not silently redirect writes to SQLite. The session pool allows six connections per process. Readers use a consistent read-only snapshot. A transaction-level advisory lock serializes cooperating writers to preserve existing read-check-write behavior. This limits write throughput across campuses.

The [runtime check](../scripts/check_runtime_postgres.py) deliberately accepts only generated data. It verifies schema inventory, native triggers, typed values, concurrent writes, reconnection, report generation and recovery. The test transfer is specific to its synthetic fixture. It is not a general production import command. Real records may use an older schema, including missing columns or tables. A cutover needs an inventory of those records, a reviewed migration and retention policy, a maintenance window, account isolation checks, a tested restore and reconciliation of any writes after the transition. Restarting on an earlier SQLite file cannot bring new PostgreSQL writes back into that file.

## Reproduce scan measurements

See the [OCR workflow](TIMETABLE_IMPORT.md) for Windows English OCR and dependency setup. The fixture generator needs ReportLab and pdfplumber. Scoring needs the Windows OCR packages. The two commands may run in different local Python environments.

```powershell
python -m scripts.scan_benchmark runtime/scan-new --create 5832
python -m scripts.scan_benchmark runtime/scan-new
```

Use a fresh output directory for each seed. The generator refuses to overwrite existing scans. The held-out seeds were 5832, 9420, 7501 and 2791. The generated room inventory contains 400 possible room IDs. Each generated document uses six rooms. The scorer compares all fields of each normalized row, including repeated rows, against the generated schedule. See the [per-document CSV](evaluation/phase3/scan_results.csv) for the PDF hashes and totals.

For an actual evaluation, obtain previously unseen, authorized scans, a separate room inventory and a reference CSV independently transcribed by a reviewer. Run `python -m scripts.score_study reference.csv --pdf scan.pdf --rooms rooms.csv`. Report precision, recall, unparsed documents and results by layout. Keep any failed documents in the overall assessment. Existing transcriptions are excluded. Human approval remains mandatory before CSV export.
