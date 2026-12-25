-- Reproducible, service-only venue observations for the blue deployment.
create table if not exists public.venue_metric_registry (
  provider text not null,
  source_id text not null,
  issn text,
  issn_l text,
  venue_name text not null,
  reporting_year integer not null,
  subject_category text not null default '',
  metric_name text not null,
  metric_value double precision not null check (metric_value >= 0),
  source_url text not null,
  dataset_version text not null,
  dataset_hash text not null,
  retrieved_at timestamptz not null,
  rights_metadata jsonb not null default '{}'::jsonb,
  imported_at timestamptz not null default now(),
  primary key (provider, source_id, reporting_year, subject_category, metric_name)
);
create index if not exists venue_metric_registry_issn_idx
  on public.venue_metric_registry (issn_l, reporting_year, metric_name);
alter table public.venue_metric_registry enable row level security;
revoke all on public.venue_metric_registry from public, anon, authenticated;
grant select, insert, update on public.venue_metric_registry to service_role;
