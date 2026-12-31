do $$
declare
  v_admin_count integer;
  v_started_at timestamptz := transaction_timestamp();
begin
  perform 1
  from nynsa.platform_admin_bootstrap
  where singleton
  for update;

  if not found then
    raise exception 'platform administrator bootstrap state is missing';
  end if;

  select count(*)::integer
  into v_admin_count
  from nynsa.platform_admins;

  if v_admin_count < 5 then
    update nynsa.platform_admin_bootstrap
    set started_at = v_started_at,
        expires_at = v_started_at + interval '24 hours',
        closed_at = null
    where singleton;
  end if;
end;
$$;
