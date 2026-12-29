alter table nynsa.platform_admins
  add column if not exists nynsa_id text;

create or replace function nynsa.generate_platform_admin_nynsa_id()
returns text
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
  v_alphabet constant text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  v_bytes bytea;
  v_token text;
  v_candidate text;
  v_attempt integer;
  v_index integer;
begin
  for v_attempt in 1..5 loop
    v_bytes := pg_catalog.uuid_send(pg_catalog.gen_random_uuid());
    v_token := '';
    for v_index in 0..7 loop
      v_token := v_token || pg_catalog.substr(
        v_alphabet,
        (pg_catalog.get_byte(v_bytes, v_index) % 32) + 1,
        1
      );
    end loop;
    v_candidate := 'NYN-' || pg_catalog.substr(v_token, 1, 4)
      || '-' || pg_catalog.substr(v_token, 5, 4);
    if not exists (
      select 1
      from nynsa.platform_admins a
      where pg_catalog.upper(a.nynsa_id) = v_candidate
    ) then
      return v_candidate;
    end if;
  end loop;

  raise exception 'Unable to generate a unique NYNSA ID';
end;
$$;

revoke all on function nynsa.generate_platform_admin_nynsa_id()
  from public, anon, authenticated;
grant execute on function nynsa.generate_platform_admin_nynsa_id()
  to service_role;

alter table nynsa.platform_admins
  alter column nynsa_id set default nynsa.generate_platform_admin_nynsa_id();

create unique index if not exists platform_admins_nynsa_id_ci_unique
  on nynsa.platform_admins (pg_catalog.upper(nynsa_id))
  where nynsa_id is not null;

update nynsa.platform_admins
set nynsa_id = nynsa.generate_platform_admin_nynsa_id()
where nynsa_id is null;

alter table nynsa.platform_admins
  alter column nynsa_id set not null;

do $$
begin
  if not exists (
    select 1
    from pg_catalog.pg_constraint
    where conname = 'platform_admins_nynsa_id_format'
      and conrelid = 'nynsa.platform_admins'::pg_catalog.regclass
  ) then
    alter table nynsa.platform_admins
      add constraint platform_admins_nynsa_id_format
      check (nynsa_id ~ '^NYN-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}$');
  end if;
end;
$$;

create or replace function nynsa.resolve_platform_admin_email(p_nynsa_id text)
returns text
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_email text;
begin
  if auth.role() <> 'service_role' then
    raise exception 'service role required';
  end if;

  select u.email into v_email
  from nynsa.platform_admins a
  join nynsa.profiles p on p.id = a.user_id
  join auth.users u on u.id = a.user_id
  where pg_catalog.upper(pg_catalog.btrim(a.nynsa_id))
      = pg_catalog.upper(pg_catalog.btrim(p_nynsa_id))
    and a.is_active
    and not p.disabled
    and u.email_confirmed_at is not null
  limit 1;

  return pg_catalog.lower(v_email);
end;
$$;

create or replace function nynsa.platform_admin_nynsa_id_for_user(p_user_id uuid)
returns text
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_nynsa_id text;
begin
  if auth.role() <> 'service_role' then
    raise exception 'service role required';
  end if;

  select a.nynsa_id into v_nynsa_id
  from nynsa.platform_admins a
  join nynsa.profiles p on p.id = a.user_id
  where a.user_id = p_user_id
    and a.is_active
    and not p.disabled
  limit 1;

  return v_nynsa_id;
end;
$$;

revoke all on function nynsa.resolve_platform_admin_email(text)
  from public, anon, authenticated;
grant execute on function nynsa.resolve_platform_admin_email(text)
  to service_role;
revoke all on function nynsa.platform_admin_nynsa_id_for_user(uuid)
  from public, anon, authenticated;
grant execute on function nynsa.platform_admin_nynsa_id_for_user(uuid)
  to service_role;

create or replace function nynsa.register_platform_admin_with_username(
  p_user_id uuid,
  p_email text,
  p_display_name text,
  p_username text,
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
  v_result jsonb;
  v_nynsa_id text;
begin
  if auth.role() <> 'service_role' then
    raise exception 'service role required';
  end if;

  if p_username is null
    or p_username !~ '^[a-zA-Z][a-zA-Z0-9._-]{2,31}$' then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_INVALID');
  end if;

  if exists (
    select 1
    from nynsa.profiles
    where pg_catalog.lower(username) = pg_catalog.lower(pg_catalog.btrim(p_username))
  ) then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_TAKEN');
  end if;

  insert into nynsa.profiles (
    id, display_name, username, email_verified, disabled, must_change_password
  )
  values (
    p_user_id,
    pg_catalog.btrim(p_display_name),
    pg_catalog.lower(pg_catalog.btrim(p_username)),
    true,
    false,
    true
  )
  on conflict (id) do update
  set display_name = excluded.display_name,
      username = excluded.username,
      email_verified = true,
      disabled = false,
      must_change_password = true,
      updated_at = transaction_timestamp();

  v_result := nynsa.register_platform_admin(
    p_user_id,
    p_email,
    p_display_name,
    p_position,
    p_source_ip,
    p_device,
    p_account_hash,
    p_ip_hash
  );

  if coalesce((v_result->>'ok')::boolean, false) = false then
    delete from nynsa.profiles where id = p_user_id;
    return v_result;
  end if;

  select a.nynsa_id into v_nynsa_id
  from nynsa.platform_admins a
  where a.user_id = p_user_id;

  return v_result || pg_catalog.jsonb_build_object('nynsa_id', v_nynsa_id);
exception
  when unique_violation then
    delete from nynsa.profiles where id = p_user_id;
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_TAKEN');
end;
$$;

revoke all on function nynsa.register_platform_admin_with_username(
  uuid, text, text, text, text, inet, text, text, text
) from public, anon, authenticated;
grant execute on function nynsa.register_platform_admin_with_username(
  uuid, text, text, text, text, inet, text, text, text
) to service_role;

notify pgrst, 'reload schema';
