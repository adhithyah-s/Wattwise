-- One-time installation by a migration owner into an empty schema.
-- The non-owner role wattwise_app must already exist. No login details here.
BEGIN;
CREATE SCHEMA ww_runtime;
SET LOCAL search_path = ww_runtime, pg_catalog, pg_temp;
REVOKE ALL ON SCHEMA ww_runtime FROM PUBLIC;

CREATE TABLE runs (
 id TEXT PRIMARY KEY, clock TEXT NOT NULL, rowid bigint GENERATED ALWAYS AS IDENTITY
);

CREATE TABLE demo_seed (
 id BIGINT PRIMARY KEY CHECK(id=1), run TEXT UNIQUE NOT NULL
);

CREATE TABLE demo_sessions (
 token TEXT PRIMARY KEY, run TEXT UNIQUE NOT NULL, touched TEXT NOT NULL
);

CREATE TABLE readings (
 run TEXT, room TEXT, time TEXT, kw DOUBLE PRECISION, occupants BIGINT, temperature DOUBLE PRECISION, quality TEXT,
 PRIMARY KEY(run,room,time)
);

CREATE TABLE demo_history (
 run TEXT PRIMARY KEY, seed TEXT NOT NULL, through_time TEXT NOT NULL
);

CREATE VIEW simulation_readings AS
 SELECT run,room,time,kw,occupants,temperature,quality FROM readings
 UNION ALL
 SELECT d.run,r.room,r.time,r.kw,r.occupants,r.temperature,r.quality
 FROM demo_history d JOIN readings r ON r.run=d.seed AND r.time<=d.through_time;

CREATE TABLE overrides (
 run TEXT, room TEXT, occupants BIGINT, PRIMARY KEY(run,room)
);

CREATE TABLE switches (
 run TEXT, room TEXT, equipment TEXT, until_time TEXT, PRIMARY KEY(run,room,equipment)
);

CREATE TABLE recommendations (
 id TEXT PRIMARY KEY, run TEXT, room TEXT, issued TEXT, expiry TEXT, horizon TEXT,
 equipment TEXT, evidence TEXT, plans TEXT, status TEXT
);

CREATE TABLE events (
 recommendation TEXT PRIMARY KEY, run TEXT, time TEXT, actor TEXT, decision TEXT, outcome TEXT, reason TEXT, rowid bigint GENERATED ALWAYS AS IDENTITY
);

CREATE TABLE deferred_actions (
 recommendation TEXT PRIMARY KEY, approved_at TEXT NOT NULL, execute_at TEXT NOT NULL, actor TEXT NOT NULL
);

CREATE TABLE savings (
 run TEXT, recommendation TEXT, time TEXT, reference_kwh DOUBLE PRECISION, actual_kwh DOUBLE PRECISION,
 PRIMARY KEY(run,recommendation,time)
);

CREATE TABLE sessions (
 token TEXT PRIMARY KEY, campus_id TEXT, csrf TEXT, issued TEXT, last_seen TEXT, expires TEXT
);

CREATE TABLE campus_rates (
 owner TEXT NOT NULL, revision BIGINT NOT NULL, recorded TEXT NOT NULL,
 periods TEXT NOT NULL, PRIMARY KEY(owner,revision)
);

CREATE TABLE measurements (
 room TEXT, interval_end TEXT, kw DOUBLE PRECISION, occupants BIGINT, temperature_c DOUBLE PRECISION, source TEXT, received TEXT,
 PRIMARY KEY(room, interval_end)
);

CREATE TABLE quarantine (
 received TEXT, source TEXT, row_index BIGINT, room TEXT, raw TEXT, reason TEXT, rowid bigint GENERATED ALWAYS AS IDENTITY
);

CREATE TABLE login_attempts (
 campus_id TEXT, client TEXT, time DOUBLE PRECISION
);

CREATE INDEX login_attempts_id ON login_attempts(campus_id, time);

CREATE TABLE forecasts (
 run TEXT, issue TEXT, series TEXT NOT NULL, PRIMARY KEY(run,issue)
);

CREATE TABLE campus_devices (owner TEXT,room TEXT,digest TEXT UNIQUE,
       PRIMARY KEY(owner,room));

CREATE TABLE campus_samples (owner TEXT,room TEXT,stamp TEXT,
       kw DOUBLE PRECISION,occupants BIGINT,kw_received TEXT,occupants_received TEXT,PRIMARY KEY(owner,room,stamp));

CREATE TABLE campus_manual (owner TEXT,room TEXT,stamp TEXT,
       kw DOUBLE PRECISION,occupants BIGINT,entered TEXT,PRIMARY KEY(owner,room,stamp));

CREATE TABLE campus_weather (location TEXT PRIMARY KEY,checked TEXT,
       payload TEXT,failed BIGINT);

CREATE TABLE campus_actions (id TEXT PRIMARY KEY, owner TEXT NOT NULL, room TEXT NOT NULL,
    decided TEXT NOT NULL, decision TEXT NOT NULL, equipment TEXT NOT NULL, kw_before DOUBLE PRECISION NOT NULL, idle_kw DOUBLE PRECISION NOT NULL,
    until TEXT NOT NULL, note TEXT, interval_end TEXT);

CREATE TABLE analyst_accounts (
    campus_id TEXT PRIMARY KEY, name TEXT NOT NULL, password_hash TEXT NOT NULL,
    campus TEXT NOT NULL, setup TEXT NOT NULL, revision BIGINT NOT NULL DEFAULT 1
);

CREATE TABLE analyst_directory (
        account TEXT PRIMARY KEY, public_id TEXT UNIQUE NOT NULL);

CREATE TABLE campus_memberships (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, viewer TEXT NOT NULL, created TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('summary','report')), CHECK(owner<>viewer), UNIQUE(owner,viewer));

CREATE INDEX viewer_campuses ON campus_memberships(viewer);

CREATE TABLE room_trials (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, room TEXT NOT NULL, revision BIGINT NOT NULL,
        enrolled TEXT NOT NULL, rules TEXT NOT NULL);

CREATE INDEX trial_owner ON room_trials(owner,enrolled);

CREATE TABLE trial_days (
        trial TEXT NOT NULL, issue TEXT NOT NULL, state TEXT NOT NULL, due TEXT,
        captured TEXT, predictions TEXT, actual TEXT, reason TEXT, PRIMARY KEY(trial,issue));

CREATE INDEX trial_due ON trial_days(due) WHERE due IS NOT NULL;

CREATE TABLE report_copies (
        token TEXT NOT NULL, run TEXT NOT NULL, snapshot TEXT NOT NULL, created DOUBLE PRECISION NOT NULL,
        expires DOUBLE PRECISION NOT NULL, reuse TEXT, payload BYTEA NOT NULL, PRIMARY KEY(token,run,snapshot));

CREATE INDEX report_reuse ON report_copies(token,reuse,created);

CREATE INDEX report_expiry ON report_copies(expires);

CREATE TABLE report_changes (
        owner TEXT PRIMARY KEY, generation BIGINT NOT NULL);

CREATE TABLE forecast_jobs (
        owner TEXT PRIMARY KEY, id TEXT UNIQUE NOT NULL, revision BIGINT NOT NULL,
        generation BIGINT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL,
        queued DOUBLE PRECISION NOT NULL, lease DOUBLE PRECISION, attempts BIGINT NOT NULL DEFAULT 0, result TEXT);

CREATE TABLE account_recovery (campus_id TEXT PRIMARY KEY, code_hash TEXT NOT NULL);

CREATE TABLE session_confirmed (token TEXT PRIMARY KEY, until TEXT NOT NULL);

CREATE TABLE forecast_archive (
    location_digest TEXT, retrieved TEXT, provider TEXT, unit TEXT, quality TEXT, hours TEXT,
    PRIMARY KEY(location_digest,retrieved));

CREATE TABLE oidc_requests (
    state_digest TEXT PRIMARY KEY, browser_digest TEXT NOT NULL,
    verifier TEXT NOT NULL, nonce TEXT NOT NULL, config_digest TEXT NOT NULL,
    expires DOUBLE PRECISION NOT NULL
);
CREATE INDEX oidc_expiry ON oidc_requests(expires);
CREATE TABLE oidc_sessions (
    token TEXT PRIMARY KEY REFERENCES sessions(token) ON DELETE CASCADE,
    binding TEXT NOT NULL
);
CREATE INDEX session_account ON sessions(campus_id);
CREATE INDEX login_attempts_client ON login_attempts(client,time);
CREATE INDEX events_history ON events(run,time DESC,rowid DESC);
CREATE INDEX runs_recent ON runs(rowid DESC);
CREATE INDEX quarantine_recent ON quarantine(rowid DESC);
CREATE INDEX sample_timeline ON campus_samples(owner,stamp);
CREATE INDEX manual_timeline ON campus_manual(owner,stamp);
CREATE INDEX archive_age ON forecast_archive(retrieved);
CREATE INDEX savings_by_recommendation ON savings(recommendation,time);
CREATE INDEX recommendations_by_run ON recommendations(run,status);
CREATE UNIQUE INDEX campus_decision ON campus_actions(owner,room,interval_end);
CREATE INDEX jobs_waiting ON forecast_jobs(queued) WHERE status IN ('queued','running');

CREATE FUNCTION track_generation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE account text;
BEGIN
    account := CASE WHEN TG_OP='DELETE' THEN OLD.owner ELSE NEW.owner END;
    INSERT INTO ww_runtime.report_changes AS rc VALUES (account,1)
        ON CONFLICT(owner) DO UPDATE SET generation=rc.generation+1;
    RETURN NULL;
END $$;
CREATE TRIGGER track_campus_samples AFTER INSERT OR UPDATE OR DELETE ON campus_samples
    FOR EACH ROW EXECUTE FUNCTION track_generation();
CREATE TRIGGER track_campus_manual AFTER INSERT OR UPDATE OR DELETE ON campus_manual
    FOR EACH ROW EXECUTE FUNCTION track_generation();
CREATE TRIGGER track_campus_rates AFTER INSERT OR UPDATE OR DELETE ON campus_rates
    FOR EACH ROW EXECUTE FUNCTION track_generation();
CREATE TRIGGER track_campus_actions AFTER INSERT OR UPDATE OR DELETE ON campus_actions
    FOR EACH ROW EXECUTE FUNCTION track_generation();

CREATE FUNCTION account_cleanup() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='DELETE' THEN
        DELETE FROM ww_runtime.trial_days WHERE trial IN
            (SELECT id FROM ww_runtime.room_trials WHERE owner=OLD.campus_id);
        DELETE FROM ww_runtime.room_trials WHERE owner=OLD.campus_id;
        DELETE FROM ww_runtime.campus_memberships WHERE owner=OLD.campus_id OR viewer=OLD.campus_id;
        DELETE FROM ww_runtime.analyst_directory WHERE account=OLD.campus_id;
        DELETE FROM ww_runtime.report_changes WHERE owner=OLD.campus_id;
        DELETE FROM ww_runtime.forecast_jobs WHERE owner=OLD.campus_id;
    ELSIF OLD.revision<>NEW.revision THEN
        UPDATE ww_runtime.trial_days SET state='excluded',due=NULL,reason='setup_changed'
        WHERE trial IN (SELECT id FROM ww_runtime.room_trials WHERE owner=NEW.campus_id) AND due IS NOT NULL;
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER track_account AFTER UPDATE OF revision OR DELETE ON analyst_accounts
    FOR EACH ROW EXECUTE FUNCTION account_cleanup();

CREATE FUNCTION report_cleanup() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME='sessions' THEN
        DELETE FROM ww_runtime.report_copies WHERE token=OLD.token;
        DELETE FROM ww_runtime.session_confirmed WHERE token=OLD.token;
    ELSE
        DELETE FROM ww_runtime.report_copies WHERE token=OLD.token AND run=OLD.run;
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER clear_reports AFTER DELETE ON sessions FOR EACH ROW EXECUTE FUNCTION report_cleanup();
CREATE TRIGGER clear_run_reports AFTER DELETE ON demo_sessions FOR EACH ROW EXECUTE FUNCTION report_cleanup();

-- v3.6: the real meter's ingested readings (same columns as SQLite).
CREATE TABLE real_readings (meter TEXT, interval_end TEXT, kw DOUBLE PRECISION, source TEXT, received TEXT,
 PRIMARY KEY(meter, interval_end));

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA ww_runtime FROM PUBLIC;
GRANT USAGE ON SCHEMA ww_runtime TO wattwise_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ww_runtime TO wattwise_app;
REVOKE INSERT, UPDATE, DELETE ON simulation_readings FROM wattwise_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ww_runtime TO wattwise_app;
CREATE TABLE schema_version (version INTEGER PRIMARY KEY);
INSERT INTO schema_version VALUES (1);
GRANT SELECT ON schema_version TO wattwise_app;
COMMIT;
