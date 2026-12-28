create table if not exists nynsa.platform_admin_positions (
  position text primary key,
  dashboard_key text not null unique,
  revenue_share_bps integer not null check (revenue_share_bps between 0 and 10000),
  display_order smallint not null unique
);

insert into nynsa.platform_admin_positions (
  position, dashboard_key, revenue_share_bps, display_order
) values
  ('CEO', 'ceo', 2375, 1),
  ('CTO', 'cto', 2375, 2),
  ('COO', 'coo', 2375, 3),
  ('CFO', 'cfo', 2375, 4),
  ('Head of Marketing & Communications', 'marketing', 300, 5)
on conflict (position) do update
set dashboard_key = excluded.dashboard_key,
    revenue_share_bps = excluded.revenue_share_bps,
    display_order = excluded.display_order;

alter table nynsa.platform_admin_positions enable row level security;
revoke all on nynsa.platform_admin_positions from public, anon, authenticated;
grant select on nynsa.platform_admin_positions to service_role;

do $$
begin
  if exists (
    select 1
    from nynsa.platform_admins
    where position is null
       or position not in (
         'CEO',
         'CTO',
         'COO',
         'CFO',
         'Head of Marketing & Communications'
       )
  ) then
    raise exception 'Existing platform administrator position is not a supported seat';
  end if;
end;
$$;

alter table nynsa.platform_admins
  alter column position set not null;

do $$
begin
  if not exists (
    select 1
    from pg_catalog.pg_constraint
    where conname = 'platform_admins_position_fk'
      and conrelid = 'nynsa.platform_admins'::pg_catalog.regclass
  ) then
    alter table nynsa.platform_admins
      add constraint platform_admins_position_fk
      foreign key (position)
      references nynsa.platform_admin_positions(position);
  end if;

  if not exists (
    select 1
    from pg_catalog.pg_constraint
    where conname = 'platform_admins_one_per_position'
      and conrelid = 'nynsa.platform_admins'::pg_catalog.regclass
  ) then
    alter table nynsa.platform_admins
      add constraint platform_admins_one_per_position unique (position);
  end if;
end;
$$;

create table if not exists nynsa.platform_admin_bootstrap (
  singleton boolean primary key default true check (singleton),
  started_at timestamptz not null,
  expires_at timestamptz not null,
  closed_at timestamptz,
  check (expires_at = started_at + interval '24 hours')
);

insert into nynsa.platform_admin_bootstrap (singleton, started_at, expires_at)
values (true, transaction_timestamp(), transaction_timestamp() + interval '24 hours')
on conflict (singleton) do nothing;

alter table nynsa.platform_admin_bootstrap enable row level security;
revoke all on nynsa.platform_admin_bootstrap from public, anon, authenticated;
grant select, insert, update on nynsa.platform_admin_bootstrap to service_role;

create table if not exists nynsa.platform_announcements (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  created_by uuid not null references nynsa.platform_admins(user_id) on delete cascade,
  title text not null check (pg_catalog.length(pg_catalog.btrim(title)) between 3 and 160),
  body text not null check (pg_catalog.length(pg_catalog.btrim(body)) between 10 and 10000),
  created_at timestamptz not null default now()
);

create index if not exists platform_announcements_creator_created_idx
  on nynsa.platform_announcements (created_by, created_at desc);

alter table nynsa.platform_announcements enable row level security;
revoke all on nynsa.platform_announcements from public, anon, authenticated;
grant select, insert on nynsa.platform_announcements to authenticated;

create or replace function nynsa.has_platform_position(p_position text)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
    and nynsa.touch_current_session()
    and exists (
      select 1
      from nynsa.platform_admins a
      join nynsa.profiles p on p.id = a.user_id
      where a.user_id = auth.uid()
        and a.position = p_position
        and a.is_active
        and not p.disabled
        and not p.must_change_password
    )
$$;

drop policy if exists platform_admin_self on nynsa.platform_admins;
create policy platform_admin_self on nynsa.platform_admins for select to authenticated
using (
  user_id = auth.uid()
  and nynsa.touch_current_session()
  and exists (
    select 1
    from nynsa.profiles p
    where p.id = auth.uid()
      and not p.disabled
  )
);

create policy platform_announcements_owner_read
  on nynsa.platform_announcements for select to authenticated
using (
  created_by = auth.uid()
  and nynsa.has_platform_position('Head of Marketing & Communications')
);

create policy platform_announcements_marketing_insert
  on nynsa.platform_announcements for insert to authenticated
with check (
  created_by = auth.uid()
  and nynsa.has_platform_position('Head of Marketing & Communications')
);

create or replace function nynsa.platform_admin_bootstrap_status()
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
  v_state nynsa.platform_admin_bootstrap%rowtype;
  v_created integer;
  v_available text[];
begin
  if auth.role() <> 'service_role' then
    raise exception 'service role required';
  end if;

  select * into v_state
  from nynsa.platform_admin_bootstrap
  where singleton;

  select count(*)::integer into v_created
  from nynsa.platform_admins;

  if v_state.closed_at is null
    and (transaction_timestamp() >= v_state.expires_at or v_created >= 5) then
    update nynsa.platform_admin_bootstrap
    set closed_at = case
      when v_created >= 5 then transaction_timestamp()
      else expires_at
    end
    where singleton
    returning * into v_state;
  end if;

  select coalesce(
    pg_catalog.array_agg(p.position order by p.display_order),
    array[]::text[]
  ) into v_available
  from nynsa.platform_admin_positions p
  where not exists (
    select 1
    from nynsa.platform_admins a
    where a.position = p.position
  );

  return pg_catalog.jsonb_build_object(
    'state', case
      when v_state.closed_at is not null
        or transaction_timestamp() >= v_state.expires_at
        or v_created >= 5 then 'LOCKED'
      else 'OPEN'
    end,
    'started_at', v_state.started_at,
    'expires_at', v_state.expires_at,
    'closed_at', v_state.closed_at,
    'accounts_created', v_created,
    'accounts_remaining', greatest(0, 5 - v_created),
    'available_positions', v_available,
    'revenue_shares_sum_bps', 9800,
    'company_retained_bps', 200
  );
end;
$$;

create or replace function nynsa.register_platform_admin(
  p_user_id uuid,
  p_email text,
  p_display_name text,
  p_position text,
  p_source_ip inet,
  p_device text,
  p_account_hash text,
  p_ip_hash text
)
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
  v_state nynsa.platform_admin_bootstrap%rowtype;
  v_share integer;
  v_created integer;
begin
  if auth.role() <> 'service_role' then
    raise exception 'service role required';
  end if;

  select * into v_state
  from nynsa.platform_admin_bootstrap
  where singleton
  for update;

  select count(*)::integer into v_created
  from nynsa.platform_admins;

  if v_state.closed_at is not null
    or transaction_timestamp() >= v_state.expires_at
    or v_created >= 5 then
    if v_state.closed_at is null then
      update nynsa.platform_admin_bootstrap
      set closed_at = case
        when v_created >= 5 then transaction_timestamp()
        else expires_at
      end
      where singleton;
    end if;
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'BOOTSTRAP_LOCKED');
  end if;

  select revenue_share_bps into v_share
  from nynsa.platform_admin_positions
  where position = p_position;

  if v_share is null then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'POSITION_INVALID');
  end if;

  if exists (
    select 1 from nynsa.platform_admins where position = p_position
  ) then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'POSITION_FILLED');
  end if;

  if not exists (
    select 1
    from auth.users u
    where u.id = p_user_id
      and pg_catalog.lower(u.email) = pg_catalog.lower(pg_catalog.btrim(p_email))
      and u.email_confirmed_at is not null
  ) then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'AUTH_USER_INVALID');
  end if;

  insert into nynsa.platform_admins (
    user_id, is_active, position, destination
  ) values (
    p_user_id,
    true,
    p_position,
    '/admin/' || (select dashboard_key
                 from nynsa.platform_admin_positions
                 where position = p_position)
  );

  insert into nynsa.profiles (
    id, display_name, email_verified, disabled, must_change_password
  ) values (
    p_user_id, pg_catalog.btrim(p_display_name), true, false, true
  )
  on conflict (id) do update
  set display_name = excluded.display_name,
      email_verified = true,
      disabled = false,
      must_change_password = true,
      updated_at = transaction_timestamp();

  insert into nynsa.audit_events (
    actor_id, action, resource_type, resource_id, metadata, source_ip, device, result
  ) values (
    p_user_id,
    'platform_admin.bootstrap_created',
    'platform_admin',
    p_user_id::text,
    pg_catalog.jsonb_build_object(
      'email', pg_catalog.lower(pg_catalog.btrim(p_email)),
      'position', p_position,
      'revenue_share_bps', v_share
    ),
    p_source_ip,
    pg_catalog.left(p_device, 500),
    'SUCCESS'
  );

  if p_account_hash is not null and p_ip_hash is not null then
    insert into nynsa.auth_signin_attempts (account_hash, ip_hash, result)
    values (p_account_hash, p_ip_hash, 'SUCCESS');
  end if;

  select count(*)::integer into v_created
  from nynsa.platform_admins;

  if v_created >= 5 then
    update nynsa.platform_admin_bootstrap
    set closed_at = transaction_timestamp()
    where singleton and closed_at is null;
  end if;

  return pg_catalog.jsonb_build_object(
    'ok', true,
    'user_id', p_user_id,
    'position', p_position,
    'revenue_share_bps', v_share,
    'accounts_created', v_created
  );
end;
$$;

create or replace function nynsa.platform_admin_dashboard_summary()
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
  v_admin nynsa.platform_admins%rowtype;
  v_profile nynsa.profiles%rowtype;
  v_share integer;
  v_metrics jsonb;
  v_revenue jsonb;
begin
  if auth.uid() is null
    or coalesce(auth.jwt()->>'aal', 'aal1') <> 'aal2'
    or not nynsa.touch_current_session() then
    raise exception 'administrator session required';
  end if;

  select * into v_admin
  from nynsa.platform_admins a
  where a.user_id = auth.uid()
    and a.is_active;

  if not found then
    raise exception 'administrator access required';
  end if;

  select * into v_profile
  from nynsa.profiles p
  where p.id = auth.uid()
    and not p.disabled
    and not p.must_change_password;

  if not found then
    raise exception 'active administrator profile required';
  end if;

  select p.revenue_share_bps into v_share
  from nynsa.platform_admin_positions p
  where p.position = v_admin.position;

  select coalesce(
    pg_catalog.jsonb_agg(
      pg_catalog.jsonb_build_object(
        'currency', revenue.currency,
        'total_collected', revenue.total_collected,
        'my_allocation', pg_catalog.round(revenue.total_collected * v_share / 10000, 2),
        'company_reserve', pg_catalog.round(revenue.total_collected * 200 / 10000, 2)
      )
      order by revenue.currency
    ),
    '[]'::jsonb
  ) into v_revenue
  from (
    select i.currency, pg_catalog.sum(i.amount) as total_collected
    from nynsa.invoices i
    where i.status = 'SUCCESSFUL'
    group by i.currency
  ) revenue;

  case v_admin.position
    when 'CEO' then
      select pg_catalog.jsonb_build_object(
        'businesses_total', count(*),
        'businesses_active', count(*) filter (where b.status = 'ACTIVE'),
        'businesses_suspended', count(*) filter (where b.status = 'SUSPENDED')
      ) into v_metrics
      from nynsa.businesses b;
    when 'COO' then
      select pg_catalog.jsonb_build_object(
        'applications_submitted', count(*) filter (where a.status = 'SUBMITTED'),
        'applications_under_review', count(*) filter (where a.status = 'UNDER_REVIEW'),
        'applications_information_requested',
          count(*) filter (where a.status = 'INFORMATION_REQUESTED'),
        'applications_approved', count(*) filter (where a.status = 'APPROVED'),
        'applications_rejected', count(*) filter (where a.status = 'REJECTED')
      ) into v_metrics
      from nynsa.business_applications a;
    when 'CTO' then
      select pg_catalog.jsonb_build_object(
        'sign_in_successes_24h',
          count(*) filter (
            where a.result = 'SUCCESS'
              and a.created_at >= transaction_timestamp() - interval '24 hours'
          ),
        'sign_in_failures_24h',
          count(*) filter (
            where a.result = 'FAILURE'
              and a.created_at >= transaction_timestamp() - interval '24 hours'
          )
      ) into v_metrics
      from nynsa.auth_signin_attempts a;
    when 'CFO' then
      select pg_catalog.jsonb_build_object(
        'subscriptions_active', (
          select count(*) from nynsa.subscriptions s where s.state = 'ACTIVE'
        ),
        'invoices_successful', count(*) filter (where i.status = 'SUCCESSFUL'),
        'invoices_pending', count(*) filter (where i.status = 'PENDING')
      ) into v_metrics
      from nynsa.invoices i;
    else
      select pg_catalog.jsonb_build_object(
        'announcements_drafts', count(*)
      ) into v_metrics
      from nynsa.platform_announcements a
      where a.created_by = auth.uid();
  end case;

  return pg_catalog.jsonb_build_object(
    'position', v_admin.position,
    'display_name', v_profile.display_name,
    'revenue_share_bps', v_share,
    'company_retained_bps', 200,
    'revenue_basis', 'Successful subscription invoices, grouped by currency; allocations are indicative, not payouts.',
    'revenue', v_revenue,
    'metrics', coalesce(v_metrics, '{}'::jsonb)
  );
end;
$$;

revoke all on function nynsa.has_platform_position(text) from public, anon;
grant execute on function nynsa.has_platform_position(text) to authenticated;
revoke all on function nynsa.platform_admin_bootstrap_status() from public, anon, authenticated;
grant execute on function nynsa.platform_admin_bootstrap_status() to service_role;
revoke all on function nynsa.register_platform_admin(
  uuid, text, text, text, inet, text, text, text
) from public, anon, authenticated;
grant execute on function nynsa.register_platform_admin(
  uuid, text, text, text, inet, text, text, text
) to service_role;
revoke all on function nynsa.platform_admin_dashboard_summary() from public, anon;
grant execute on function nynsa.platform_admin_dashboard_summary() to authenticated;
