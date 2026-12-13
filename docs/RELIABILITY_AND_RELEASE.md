# WattWise 3.6 · demo reliability and pilot checks

Base revision `d867597` on 13 December 2026. This report covers local checks. No production data was used and no remote load was generated.

## Public demo sign-in

The Vercel packaging step previously generated only the administrator, although the application offered two demo roles. The package now generates exactly the two fictional accounts advertised on the login screen, with separate roles and fresh password hashes. It excludes other local accounts. The seed contains the immutable demo history, so a first visit does not have to train or seed a second run.

Password login now records either the failed attempt or the session and its simulation in one transaction. When the object store explicitly rejects a conditional write due to a newer version, WattWise retries from fresh state with randomized backoff. It starts at most five attempts and stops retrying after a conflict if 25 seconds have elapsed. A rejected write never sets a session cookie. A busy store returns HTTP 503 after the retry budget. The app does not blindly resend decisions, retry ambiguous network failures or suppress unrelated application conflicts.

Local tests use SQLite snapshots and a stand-in for private Blob storage. They cover two logins racing for the same version, multiple refused writes, a busy store, retention of other changes, separate simulations, a single failed-attempt record and viewer permissions. Chrome checks used the staged role configuration with a temporary SQLite database.

## Concurrent use

A local test started 50 concurrent users with separate cookie jars. Half signed in as viewers and half as administrators. All users opened Overview, made two visits to Optimization, refreshed Overview after each visit and logged out. Administrators also advanced their own simulations once per round. The harness checks run identity, simulation clocks and remaining sessions.

| Endpoint | Requests | Median | 95th percentile |
| --- | ---: | ---: | ---: |
| Login | 50 | 2,322 ms | 4,439 ms |
| Overview | 150 | 1,430 ms | 3,826 ms |
| Optimization | 100 | 1,285 ms | 1,787 ms |
| Advance simulation | 50 | 926 ms | 1,473 ms |
| Logout | 50 | 343 ms | 814 ms |

The temporary PostgreSQL run completed 400 requests in 12.68 seconds, or 31.55 requests per second. All responses were HTTP 200, with 50 distinct runs and zero sessions after logout. This was one burst on the development machine. It used synthetic rooms, the in-process ASGI application and local PostgreSQL. It excluded network transit, cold starts, hosted Blob storage and background jobs. These timings do not establish Vercel capacity. In particular, the hosted demo still uses a shared conditional snapshot, so simultaneous writes can contend.

### Reproduce locally

Run from the project root with the application dependencies installed. PostgreSQL mode also requires the PostgreSQL command-line tools on PATH and the project's optional integration packages.

```powershell
python -m unittest tests.test_public_demo tests.test_hosted_concurrency tests.test_campus_pilot
python -m scripts.benchmark_sessions --engine sqlite --users 10 --rounds 2
python -m pip install -r scripts/requirements-integrations.txt
python -m scripts.benchmark_sessions --engine postgres --users 50 --rounds 2
```

The harness creates a disposable database. It accepts no target URL or production database. It returns a nonzero exit status for failed requests, duplicate runs, state errors or leftover sessions.

## Build and release checks

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python deployment/prepare.py
```

The deployment directory is `.vercel-deploy/wattwise-campus-console`. The preparation step checks 4,704 model predictions against the exported predictors. This creates a local package only.

For an authorized preview, use a separate disposable Blob store. Open the preview in two independent browser profiles, sign in concurrently with the advertised viewer and admin roles and verify that each reaches its dashboard. Confirm the viewer cannot change the simulation. Advance the administrator's clock, verify that the viewer's clock is unchanged, then sign out of both. Check the 16:30 case and the returning-occupant cancellation. Repeat with the expected number of judges and record errors and latency separately from the PostgreSQL figures. Use [the field guide](CAMPUS_PILOT.md) for campus validation.
