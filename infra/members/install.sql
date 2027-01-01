-- Run once as database owner. The two service passwords come from psql variables.
\set ON_ERROR_STOP 1
BEGIN;
CREATE ROLE bob_access LOGIN PASSWORD :'api_pass' CONNECTION LIMIT 14;
CREATE ROLE bob_manager LOGIN PASSWORD :'manager_pass' CONNECTION LIMIT 4;
CREATE SCHEMA bob;
REVOKE ALL ON SCHEMA bob FROM PUBLIC;
GRANT USAGE ON SCHEMA bob TO bob_manager, bob_access;
CREATE TABLE bob.accounts (
  id text PRIMARY KEY CHECK(id ~ '^[0-9a-f]{32}$'),
  email text UNIQUE NOT NULL, name text NOT NULL,
  password text, disabled boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(), last_login timestamptz,
  token text UNIQUE, expires timestamptz, token_kind text CHECK(token_kind IN ('invite','reset')),
  design text NOT NULL DEFAULT 'studio' CHECK(design IN ('studio','product','journal','classic'))
);
CREATE TABLE bob.sessions (
  digest text PRIMARY KEY, member text NOT NULL REFERENCES bob.accounts(id) ON DELETE CASCADE,
  created_at timestamptz DEFAULT now(), last_seen timestamptz DEFAULT now(), expires timestamptz NOT NULL
);
CREATE INDEX ON bob.sessions(member);
CREATE TABLE bob.requests (key text PRIMARY KEY, hits integer NOT NULL, expires timestamptz NOT NULL);
CREATE TABLE bob.events (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  happened timestamptz DEFAULT now(), member text NOT NULL, action text NOT NULL);
GRANT SELECT, INSERT, UPDATE, DELETE ON bob.accounts,bob.sessions TO bob_manager;
GRANT SELECT, UPDATE(password, name, last_login, token, expires, token_kind, design) ON bob.accounts TO bob_access;
GRANT SELECT,INSERT,UPDATE,DELETE ON bob.sessions,bob.requests TO bob_access;
GRANT INSERT ON bob.events TO bob_manager,bob_access;
GRANT SELECT ON bob.events TO bob_manager;

-- BEGIN web push
CREATE TABLE IF NOT EXISTS bob.push_devices (
  id text PRIMARY KEY, member text NOT NULL REFERENCES bob.accounts(id) ON DELETE CASCADE,
  subscription jsonb NOT NULL, label text NOT NULL, session_digest text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(), tested_at timestamptz
);
CREATE INDEX IF NOT EXISTS push_devices_member ON bob.push_devices(member);
REVOKE ALL ON bob.push_devices FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON bob.push_devices TO bob_access;
GRANT DELETE, SELECT(member) ON bob.push_devices TO bob_manager;
-- END web push

-- Fundamentals manually corrected in the editor belong only to the current account.
CREATE FUNCTION bob.personal_fundamental() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,pg_temp AS $$
BEGIN
  EXECUTE format('DELETE FROM %I.own_fundamentals WHERE id=$1',TG_TABLE_SCHEMA) USING NEW.id;
  EXECUTE format('INSERT INTO %I.own_fundamentals SELECT ($1).*',TG_TABLE_SCHEMA) USING NEW;
  RETURN NEW;
END $$;

-- These functions accept no schema names, SQL fragments or caller-provided table names.
CREATE FUNCTION bob.provision(uid text, secret text) RETURNS void LANGUAGE plpgsql
SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
  ns text := 'bob_u_' || uid;
  t text; fk record;
  private_tables text[] := ARRAY['instruments','positions','transactions','cash_flows','imports','isin_mappings',
    'sell_manual_inputs','sell_recommendation_state','sell_ranking_snapshots','tranche_log','sell_post_mortem_notes',
    'trade_journal_entries','journal_context_versions','trade_journal_note_revisions','app_settings','jobs',
    'portfolio_price_archive','stock_assessment_history','market_assessment_history','refresh_work_items'];
BEGIN
  IF uid IS NULL OR uid !~ '^[0-9a-f]{32}$' OR secret IS NULL OR secret !~ '^[0-9a-f]{64}$'
     OR NOT EXISTS (SELECT 1 FROM bob.accounts WHERE id=uid AND password IS NULL) THEN
    RAISE EXCEPTION 'Invalid member';
  END IF;
  EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L CONNECTION LIMIT 12', ns,secret);
  EXECUTE format('ALTER ROLE %I SET search_path=%I',ns,ns);
  EXECUTE format('ALTER ROLE %I SET statement_timeout=%L',ns,'90s');
  EXECUTE format('CREATE SCHEMA %I',ns);
  EXECUTE format('GRANT USAGE ON SCHEMA %I TO %I',ns,ns);
  FOREACH t IN ARRAY private_tables LOOP
    EXECUTE format('CREATE TABLE %I.%I (LIKE public.%I INCLUDING ALL)',ns,t,t);
    EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON %I.%I TO %I',ns,t,ns);
  END LOOP;
  FOR fk IN SELECT c.conname, r.relname, pg_get_constraintdef(c.oid) def
    FROM pg_constraint c JOIN pg_class r ON c.conrelid=r.oid
    WHERE c.contype='f' AND r.relnamespace='public'::regnamespace AND r.relname=ANY(private_tables)
  LOOP
    EXECUTE format('ALTER TABLE %I.%I ADD CONSTRAINT %I %s',ns,fk.relname,fk.conname,
      replace(fk.def,'REFERENCES public.',format('REFERENCES %I.',ns)));
  END LOOP;
  -- Only public market series. Never expose the owner's portfolio, workspace, settings or jobs.
  FOREACH t IN ARRAY ARRAY['universes','universe_members','universe_symbol_mappings',
     'market_snapshots','breadth_daily','rs_ratings','earnings_events',
     'institutional_13f_trends',
     'sec13f_cusip_mappings','industry_groups','industry_group_rules','industry_group_memberships',
     'industry_group_rs_snapshots','alembic_version'] LOOP
    EXECUTE format('CREATE VIEW %I.%I AS SELECT * FROM public.%I',ns,t,t);
    EXECUTE format('GRANT SELECT ON %I.%I TO %I',ns,t,ns);
  END LOOP;
  -- Private calculation results and supplementary quotes. Shared sources stay read-only.
  FOREACH t IN ARRAY ARRAY['price_bars','stock_assessment_snapshots','daily_stock_opportunities'] LOOP
    EXECUTE format('CREATE TABLE %I.own_%s (LIKE public.%I INCLUDING ALL)',ns,t,t);
    EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON %I.own_%s TO %I',ns,t,ns);
  END LOOP;
  EXECUTE format('CREATE VIEW %1$I.price_bars AS SELECT * FROM public.price_bars
    UNION ALL SELECT * FROM %1$I.own_price_bars o WHERE NOT EXISTS (SELECT 1 FROM public.price_bars p
    WHERE p.instrument_id=o.instrument_id AND p.date=o.date AND p.source=o.source)',ns);
  EXECUTE format('GRANT SELECT ON %1$I.price_bars TO %1$I',ns);
  EXECUTE format('CREATE TABLE %I.own_fundamentals (LIKE public.fundamental_snapshots INCLUDING ALL)',ns);
  EXECUTE format('GRANT SELECT,INSERT,DELETE ON %I.own_fundamentals TO %I',ns,ns);
  EXECUTE format('CREATE VIEW %1$I.fundamental_snapshots AS SELECT * FROM %1$I.own_fundamentals
     UNION ALL SELECT * FROM public.fundamental_snapshots f
     WHERE NOT EXISTS (SELECT 1 FROM %1$I.own_fundamentals o WHERE o.id=f.id)',ns);
  EXECUTE format('CREATE TRIGGER store_private INSTEAD OF INSERT OR UPDATE ON %I.fundamental_snapshots
    FOR EACH ROW EXECUTE FUNCTION bob.personal_fundamental()',ns);
  EXECUTE format('GRANT SELECT,INSERT,UPDATE ON %I.fundamental_snapshots TO %I',ns,ns);
  EXECUTE format('CREATE VIEW %I.market_instruments AS SELECT * FROM public.instruments i
      WHERE EXISTS (SELECT 1 FROM public.universe_members m WHERE m.instrument_id=i.id)
      OR EXISTS (SELECT 1 FROM public.price_bars p WHERE p.instrument_id=i.id)',ns);
  EXECUTE format('GRANT SELECT ON %I.market_instruments TO %I',ns,ns);
  EXECUTE format('INSERT INTO %I.instruments SELECT * FROM %I.market_instruments',ns,ns);
-- BEGIN account projections
  -- Publish only the validated central source, never the owner's settings row.
  EXECUTE format('CREATE OR REPLACE VIEW %I.market_rs_config AS
    SELECT CASE WHEN (SELECT value_json->>''rs_rating_source'' FROM public.app_settings
                       WHERE key = ''runtime'') = ''csv_latest''
                THEN ''csv_latest'' ELSE ''computed'' END AS source',ns);
  EXECUTE format('GRANT SELECT ON %1$I.market_rs_config TO %1$I',ns);
  EXECUTE format('CREATE OR REPLACE VIEW %1$I.stock_assessment_snapshots AS
    SELECT * FROM %1$I.own_stock_assessment_snapshots',ns);
  EXECUTE format('CREATE OR REPLACE VIEW %1$I.daily_stock_opportunities AS
    SELECT * FROM %1$I.own_daily_stock_opportunities',ns);
  EXECUTE format('CREATE OR REPLACE VIEW %I.market_scans AS
    SELECT key,value_json::jsonb - ''source_job_id'' AS value_json FROM public.app_settings
    WHERE key = ''chart_analysis_scan_v1''',ns);
  -- Only a change signal. No owner scores, symbols, weights or job identifiers.
  EXECUTE format('CREATE OR REPLACE VIEW %I.market_ranking_revision AS
    SELECT max(generated_at) AS changed_at FROM public.stock_assessment_snapshots',ns);
  EXECUTE format('GRANT SELECT ON %1$I.stock_assessment_snapshots,%1$I.daily_stock_opportunities,
    %1$I.market_scans,%1$I.market_ranking_revision TO %1$I',ns,ns);
-- END account projections
END $$;
CREATE FUNCTION bob.purge(uid text) RETURNS void LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ns text := 'bob_u_' || uid;
BEGIN
  IF uid IS NULL OR uid !~ '^[0-9a-f]{32}$' OR NOT EXISTS
    (SELECT 1 FROM bob.accounts WHERE id=uid AND (disabled OR password IS NULL)) THEN
     RAISE EXCEPTION 'Disable member first';
  END IF;
  EXECUTE format('DROP SCHEMA %I CASCADE',ns);
  EXECUTE format('DROP ROLE %I',ns);
  DELETE FROM bob.accounts WHERE id=uid;
END $$;
REVOKE ALL ON FUNCTION bob.provision(text,text), bob.purge(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION bob.provision(text,text), bob.purge(text) TO bob_manager;
COMMIT;
