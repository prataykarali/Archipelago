-- Comprehensive Research Metadata & Provenance schema + S5 RPC update_run support.
-- Additive and idempotent; preserves all existing tables and s5_research_rpc operations.

CREATE SCHEMA IF NOT EXISTS research_intelligence;
REVOKE ALL ON SCHEMA research_intelligence FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS research_intelligence.authors (
    id text PRIMARY KEY,
    canonical_author_id text,
    full_name text NOT NULL,
    aliases jsonb NOT NULL DEFAULT '[]'::jsonb,
    orcid text,
    openalex_author_id text,
    s2_author_id text,
    dblp_author_id text,
    official_homepage text,
    google_scholar_link text,
    current_affiliation text,
    institution_ror_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
    country text,
    research_interests jsonb NOT NULL DEFAULT '[]'::jsonb,
    research_domains jsonb NOT NULL DEFAULT '[]'::jsonb,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_authors_orcid_idx ON research_intelligence.authors (orcid) WHERE orcid IS NOT NULL;
CREATE INDEX IF NOT EXISTS ri_authors_openalex_idx ON research_intelligence.authors (openalex_author_id) WHERE openalex_author_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS research_intelligence.venues (
    id text PRIMARY KEY,
    venue_name text NOT NULL,
    venue_type text,
    publisher text,
    issn text,
    eissn text,
    issn_l text,
    openalex_source_id text,
    official_homepage text,
    research_categories jsonb NOT NULL DEFAULT '[]'::jsonb,
    subject_domains jsonb NOT NULL DEFAULT '[]'::jsonb,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_venues_issn_l_idx ON research_intelligence.venues (issn_l) WHERE issn_l IS NOT NULL;
CREATE INDEX IF NOT EXISTS ri_venues_openalex_idx ON research_intelligence.venues (openalex_source_id) WHERE openalex_source_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS research_intelligence.institutions (
    id text PRIMARY KEY,
    institution_name text NOT NULL,
    ror_id text,
    openalex_institution_id text,
    official_website text,
    institution_type text,
    country text,
    research_domains jsonb NOT NULL DEFAULT '[]'::jsonb,
    publication_count integer,
    citation_count integer,
    institution_h_index integer,
    yearly_research_output jsonb NOT NULL DEFAULT '[]'::jsonb,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_institutions_ror_idx ON research_intelligence.institutions (ror_id) WHERE ror_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ri_institutions_openalex_idx ON research_intelligence.institutions (openalex_institution_id) WHERE openalex_institution_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS research_intelligence.author_affiliations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    author_id text NOT NULL REFERENCES research_intelligence.authors(id) ON DELETE CASCADE,
    institution_id text REFERENCES research_intelligence.institutions(id) ON DELETE SET NULL,
    institution_name text NOT NULL,
    ror_id text,
    country text,
    is_current boolean NOT NULL DEFAULT false,
    start_year integer,
    end_year integer,
    provider text NOT NULL,
    status text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_author_affiliations_author_idx ON research_intelligence.author_affiliations (author_id);
CREATE INDEX IF NOT EXISTS ri_author_affiliations_inst_idx ON research_intelligence.author_affiliations (institution_id) WHERE institution_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS research_intelligence.citation_edges (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    source_paper_id text NOT NULL,
    target_paper_id text NOT NULL,
    edge_direction text NOT NULL CHECK (edge_direction IN ('incoming_citation', 'outgoing_reference')),
    provider text NOT NULL,
    is_influential boolean,
    is_self_citation boolean,
    citation_context text,
    citation_intent text,
    status text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_citation_edges_run_idx ON research_intelligence.citation_edges (run_id);
CREATE INDEX IF NOT EXISTS ri_citation_edges_source_idx ON research_intelligence.citation_edges (source_paper_id);
CREATE INDEX IF NOT EXISTS ri_citation_edges_target_idx ON research_intelligence.citation_edges (target_paper_id);

CREATE TABLE IF NOT EXISTS research_intelligence.bibliometric_observations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    entity_type text NOT NULL CHECK (entity_type IN ('paper', 'author', 'venue', 'institution')),
    entity_id text NOT NULL,
    provider text NOT NULL,
    metric_name text NOT NULL,
    metric_value double precision,
    formula_version text,
    computation_timestamp timestamptz,
    publication_inventory_size integer,
    expected_inventory_size integer,
    coverage_pct double precision,
    completeness_status text,
    metric_time_window text,
    status text NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_bib_obs_run_entity_idx ON research_intelligence.bibliometric_observations (run_id, entity_type, entity_id);

CREATE TABLE IF NOT EXISTS research_intelligence.metric_history (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    entity_type text NOT NULL CHECK (entity_type IN ('paper', 'author', 'venue', 'institution')),
    entity_id text NOT NULL,
    provider text NOT NULL,
    year integer NOT NULL,
    publication_count integer,
    citation_count integer,
    status text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_metric_history_run_entity_idx ON research_intelligence.metric_history (run_id, entity_type, entity_id, year DESC);

CREATE TABLE IF NOT EXISTS research_intelligence.research_artifacts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    paper_id text NOT NULL,
    artifact_type text NOT NULL,
    artifact_url text,
    repository text,
    license text,
    availability_status text NOT NULL,
    verification_method text,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_artifacts_run_paper_idx ON research_intelligence.research_artifacts (run_id, paper_id);

CREATE TABLE IF NOT EXISTS research_intelligence.scientific_evidence (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    paper_id text NOT NULL,
    claim_category text NOT NULL,
    claim_summary text NOT NULL,
    epistemic_status text NOT NULL CHECK (epistemic_status IN ('reported_claim', 'independently_verified')),
    source_section text,
    source_page text,
    passage_id text,
    evidence_quote text,
    provider text,
    status text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_sci_evidence_run_paper_idx ON research_intelligence.scientific_evidence (run_id, paper_id);

CREATE TABLE IF NOT EXISTS research_intelligence.enrichment_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    owner_id uuid NOT NULL,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('pending', 'in_progress', 'completed', 'partial', 'failed')),
    attempts integer NOT NULL DEFAULT 0,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_enrichment_jobs_run_status_idx ON research_intelligence.enrichment_jobs (run_id, status);
CREATE INDEX IF NOT EXISTS ri_enrichment_jobs_owner_idx ON research_intelligence.enrichment_jobs (owner_id, created_at DESC);

CREATE TABLE IF NOT EXISTS research_intelligence.failed_enrichment_attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id uuid REFERENCES research_intelligence.enrichment_jobs(id) ON DELETE CASCADE,
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    provider text NOT NULL,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    error_code text NOT NULL,
    error_detail text,
    http_status integer,
    attempted_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_failed_attempts_job_idx ON research_intelligence.failed_enrichment_attempts (job_id);
CREATE INDEX IF NOT EXISTS ri_failed_attempts_run_idx ON research_intelligence.failed_enrichment_attempts (run_id);

CREATE TABLE IF NOT EXISTS research_intelligence.field_provenance (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES research_intelligence.s5_runs(id) ON DELETE CASCADE,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    field_name text NOT NULL,
    field_status text NOT NULL,
    provider text,
    endpoint text,
    retrieved_at timestamptz,
    reason text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ri_field_prov_run_entity_idx ON research_intelligence.field_provenance (run_id, entity_type, entity_id);

ALTER TABLE research_intelligence.authors ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.venues ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.institutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.author_affiliations ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.citation_edges ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.bibliometric_observations ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.metric_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.research_artifacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.scientific_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.enrichment_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.failed_enrichment_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_intelligence.field_provenance ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA research_intelligence FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.s5_research_rpc(
    p_op text,
    p_args jsonb DEFAULT '{}'::jsonb
) RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, research_intelligence, public
AS $$
DECLARE
    v_ready boolean;
    v_payload jsonb;
    v_audit jsonb;
    v_count integer;
    v_id uuid;
    v_owner_id uuid;
    v_options jsonb;
    v_last_run_id uuid;
    v_lease_started_at timestamptz;
    v_run_id uuid;
    v_error text;
    v_status text;
BEGIN
    IF coalesce(current_setting('role', true), '') IS DISTINCT FROM 'service_role'
       AND coalesce(current_setting('request.jwt.claim.role', true), '') IS DISTINCT FROM 'service_role'
       AND session_user NOT IN ('postgres', 'service_role', 'supabase_admin') THEN
        RAISE EXCEPTION 'insufficient_privilege';
    END IF;

    IF p_op = 'check_ready' THEN
        SELECT to_regclass('research_intelligence.s5_runs') IS NOT NULL
           AND to_regclass('research_intelligence.s5_monitors') IS NOT NULL
           AND to_regclass('research_intelligence.s5_monitor_history') IS NOT NULL
           AND to_regclass('research_intelligence.s5_events') IS NOT NULL
           AND to_regclass('research_intelligence.s6_library_events') IS NOT NULL
           AND EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'research_intelligence'
                 AND table_name = 's5_monitors'
                 AND column_name = 'consecutive_failures'
           )
           AND EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'research_intelligence'
                 AND table_name = 's5_monitors'
                 AND column_name = 'last_success_at'
           )
        INTO v_ready;
        RETURN jsonb_build_object('ready', coalesce(v_ready, false));

    ELSIF p_op = 'save_run' THEN
        INSERT INTO research_intelligence.s5_runs (id, owner_id, schema_version, topic, payload)
        VALUES (
            (p_args->>'id')::uuid,
            (p_args->>'owner_id')::uuid,
            p_args->>'schema_version',
            p_args->>'topic',
            p_args->'payload'
        );
        RETURN jsonb_build_object('run_id', p_args->>'id');

    ELSIF p_op = 'update_run' THEN
        UPDATE research_intelligence.s5_runs
        SET payload = p_args->'payload'
        WHERE id = (p_args->>'id')::uuid
          AND owner_id = (p_args->>'owner_id')::uuid;
        GET DIAGNOSTICS v_count = ROW_COUNT;
        RETURN jsonb_build_object('run_id', p_args->>'id', 'updated', v_count = 1);

    ELSIF p_op = 'get_run' THEN
        SELECT payload INTO v_payload
        FROM research_intelligence.s5_runs
        WHERE id = (p_args->>'id')::uuid
          AND owner_id = (p_args->>'owner_id')::uuid;
        IF NOT FOUND THEN
            RETURN jsonb_build_object('found', false);
        END IF;
        RETURN jsonb_build_object('found', true, 'payload', v_payload);

    ELSIF p_op = 'list_runs' THEN
        SELECT coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'run_id', id::text,
                    'created_at', created_at,
                    'topic', topic
                ) ORDER BY created_at DESC
            ),
            '[]'::jsonb
        ) INTO v_payload
        FROM (
            SELECT id, created_at, topic
            FROM research_intelligence.s5_runs
            WHERE owner_id = (p_args->>'owner_id')::uuid
            ORDER BY created_at DESC
            LIMIT 30
        ) sub;
        RETURN jsonb_build_object('runs', v_payload);

    ELSIF p_op = 'save_monitor' THEN
        INSERT INTO research_intelligence.s5_monitors (id, owner_id, options, cadence_hours)
        VALUES (
            (p_args->>'id')::uuid,
            (p_args->>'owner_id')::uuid,
            p_args->'options',
            (p_args->>'cadence_hours')::integer
        );
        RETURN jsonb_build_object('monitor_id', p_args->>'id');

    ELSIF p_op = 'list_monitors' THEN
        SELECT coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'id', id::text,
                    'options', options,
                    'enabled', enabled,
                    'cadence_hours', cadence_hours,
                    'next_run_at', next_run_at,
                    'last_run', last_run_id::text,
                    'last_error', last_error,
                    'last_success_at', last_success_at,
                    'consecutive_failures', consecutive_failures
                ) ORDER BY created_at DESC
            ),
            '[]'::jsonb
        ) INTO v_payload
        FROM (
            SELECT id, options, enabled, cadence_hours, next_run_at, last_run_id,
                   last_error, last_success_at, consecutive_failures, created_at
            FROM research_intelligence.s5_monitors
            WHERE owner_id = (p_args->>'owner_id')::uuid
            ORDER BY created_at DESC
            LIMIT 30
        ) sub;
        RETURN jsonb_build_object('monitors', v_payload);

    ELSIF p_op = 'set_monitor_enabled' THEN
        UPDATE research_intelligence.s5_monitors
        SET enabled = (p_args->>'enabled')::boolean,
            next_run_at = CASE WHEN (p_args->>'enabled')::boolean THEN now() ELSE NULL END,
            lease_until = NULL,
            updated_at = now()
        WHERE id = (p_args->>'id')::uuid
          AND owner_id = (p_args->>'owner_id')::uuid;
        GET DIAGNOSTICS v_count = ROW_COUNT;
        RETURN jsonb_build_object('ok', v_count = 1);

    ELSIF p_op = 'set_monitor_cadence' THEN
        UPDATE research_intelligence.s5_monitors
        SET cadence_hours = (p_args->>'cadence_hours')::integer,
            next_run_at = CASE
                WHEN enabled THEN now() + ((p_args->>'cadence_hours')::integer * interval '1 hour')
                ELSE NULL
            END,
            updated_at = now()
        WHERE id = (p_args->>'id')::uuid
          AND owner_id = (p_args->>'owner_id')::uuid;
        GET DIAGNOSTICS v_count = ROW_COUNT;
        RETURN jsonb_build_object('ok', v_count = 1);

    ELSIF p_op = 'delete_monitor' THEN
        DELETE FROM research_intelligence.s5_monitors
        WHERE id = (p_args->>'id')::uuid
          AND owner_id = (p_args->>'owner_id')::uuid;
        GET DIAGNOSTICS v_count = ROW_COUNT;
        RETURN jsonb_build_object('ok', v_count = 1);

    ELSIF p_op = 'make_monitor_due' THEN
        UPDATE research_intelligence.s5_monitors
        SET next_run_at = now()
        WHERE id = (p_args->>'id')::uuid
          AND owner_id = (p_args->>'owner_id')::uuid
          AND enabled;
        GET DIAGNOSTICS v_count = ROW_COUNT;
        RETURN jsonb_build_object('ok', v_count = 1);

    ELSIF p_op = 'claim_monitor' THEN
        UPDATE research_intelligence.s5_monitors
        SET lease_until = (p_args->>'lease_until')::timestamptz,
            lease_started_at = now()
        WHERE id = (p_args->>'id')::uuid
          AND enabled
          AND next_run_at <= GREATEST((p_args->>'now')::timestamptz, now())
          AND (lease_until IS NULL OR lease_until < (p_args->>'now')::timestamptz)
        RETURNING id, owner_id, options, last_run_id
        INTO v_id, v_owner_id, v_options, v_last_run_id;
        IF NOT FOUND THEN
            RETURN jsonb_build_object('claimed', null);
        END IF;
        RETURN jsonb_build_object(
            'claimed',
            jsonb_build_object(
                'id', v_id::text,
                'owner', v_owner_id::text,
                'options', v_options::text,
                'last_run', v_last_run_id::text
            )
        );

    ELSIF p_op = 'due_monitor_ids' THEN
        SELECT coalesce(jsonb_agg(id::text ORDER BY next_run_at), '[]'::jsonb)
        INTO v_payload
        FROM (
            SELECT id, next_run_at
            FROM research_intelligence.s5_monitors
            WHERE enabled
              AND next_run_at <= now()
              AND (lease_until IS NULL OR lease_until < now())
            ORDER BY next_run_at
            LIMIT least(coalesce((p_args->>'limit')::integer, 30), 30)
        ) sub;
        RETURN jsonb_build_object('ids', v_payload);

    ELSIF p_op = 'finish_monitor' THEN
        v_run_id := NULLIF(p_args->>'run_id', '')::uuid;
        v_error := NULLIF(p_args->>'error', '');
        v_status := CASE
            WHEN v_error IS NOT NULL THEN 'failed'
            WHEN v_run_id IS NOT NULL THEN 'updated'
            ELSE 'unchanged'
        END;
        UPDATE research_intelligence.s5_monitors
        SET last_run_id = COALESCE(v_run_id, last_run_id),
            last_error = v_error,
            consecutive_failures = CASE WHEN v_error IS NULL THEN 0 ELSE consecutive_failures + 1 END,
            last_success_at = CASE WHEN v_error IS NULL THEN now() ELSE last_success_at END,
            lease_until = NULL,
            next_run_at = CASE
                WHEN NOT enabled THEN NULL
                WHEN v_error IS NULL THEN now() + cadence_hours * interval '1 hour'
                ELSE now() + LEAST(60, 5 * power(2, LEAST(consecutive_failures, 4))) * interval '1 minute'
            END,
            updated_at = now()
        WHERE id = (p_args->>'id')::uuid
        RETURNING owner_id, lease_started_at
        INTO v_owner_id, v_lease_started_at;
        IF FOUND THEN
            INSERT INTO research_intelligence.s5_monitor_history
                (id, monitor_id, owner_id, run_id, status, error_code, started_at)
            VALUES (
                (p_args->>'history_id')::uuid,
                (p_args->>'id')::uuid,
                v_owner_id,
                v_run_id,
                v_status,
                v_error,
                coalesce(v_lease_started_at, now())
            );
        END IF;
        RETURN jsonb_build_object('ok', true);

    ELSIF p_op = 'list_history' THEN
        SELECT coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'id', id::text,
                    'run_id', run_id::text,
                    'status', status,
                    'error', error_code,
                    'finished_at', finished_at
                ) ORDER BY finished_at DESC
            ),
            '[]'::jsonb
        ) INTO v_payload
        FROM (
            SELECT h.id, h.run_id, h.status, h.error_code, h.finished_at
            FROM research_intelligence.s5_monitor_history h
            JOIN research_intelligence.s5_monitors m ON m.id = h.monitor_id
            WHERE h.monitor_id = (p_args->>'monitor_id')::uuid
              AND m.owner_id = (p_args->>'owner_id')::uuid
            ORDER BY h.finished_at DESC
            LIMIT 30
        ) sub;
        RETURN jsonb_build_object('history', v_payload);

    ELSIF p_op = 'add_event' THEN
        INSERT INTO research_intelligence.s5_events
            (id, owner_id, monitor_id, run_id, kind, subject_id, payload)
        SELECT
            (p_args->>'id')::uuid,
            (p_args->>'owner_id')::uuid,
            (p_args->>'monitor_id')::uuid,
            NULLIF(p_args->>'run_id', '')::uuid,
            p_args->>'kind',
            p_args->>'subject_id',
            p_args->'payload'
        WHERE EXISTS (
            SELECT 1 FROM research_intelligence.s5_monitors m
            WHERE m.id = (p_args->>'monitor_id')::uuid
              AND m.owner_id = (p_args->>'owner_id')::uuid
        )
        ON CONFLICT (monitor_id, kind, subject_id, run_id) DO NOTHING;
        RETURN jsonb_build_object('ok', true);

    ELSIF p_op = 'list_events' THEN
        SELECT coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'id', id::text,
                    'monitor_id', monitor_id::text,
                    'run_id', run_id::text,
                    'kind', kind,
                    'subject_id', subject_id,
                    'payload', payload,
                    'created_at', created_at
                ) ORDER BY created_at DESC
            ),
            '[]'::jsonb
        ) INTO v_payload
        FROM (
            SELECT id, monitor_id, run_id, kind, subject_id, payload, created_at
            FROM research_intelligence.s5_events
            WHERE owner_id = (p_args->>'owner_id')::uuid
            ORDER BY created_at DESC
            LIMIT 30
        ) sub;
        RETURN jsonb_build_object('events', v_payload);

    ELSIF p_op = 'record_library_event' THEN
        v_id := (p_args->>'id')::uuid;
        INSERT INTO research_intelligence.s6_library_events (
            id, idempotency_key, source_id, event_type, subject_category,
            quantity, occurred_at, recorded_by, is_demo, metadata
        )
        VALUES (
            v_id,
            p_args->>'idempotency_key',
            p_args->>'source_id',
            p_args->>'event_type',
            NULLIF(p_args->>'subject_category', ''),
            (p_args->>'quantity')::integer,
            (p_args->>'occurred_at')::timestamptz,
            (p_args->>'recorded_by')::uuid,
            coalesce((p_args->>'is_demo')::boolean, false),
            coalesce(p_args->'metadata', '{}'::jsonb)
        )
        ON CONFLICT (idempotency_key) DO NOTHING;
        GET DIAGNOSTICS v_count = ROW_COUNT;
        IF v_count = 1 THEN
            INSERT INTO research_intelligence.s6_analytics_audit_log (
                actor_id, action, source_id, event_id
            )
            VALUES (
                (p_args->>'recorded_by')::uuid,
                'record_' || (p_args->>'event_type'),
                p_args->>'source_id',
                v_id
            );
        END IF;
        RETURN jsonb_build_object(
            'inserted', v_count = 1,
            'deduplicated', v_count = 0,
            'event_id', v_id::text
        );

    ELSIF p_op = 'list_library_events' THEN
        SELECT coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'id', id::text,
                    'idempotency_key', idempotency_key,
                    'source_id', source_id,
                    'event_type', event_type,
                    'subject_category', subject_category,
                    'quantity', quantity,
                    'occurred_at', occurred_at,
                    'is_demo', is_demo,
                    'created_at', created_at
                ) ORDER BY occurred_at DESC
            ),
            '[]'::jsonb
        ) INTO v_payload
        FROM (
            SELECT id, idempotency_key, source_id, event_type, subject_category,
                   quantity, occurred_at, is_demo, created_at
            FROM research_intelligence.s6_library_events
            WHERE is_demo = coalesce((p_args->>'is_demo')::boolean, false)
              AND (
                  NULLIF(p_args->>'source_id', '') IS NULL
                  OR source_id = (p_args->>'source_id')
              )
              AND (
                  NULLIF(p_args->>'from_ts', '') IS NULL
                  OR occurred_at >= (p_args->>'from_ts')::timestamptz
              )
              AND (
                  NULLIF(p_args->>'to_ts', '') IS NULL
                  OR occurred_at <= (p_args->>'to_ts')::timestamptz
              )
            ORDER BY occurred_at DESC
            LIMIT 500
        ) sub;

        SELECT coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'id', id::text,
                    'action', action,
                    'source_id', source_id,
                    'event_id', event_id::text,
                    'created_at', created_at
                ) ORDER BY created_at DESC
            ),
            '[]'::jsonb
        ) INTO v_audit
        FROM (
            SELECT id, action, source_id, event_id, created_at
            FROM research_intelligence.s6_analytics_audit_log
            ORDER BY created_at DESC
            LIMIT 50
        ) aud;

        RETURN jsonb_build_object('events', v_payload, 'audit', v_audit);

    ELSIF p_op = 'delete_user_data' THEN
        v_owner_id := (p_args->>'owner_id')::uuid;
        DELETE FROM research_intelligence.enrichment_jobs WHERE owner_id = v_owner_id;
        DELETE FROM research_intelligence.s5_events WHERE owner_id = v_owner_id;
        DELETE FROM research_intelligence.s5_monitor_history WHERE owner_id = v_owner_id;
        DELETE FROM research_intelligence.s5_monitors WHERE owner_id = v_owner_id;
        DELETE FROM research_intelligence.s5_runs WHERE owner_id = v_owner_id;
        DELETE FROM research_intelligence.tracked_topics WHERE user_id = v_owner_id::text;
        RETURN jsonb_build_object('ok', true);

    ELSE
        RAISE EXCEPTION 'unsupported_s5_op';
    END IF;
END;
$$;

REVOKE ALL ON FUNCTION public.s5_research_rpc(text, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.s5_research_rpc(text, jsonb) TO service_role;
