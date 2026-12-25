-- Daily per-provider request budget guard and job cancellation support for Archipelago Blue.
create table if not exists public.bibliometric_provider_budgets (
  budget_date date not null default (now() at time zone 'utc')::date,
  provider text not null,
  requests_used integer not null default 0 check (requests_used >= 0),
  daily_limit integer not null check (daily_limit >= 0),
  updated_at timestamptz not null default now(),
  primary key (budget_date, provider)
);

alter table public.bibliometric_provider_budgets enable row level security;
revoke all on public.bibliometric_provider_budgets from public, anon, authenticated;
grant select, insert, update on public.bibliometric_provider_budgets to service_role;

create or replace function public.reserve_bibliometric_budget(
  p_provider text,
  p_cost integer default 1,
  p_limit integer default 2000
)
returns table (allowed boolean, requests_used integer, daily_limit integer)
language plpgsql security definer set search_path = public
as $$
declare
  v_today date := (now() at time zone 'utc')::date;
  v_used integer;
begin
  insert into public.bibliometric_provider_budgets (budget_date, provider, requests_used, daily_limit)
  values (v_today, p_provider, 0, greatest(p_limit, 0))
  on conflict (budget_date, provider) do update
    set daily_limit = greatest(excluded.daily_limit, 0);

  update public.bibliometric_provider_budgets
  set requests_used = public.bibliometric_provider_budgets.requests_used + greatest(p_cost, 1),
      updated_at = now()
  where budget_date = v_today
    and provider = p_provider
    and public.bibliometric_provider_budgets.requests_used + greatest(p_cost, 1) <= greatest(p_limit, 0)
  returning public.bibliometric_provider_budgets.requests_used into v_used;

  if found then
    return query select true, v_used, greatest(p_limit, 0);
  else
    select b.requests_used into v_used
    from public.bibliometric_provider_budgets b
    where b.budget_date = v_today and b.provider = p_provider;
    return query select false, coalesce(v_used, 0), greatest(p_limit, 0);
  end if;
end;
$$;

revoke all on function public.reserve_bibliometric_budget(text, integer, integer) from public, anon, authenticated;
grant execute on function public.reserve_bibliometric_budget(text, integer, integer) to service_role;

-- Allow user-initiated job cancellation without breaking existing statuses.
alter table public.bibliometric_enrichment_jobs
  drop constraint if exists bibliometric_enrichment_jobs_status_check;
alter table public.bibliometric_enrichment_jobs
  add constraint bibliometric_enrichment_jobs_status_check
  check (status in ('PENDING', 'RUNNING', 'COMPLETE', 'FAILED', 'CANCELLED'));
