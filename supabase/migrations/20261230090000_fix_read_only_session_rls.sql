create or replace function nynsa.touch_current_session()
returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_session_id uuid := nullif(auth.jwt()->>'session_id', '')::uuid;
  v_created_at timestamptz;
  v_not_after timestamptz;
  v_last_activity timestamptz;
begin
  if v_user_id is null or v_session_id is null then
    return false;
  end if;

  select s.created_at, s.not_after
  into v_created_at, v_not_after
  from auth.sessions s
  where s.id = v_session_id and s.user_id = v_user_id;

  if not found
     or v_created_at < now() - interval '4 days'
     or (v_not_after is not null and v_not_after <= now()) then
    return false;
  end if;

  select last_activity_at into v_last_activity
  from nynsa.session_activity
  where session_id = v_session_id and user_id = v_user_id;

  if found then
    return v_last_activity >= now() - interval '1 day';
  end if;

  return v_created_at >= now() - interval '1 day';
end;
$$;

create or replace function nynsa.record_current_session_activity()
returns boolean
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_session_id uuid := nullif(auth.jwt()->>'session_id', '')::uuid;
begin
  if not nynsa.touch_current_session() then
    return false;
  end if;

  insert into nynsa.session_activity (session_id, user_id, last_activity_at)
  values (v_session_id, v_user_id, now())
  on conflict (session_id) do update
    set last_activity_at = excluded.last_activity_at
    where nynsa.session_activity.user_id = excluded.user_id;

  return found;
end;
$$;

create or replace function nynsa.is_active_session(p_session_id uuid, p_user_id uuid)
returns boolean
language plpgsql
volatile
security definer
set search_path = ''
as $$
begin
  if p_user_id is distinct from auth.uid()
     or p_session_id is distinct from nullif(auth.jwt()->>'session_id', '')::uuid then
    return false;
  end if;

  return nynsa.record_current_session_activity();
end;
$$;

revoke all on function nynsa.record_current_session_activity() from public, anon;
grant execute on function nynsa.record_current_session_activity() to authenticated;
