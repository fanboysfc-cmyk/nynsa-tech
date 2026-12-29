alter table nynsa.profiles
  add column if not exists username text;

update nynsa.profiles
set username = 'u' || pg_catalog.left(pg_catalog.replace(id::text, '-', ''), 31)
where username is null;

create unique index if not exists profiles_username_ci_unique
  on nynsa.profiles (pg_catalog.lower(username))
  where username is not null;

do $$
begin
  if not exists (
    select 1
    from pg_catalog.pg_constraint
    where conname = 'profiles_username_format'
      and conrelid = 'nynsa.profiles'::pg_catalog.regclass
  ) then
    alter table nynsa.profiles
      add constraint profiles_username_format
      check (
        username is null
        or username ~ '^[a-zA-Z][a-zA-Z0-9._-]{2,31}$'
      );
  end if;
end;
$$;

create or replace function nynsa.resolve_username_email(p_username text)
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
  from nynsa.profiles p
  join auth.users u on u.id = p.id
  where pg_catalog.lower(p.username) = pg_catalog.lower(pg_catalog.btrim(p_username))
    and not p.disabled
    and u.email_confirmed_at is not null
  limit 1;

  return pg_catalog.lower(v_email);
end;
$$;

create or replace function nynsa.username_for_user(p_user_id uuid)
returns text
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_username text;
begin
  if auth.role() <> 'service_role' then
    raise exception 'service role required';
  end if;

  select p.username into v_username
  from nynsa.profiles p
  where p.id = p_user_id
    and not p.disabled
  limit 1;

  return v_username;
end;
$$;

revoke all on function nynsa.resolve_username_email(text) from public, anon, authenticated;
grant execute on function nynsa.resolve_username_email(text) to service_role;
revoke all on function nynsa.username_for_user(uuid) from public, anon, authenticated;
grant execute on function nynsa.username_for_user(uuid) to service_role;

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
begin
  if auth.role() <> 'service_role' then
    raise exception 'service role required';
  end if;

  if p_username is null
    or p_username !~ '^[a-zA-Z][a-zA-Z0-9._-]{2,31}$' then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_INVALID');
  end if;

  if exists (
    select 1 from nynsa.profiles
    where pg_catalog.lower(username) = pg_catalog.lower(pg_catalog.btrim(p_username))
  ) then
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_TAKEN');
  end if;

  insert into nynsa.profiles (id, display_name, username, email_verified, disabled, must_change_password)
  values (p_user_id, pg_catalog.btrim(p_display_name), pg_catalog.lower(pg_catalog.btrim(p_username)), true, false, true)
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
  end if;
  return v_result;
exception
  when unique_violation then
    delete from nynsa.profiles where id = p_user_id;
    return pg_catalog.jsonb_build_object('ok', false, 'code', 'USERNAME_TAKEN');
end;
$$;

revoke all on function nynsa.register_platform_admin_with_username(uuid, text, text, text, text, inet, text, text, text)
  from public, anon, authenticated;
grant execute on function nynsa.register_platform_admin_with_username(uuid, text, text, text, text, inet, text, text, text)
  to service_role;
revoke all on function nynsa.register_platform_admin(uuid, text, text, text, inet, text, text, text)
  from public, anon, authenticated, service_role;

create or replace function nynsa.accept_business_invitation(p_invitation_token text)
returns jsonb
language plpgsql
security definer
set search_path = 'pg_catalog'
as $$
declare
  v_hash text := encode(digest(p_invitation_token, 'sha256'), 'hex');
  v_invitation nynsa.business_invitations%rowtype;
  v_membership_id uuid;
begin
  select * into v_invitation
  from nynsa.business_invitations
  where token_hash = v_hash
  for update;
  if not found then
    raise exception 'invitation invalid';
  end if;
  if v_invitation.accepted_at is not null or v_invitation.revoked_at is not null then
    raise exception 'invitation not pending';
  end if;
  if v_invitation.expires_at <= now() then
    raise exception 'invitation expired';
  end if;
  if lower(coalesce(auth.jwt()->>'email', '')) <> lower(v_invitation.email) then
    raise exception 'invitation email mismatch';
  end if;

  update nynsa.profiles
  set username = lower(btrim(v_invitation.username)),
      updated_at = transaction_timestamp()
  where id = auth.uid()
    and username is null;

  insert into nynsa.memberships(
    business_id, user_id, role_key, status, username, accepted_at
  ) values (
    v_invitation.business_id, auth.uid(), v_invitation.role_key, 'ACTIVE',
    v_invitation.username, now()
  )
  on conflict (business_id, user_id) do update
    set role_key = excluded.role_key,
        status = 'ACTIVE',
        username = excluded.username,
        accepted_at = now()
  returning id into v_membership_id;

  update nynsa.business_invitations
  set accepted_at = now(), used_by = auth.uid()
  where id = v_invitation.id;
  insert into nynsa.audit_events(actor_id, business_id, action, resource_type, resource_id, metadata)
  values (
    auth.uid(), v_invitation.business_id, 'business_invitation.accepted',
    'business_invitation', v_invitation.id::text,
    jsonb_build_object('role_key', v_invitation.role_key)
  );
  return jsonb_build_object(
    'business_id', v_invitation.business_id,
    'membership_id', v_membership_id,
    'role_key', v_invitation.role_key
  );
end;
$$;

do $$
declare
  v_crypto_schema text;
begin
  select n.nspname into v_crypto_schema
  from pg_catalog.pg_extension e
  join pg_catalog.pg_namespace n on n.oid = e.extnamespace
  where e.extname = 'pgcrypto';

  if v_crypto_schema is null then
    raise exception 'pgcrypto extension is required for invitation tokens';
  end if;

  execute pg_catalog.format(
    'alter function nynsa.accept_business_invitation(text) set search_path to pg_catalog, %I',
    v_crypto_schema
  );
end;
$$;

notify pgrst, 'reload schema';
