-- Disposable migration rehearsal. This schema never replaces the operational store.
CREATE SCHEMA IF NOT EXISTS wattwise;
CREATE TABLE IF NOT EXISTS wattwise.campuses (
    campus text PRIMARY KEY,
    name text NOT NULL,
    zone text NOT NULL,
    source_revision bigint NOT NULL CHECK (source_revision > 0)
);
CREATE TABLE IF NOT EXISTS wattwise.rooms (
    campus text REFERENCES wattwise.campuses(campus),
    room text NOT NULL,
    name text NOT NULL,
    capacity integer NOT NULL CHECK (capacity > 0),
    PRIMARY KEY (campus, room)
);
CREATE TABLE IF NOT EXISTS wattwise.intervals (
    campus text NOT NULL,
    room text NOT NULL,
    interval_end timestamptz NOT NULL,
    kw numeric CHECK (kw >= 0 AND kw < 'Infinity'::numeric),
    occupants integer CHECK (occupants >= 0),
    source text NOT NULL,
    PRIMARY KEY (campus, room, interval_end),
    FOREIGN KEY (campus, room) REFERENCES wattwise.rooms(campus, room),
    CHECK (kw IS NOT NULL OR occupants IS NOT NULL),
    CHECK (kw IS NULL OR mod(extract(epoch from interval_end),900)=0)
);
CREATE INDEX IF NOT EXISTS intervals_campus_time ON wattwise.intervals(campus, interval_end);
CREATE TABLE IF NOT EXISTS wattwise.rate_periods (
    campus text REFERENCES wattwise.campuses(campus),
    effective timestamptz NOT NULL,
    tariff numeric CHECK (tariff BETWEEN 0 AND 10000),
    emissions numeric CHECK (emissions BETWEEN 0 AND 100),
    PRIMARY KEY (campus, effective)
);
CREATE TABLE IF NOT EXISTS wattwise.decisions (
    campus text NOT NULL,
    action_id text NOT NULL,
    room text NOT NULL,
    decided timestamptz NOT NULL,
    decision text NOT NULL CHECK (decision IN ('switched_off', 'dismissed')),
    interval_end timestamptz,
    kw_before numeric NOT NULL CHECK (kw_before >= 0),
    measure_until timestamptz NOT NULL,
    PRIMARY KEY(campus, action_id),
    UNIQUE(campus, room, interval_end),
    FOREIGN KEY(campus, room) REFERENCES wattwise.rooms(campus, room)
);

-- The test role has read access to rows selected by a transaction-local campus.
-- Only a trusted application may set this value. No user connection is exposed.
DO $$
DECLARE relation_name text;
BEGIN
    FOREACH relation_name IN ARRAY ARRAY['campuses','rooms','intervals','rate_periods','decisions'] LOOP
        EXECUTE format('ALTER TABLE wattwise.%I ENABLE ROW LEVEL SECURITY',relation_name);
        EXECUTE format('ALTER TABLE wattwise.%I FORCE ROW LEVEL SECURITY',relation_name);
        IF NOT EXISTS (SELECT FROM pg_policies WHERE schemaname='wattwise'
                       AND tablename=relation_name AND policyname='campus_read') THEN
            EXECUTE format('CREATE POLICY campus_read ON wattwise.%I FOR SELECT
                            USING (campus = current_setting(''wattwise.campus'',true))',relation_name);
        END IF;
    END LOOP;
END $$;
