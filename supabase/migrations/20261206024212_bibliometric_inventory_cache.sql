-- Cursor checkpoints for provider-scoped author and venue work inventories.
-- Service role only; never expose inventory history to browser credentials.
create table if not exists public.bibliometric_inventory_cache (
  cache_key text primary key,
  normalized_query text not null,
  query_hash text not null,
  response jsonb not null,
  model_version text not null,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);

create index if not exists bibliometric_inventory_cache_expiry_idx
  on public.bibliometric_inventory_cache (expires_at);

alter table public.bibliometric_inventory_cache enable row level security;
revoke all on public.bibliometric_inventory_cache from public, anon, authenticated;
grant select, insert, update on public.bibliometric_inventory_cache to service_role;
