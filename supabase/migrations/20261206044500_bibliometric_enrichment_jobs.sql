-- Service-only durable work queue for blue bibliometric inventory enrichment.
create table if not exists public.bibliometric_enrichment_jobs (
  job_key text primary key,
  run_id uuid not null,
  owner_id uuid not null,
  status text not null default 'PENDING'
    check (status in ('PENDING', 'RUNNING', 'COMPLETE', 'FAILED')),
  attempts integer not null default 0,
  next_attempt_at timestamptz not null default now(),
  lease_until timestamptz,
  last_error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists bibliometric_jobs_due_idx
  on public.bibliometric_enrichment_jobs (next_attempt_at, created_at)
  where status in ('PENDING', 'RUNNING');
alter table public.bibliometric_enrichment_jobs enable row level security;
revoke all on public.bibliometric_enrichment_jobs from public, anon, authenticated;
grant select, insert, update on public.bibliometric_enrichment_jobs to service_role;

create or replace function public.claim_bibliometric_enrichment_job()
returns table (job_key text, run_id uuid, owner_id uuid, attempts integer)
language sql security definer set search_path = public
as $$
  update public.bibliometric_enrichment_jobs j
  set status = 'RUNNING', attempts = j.attempts + 1,
      lease_until = now() + interval '5 minutes', updated_at = now()
  where j.job_key = (
    select q.job_key from public.bibliometric_enrichment_jobs q
    where (q.status = 'PENDING' and q.next_attempt_at <= now())
       or (q.status = 'RUNNING' and q.lease_until < now())
    order by q.next_attempt_at, q.created_at
    for update skip locked limit 1
  )
  returning j.job_key, j.run_id, j.owner_id, j.attempts;
$$;
revoke all on function public.claim_bibliometric_enrichment_job() from public, anon, authenticated;
grant execute on function public.claim_bibliometric_enrichment_job() to service_role;
