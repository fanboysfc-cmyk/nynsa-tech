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
  v_email text;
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

  select u.email into v_email
  from auth.users u
  where u.id = auth.uid();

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
    'nynsa_id', v_admin.nynsa_id,
    'display_name', v_profile.display_name,
    'username', v_profile.username,
    'email', v_email,
    'revenue_share_bps', v_share,
    'company_retained_bps', 200,
    'revenue_basis', 'Successful subscription invoices, grouped by currency; allocations are indicative, not payouts.',
    'revenue', v_revenue,
    'metrics', coalesce(v_metrics, '{}'::jsonb)
  );
end;
$$;

create or replace function nynsa.update_platform_admin_profile(
  p_display_name text,
  p_username text
)
returns jsonb
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_display_name text;
  v_username text;
begin
  if v_user_id is null
    or coalesce(auth.jwt()->>'aal', 'aal1') <> 'aal2'
    or not nynsa.touch_current_session() then
    raise exception 'verified administrator session required';
  end if;

  if not exists (
    select 1
    from nynsa.platform_admins a
    join nynsa.profiles p on p.id = a.user_id
    where a.user_id = v_user_id
      and a.is_active
      and not p.disabled
      and not p.must_change_password
  ) then
    raise exception 'active administrator profile required';
  end if;

  v_display_name := pg_catalog.regexp_replace(
    pg_catalog.btrim(coalesce(p_display_name, '')),
    '\s+',
    ' ',
    'g'
  );
  v_username := pg_catalog.lower(pg_catalog.btrim(coalesce(p_username, '')));

  if pg_catalog.char_length(v_display_name) < 2
    or pg_catalog.char_length(v_display_name) > 120 then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'DISPLAY_NAME_INVALID');
  end if;

  if v_username !~ '^[a-zA-Z][a-zA-Z0-9._-]{2,31}$' then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_INVALID');
  end if;

  if exists (
    select 1
    from nynsa.profiles p
    where pg_catalog.lower(p.username) = v_username
      and p.id <> v_user_id
  ) then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_TAKEN');
  end if;

  update nynsa.profiles
  set display_name = v_display_name,
      username = v_username,
      updated_at = transaction_timestamp()
  where id = v_user_id;

  return pg_catalog.jsonb_build_object(
    'ok', true,
    'display_name', v_display_name,
    'username', v_username
  );
exception
  when unique_violation then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_TAKEN');
end;
$$;

revoke all on function nynsa.update_platform_admin_profile(text, text)
  from public, anon;
grant execute on function nynsa.update_platform_admin_profile(text, text)
  to authenticated;
