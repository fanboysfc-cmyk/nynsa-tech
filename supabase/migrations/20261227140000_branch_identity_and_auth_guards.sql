create sequence if not exists nynsa.business_uid_prefix_seq
  as bigint minvalue 0 maxvalue 9999 start with 0 no cycle;

create or replace function nynsa.next_business_uid()
returns text
language plpgsql
volatile
set search_path = ''
as $$
declare
  v_prefix bigint;
begin
  v_prefix := pg_catalog.nextval('nynsa.business_uid_prefix_seq'::pg_catalog.regclass);
  return pg_catalog.lpad(v_prefix::text, 4, '0')
    || pg_catalog.lpad(pg_catalog.floor(pg_catalog.random() * 1000000)::bigint::text, 6, '0');
end;
$$;

alter table nynsa.businesses add column if not exists business_uid text;

do $$
declare
  v_count bigint;
begin
  select count(*) into v_count from nynsa.businesses;
  if v_count > 10000 then
    raise exception 'Business UID prefix space is exhausted';
  end if;

  with numbered as (
    select id, pg_catalog.row_number() over (order by created_at, id) - 1 as prefix
    from nynsa.businesses
    where business_uid is null
  )
  update nynsa.businesses b
  set business_uid =
    pg_catalog.lpad(numbered.prefix::text, 4, '0')
    || pg_catalog.lpad(pg_catalog.floor(pg_catalog.random() * 1000000)::bigint::text, 6, '0')
  from numbered
  where b.id = numbered.id;

  if v_count > 0 then
    perform pg_catalog.setval(
      'nynsa.business_uid_prefix_seq'::pg_catalog.regclass,
      v_count - 1,
      true
    );
  end if;
end;
$$;

alter table nynsa.businesses
  alter column business_uid set default nynsa.next_business_uid(),
  alter column business_uid set not null;

create unique index if not exists businesses_business_uid_unique
  on nynsa.businesses (business_uid);
create unique index if not exists businesses_uid_prefix_unique
  on nynsa.businesses ((pg_catalog.left(business_uid, 4)));
create index if not exists businesses_status_uid_idx
  on nynsa.businesses (status, business_uid);

do $$
begin
  if not exists (
    select 1 from pg_catalog.pg_constraint
    where conname = 'businesses_business_uid_format'
      and conrelid = 'nynsa.businesses'::pg_catalog.regclass
  ) then
    alter table nynsa.businesses
      add constraint businesses_business_uid_format
      check (business_uid ~ '^[0-9]{10}$');
  end if;
end;
$$;

create table if not exists nynsa.branches (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete restrict,
  name text not null,
  status text not null default 'ACTIVE'
    check (status in ('ACTIVE', 'SUSPENDED', 'CLOSED')),
  is_head_office boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (business_id, id)
);

create unique index if not exists branches_one_head_office_per_business
  on nynsa.branches (business_id)
  where is_head_office;
create index if not exists branches_business_status_idx
  on nynsa.branches (business_id, status);

insert into nynsa.branches (business_id, name, is_head_office)
select b.id, 'Head Office', true
from nynsa.businesses b
where not exists (
  select 1 from nynsa.branches br
  where br.business_id = b.id and br.is_head_office
);

alter table nynsa.memberships
  add column if not exists staff_id text,
  add column if not exists must_change_password boolean not null default false;

create unique index if not exists memberships_business_id_id_unique
  on nynsa.memberships (business_id, id);

create unique index if not exists memberships_business_staff_id_unique
  on nynsa.memberships (business_id, staff_id)
  where staff_id is not null;

create table if not exists nynsa.branch_assignments (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  business_id uuid not null,
  membership_id uuid not null,
  branch_id uuid not null,
  role_key text not null references nynsa.roles(key),
  status text not null default 'ACTIVE'
    check (status in ('INVITED', 'PENDING', 'ACTIVE', 'SUSPENDED', 'REMOVED')),
  assigned_by uuid references auth.users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  foreign key (business_id, membership_id)
    references nynsa.memberships (business_id, id) on delete cascade,
  foreign key (business_id, branch_id)
    references nynsa.branches (business_id, id) on delete restrict,
  unique (membership_id, branch_id),
  check (role_key in ('manager', 'staff'))
);

create index if not exists branch_assignments_user_branch_idx
  on nynsa.branch_assignments (business_id, branch_id, status);
create index if not exists branch_assignments_membership_idx
  on nynsa.branch_assignments (membership_id, status);

insert into nynsa.roles (key, name, description)
values ('staff', 'Staff', 'Branch-scoped staff access')
on conflict (key) do nothing;

do $$
declare
  v_head_office uuid;
  v_business_uid text;
  v_staff_count bigint;
begin
  select count(*) into v_staff_count
  from nynsa.memberships
  where role_key <> 'owner';

  if v_staff_count > 1000000 then
    raise exception 'Staff ID suffix space is exhausted';
  end if;

  with numbered as (
    select m.id,
           m.business_id,
           b.business_uid,
           pg_catalog.row_number() over (
             partition by m.business_id order by m.created_at, m.id
           ) as suffix
    from nynsa.memberships m
    join nynsa.businesses b on b.id = m.business_id
    where m.role_key <> 'owner' and m.staff_id is null
  )
  update nynsa.memberships m
  set staff_id = pg_catalog.left(numbered.business_uid, 4)
    || pg_catalog.lpad(numbered.suffix::text, 6, '0')
  from numbered
  where m.id = numbered.id;

  for v_business_uid in select id::text from nynsa.businesses order by created_at, id
  loop
    select id into v_head_office
    from nynsa.branches
    where business_id = v_business_uid::uuid and is_head_office;

    insert into nynsa.branch_assignments (
      business_id, membership_id, branch_id, role_key, status
    )
    select m.business_id,
           m.id,
           v_head_office,
           case when m.role_key = 'manager' then 'manager' else 'staff' end,
           m.status
    from nynsa.memberships m
    where m.business_id = v_business_uid::uuid
      and m.role_key <> 'owner'
    on conflict (membership_id, branch_id) do nothing;
  end loop;

  update nynsa.memberships
  set role_key = 'staff'
  where role_key <> 'owner';
end;
$$;

create or replace function nynsa.create_head_office_branch()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into nynsa.branches (business_id, name, is_head_office)
  values (new.id, 'Head Office', true)
  on conflict do nothing;
  return new;
end;
$$;

drop trigger if exists businesses_create_head_office on nynsa.businesses;
create trigger businesses_create_head_office
after insert on nynsa.businesses
for each row execute function nynsa.create_head_office_branch();

create or replace function nynsa.assign_membership_to_head_office()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_business_uid text;
  v_staff_id text;
  v_branch_id uuid;
  v_role_key text;
  v_suffix integer;
begin
  if pg_catalog.pg_trigger_depth() > 1 or new.role_key = 'owner' then
    return new;
  end if;

  select business_uid into v_business_uid
  from nynsa.businesses
  where id = new.business_id;

  if new.staff_id is null then
    perform pg_catalog.pg_advisory_xact_lock(
      pg_catalog.hashtextextended(new.business_id::text, 0)
    );
    select coalesce(max(pg_catalog.right(staff_id, 6)::integer), 0) + 1
    into v_suffix
    from nynsa.memberships
    where business_id = new.business_id
      and staff_id ~ '^[0-9]{10}$';

    if v_suffix > 999999 then
      raise exception 'Staff ID suffix space is exhausted';
    end if;
    v_staff_id := pg_catalog.left(v_business_uid, 4)
      || pg_catalog.lpad(v_suffix::text, 6, '0');
  else
    v_staff_id := new.staff_id;
    if v_staff_id !~ '^[0-9]{10}$'
       or pg_catalog.left(v_staff_id, 4) <> pg_catalog.left(v_business_uid, 4) then
      raise exception 'Staff ID does not match the business UID';
    end if;
  end if;

  select id into v_branch_id
  from nynsa.branches
  where business_id = new.business_id
    and is_head_office
    and status = 'ACTIVE';
  if v_branch_id is null then
    raise exception 'Business Head Office branch is missing';
  end if;

  v_role_key := case when new.role_key = 'manager' then 'manager' else 'staff' end;
  insert into nynsa.branch_assignments (
    business_id, membership_id, branch_id, role_key, status, assigned_by
  ) values (
    new.business_id,
    new.id,
    v_branch_id,
    v_role_key,
    new.status,
    new.invited_by
  )
  on conflict (membership_id, branch_id) do update
    set role_key = excluded.role_key,
        status = excluded.status,
        updated_at = now();

  update nynsa.memberships
  set role_key = 'staff',
      staff_id = v_staff_id,
      updated_at = now()
  where id = new.id;
  return new;
end;
$$;

drop trigger if exists memberships_assign_head_office on nynsa.memberships;
create trigger memberships_assign_head_office
after insert or update of role_key, status on nynsa.memberships
for each row execute function nynsa.assign_membership_to_head_office();

alter table nynsa.profiles
  add column if not exists must_change_password boolean not null default false;

insert into nynsa.profiles (id, display_name, email_verified)
select
  u.id,
  coalesce(nullif(u.raw_user_meta_data->>'full_name', ''), u.email),
  u.email_confirmed_at is not null
from auth.users u
on conflict (id) do update
  set email_verified = excluded.email_verified,
      display_name = coalesce(nynsa.profiles.display_name, excluded.display_name),
      updated_at = now();

create or replace function nynsa.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into nynsa.profiles (id, display_name, email_verified)
  values (
    new.id,
    coalesce(nullif(new.raw_user_meta_data->>'full_name', ''), new.email),
    new.email_confirmed_at is not null
  )
  on conflict (id) do update
    set email_verified = excluded.email_verified,
        updated_at = now();
  return new;
end;
$$;

drop trigger if exists on_auth_user_created_profile on auth.users;
create trigger on_auth_user_created_profile
after insert or update of email, email_confirmed_at on auth.users
for each row execute function nynsa.handle_new_auth_user();

create table if not exists nynsa.session_activity (
  session_id uuid primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  last_activity_at timestamptz not null default now()
);

create or replace function nynsa.touch_current_session()
returns boolean
language plpgsql
volatile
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

  if found and v_last_activity < now() - interval '1 day' then
    return false;
  end if;
  if not found and v_created_at < now() - interval '1 day' then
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

create or replace function nynsa.is_platform_admin()
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from nynsa.platform_admins p
    where p.user_id = auth.uid()
      and p.is_active
      and pg_catalog.upper(pg_catalog.btrim(p.position)) in ('CEO', 'COO')
      and coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
      and nynsa.touch_current_session()
      and exists (
        select 1
        from nynsa.profiles profile
        where profile.id = auth.uid()
          and not profile.disabled
      )
  )
$$;

create or replace function nynsa.is_platform_ceo()
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from nynsa.platform_admins p
    where p.user_id = auth.uid()
      and p.is_active
      and pg_catalog.upper(pg_catalog.btrim(p.position)) = 'CEO'
      and coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
      and nynsa.touch_current_session()
  )
$$;

alter table nynsa.audit_events
  add column if not exists branch_id uuid,
  add column if not exists source_ip inet,
  add column if not exists device text,
  add column if not exists result text;

do $$
begin
  if not exists (
    select 1 from pg_catalog.pg_constraint
    where conname = 'audit_events_business_branch_fk'
      and conrelid = 'nynsa.audit_events'::pg_catalog.regclass
  ) then
    alter table nynsa.audit_events
      add constraint audit_events_business_branch_fk
      foreign key (business_id, branch_id)
      references nynsa.branches (business_id, id) on delete set null (branch_id);
  end if;
end;
$$;

create table if not exists nynsa.auth_signin_attempts (
  id bigint generated always as identity primary key,
  account_hash text not null,
  ip_hash text not null,
  result text not null check (result in ('SUCCESS', 'FAILURE')),
  created_at timestamptz not null default now()
);

create index if not exists auth_signin_attempts_account_time_idx
  on nynsa.auth_signin_attempts (account_hash, created_at desc);
create index if not exists auth_signin_attempts_ip_time_idx
  on nynsa.auth_signin_attempts (ip_hash, created_at desc);

create or replace function nynsa.is_active_session(p_session_id uuid, p_user_id uuid)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select p_user_id = auth.uid()
    and p_session_id = nullif(auth.jwt()->>'session_id', '')::uuid
    and nynsa.touch_current_session()
$$;

create or replace function nynsa.can_access_branch(p_business_id uuid, p_branch_id uuid)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select nynsa.touch_current_session()
    and exists (
      select 1
      from nynsa.memberships m
      join nynsa.businesses b on b.id = m.business_id
      join nynsa.profiles p on p.id = m.user_id
      join nynsa.subscriptions s on s.business_id = b.id
      join nynsa.branches br on br.business_id = b.id and br.id = p_branch_id
      where m.business_id = p_business_id
        and m.user_id = auth.uid()
        and m.status = 'ACTIVE'
        and m.must_change_password = false
        and p.disabled = false
        and p.must_change_password = false
        and b.status = 'ACTIVE'
        and br.status = 'ACTIVE'
        and s.state = 'ACTIVE'
        and (
          (
            m.role_key = 'owner'
            and coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
          )
          or exists (
            select 1
            from nynsa.branch_assignments ba
            where ba.business_id = m.business_id
              and ba.membership_id = m.id
              and ba.branch_id = br.id
              and ba.role_key in ('manager', 'staff')
              and ba.status = 'ACTIVE'
              and (
                ba.role_key = 'staff'
                or coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
              )
          )
        )
    )
$$;

create or replace function nynsa.can_access_business(p_business_id uuid)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from nynsa.memberships m
    join nynsa.businesses b on b.id = m.business_id
    join nynsa.profiles p on p.id = m.user_id
    join nynsa.subscriptions s on s.business_id = b.id
    where m.business_id = p_business_id
      and m.user_id = auth.uid()
      and m.status = 'ACTIVE'
      and m.must_change_password = false
      and p.disabled = false
      and p.must_change_password = false
      and b.status = 'ACTIVE'
      and s.state = 'ACTIVE'
      and nynsa.touch_current_session()
      and (
        (
          m.role_key = 'owner'
          and coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
        )
        or exists (
          select 1
          from nynsa.branch_assignments ba
          join nynsa.branches br
            on br.business_id = ba.business_id and br.id = ba.branch_id
          where ba.business_id = m.business_id
            and ba.membership_id = m.id
            and ba.status = 'ACTIVE'
            and br.status = 'ACTIVE'
            and (
              ba.role_key = 'staff'
              or coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
            )
        )
      )
  )
$$;

create or replace function nynsa.has_permission(
  p_business_id uuid,
  p_branch_id uuid,
  p_permission_key text
)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select case
    when not nynsa.can_access_business(p_business_id) then false
    when p_branch_id is not null
      and not nynsa.can_access_branch(p_business_id, p_branch_id) then false
    else exists (
      select 1
      from nynsa.memberships m
      where m.business_id = p_business_id
        and m.user_id = auth.uid()
        and m.status = 'ACTIVE'
        and (
          (m.role_key = 'owner' and p_permission_key in (
            'business.read', 'branches.manage', 'team.manage', 'staff.manage',
            'staff.move', 'staff.suspend', 'billing.manage', 'audit.view'
          ))
          or exists (
            select 1
            from nynsa.branch_assignments ba
            where ba.business_id = m.business_id
              and ba.membership_id = m.id
              and ba.status = 'ACTIVE'
              and (p_branch_id is null or ba.branch_id = p_branch_id)
              and (
                (ba.role_key = 'manager' and p_permission_key in (
                  'business.read', 'orders.view', 'staff.suspend',
                  'staff.reset_without_email', 'audit.view'
                ))
                or (ba.role_key = 'staff' and p_permission_key = 'orders.view')
              )
          )
        )
    )
  end
$$;

create or replace function nynsa.can_view_branch_assignment(
  p_business_id uuid,
  p_branch_id uuid,
  p_membership_id uuid
)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select nynsa.touch_current_session()
    and exists (
    select 1
    from nynsa.memberships target
    join nynsa.profiles profile on profile.id = target.user_id
    join nynsa.businesses business on business.id = target.business_id
    where target.id = p_membership_id
      and target.business_id = p_business_id
      and target.status = 'ACTIVE'
      and not profile.disabled
      and business.status = 'ACTIVE'
      and (
        target.user_id = auth.uid()
        or nynsa.has_permission(p_business_id, p_branch_id, 'team.manage')
        or (
          exists (
            select 1
            from nynsa.branch_assignments target_assignment
            where target_assignment.business_id = p_business_id
              and target_assignment.membership_id = target.id
              and target_assignment.branch_id = p_branch_id
              and target_assignment.role_key = 'staff'
              and target_assignment.status = 'ACTIVE'
          )
          and nynsa.has_permission(p_business_id, p_branch_id, 'staff.suspend')
        )
      )
  )
$$;

insert into nynsa.permissions (key, description) values
  ('business.read', 'View business information'),
  ('branches.manage', 'Create, update and close business branches'),
  ('team.manage', 'Invite and manage business staff'),
  ('staff.manage', 'Create and update staff accounts'),
  ('staff.move', 'Move memberships between branches'),
  ('staff.suspend', 'Suspend staff assigned to authorised branches'),
  ('staff.reset_without_email', 'Reset staff accounts without an email address'),
  ('billing.manage', 'View and manage business billing'),
  ('orders.view', 'View orders permitted by branch assignments'),
  ('audit.view', 'View permitted business and branch audit events')
on conflict (key) do nothing;

create or replace function nynsa.can_view_own_membership(p_business_id uuid)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from nynsa.memberships m
    join nynsa.businesses b on b.id = m.business_id
    join nynsa.profiles p on p.id = m.user_id
    where m.business_id = p_business_id
      and m.user_id = auth.uid()
      and m.status = 'ACTIVE'
      and not p.disabled
      and b.status = 'ACTIVE'
      and nynsa.touch_current_session()
      and (
        m.role_key = 'owner'
        or exists (
          select 1
          from nynsa.branch_assignments ba
          join nynsa.branches br
            on br.business_id = ba.business_id and br.id = ba.branch_id
          where ba.business_id = m.business_id
            and ba.membership_id = m.id
            and ba.status = 'ACTIVE'
            and br.status = 'ACTIVE'
            and ba.role_key in ('manager', 'staff')
        )
      )
  )
$$;

create or replace function nynsa.can_manage_billing(p_business_id uuid)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from nynsa.memberships m
    join nynsa.businesses b on b.id = m.business_id
    join nynsa.profiles p on p.id = m.user_id
    where m.business_id = p_business_id
      and m.user_id = auth.uid()
      and m.role_key = 'owner'
      and m.status = 'ACTIVE'
      and not m.must_change_password
      and not p.disabled
      and not p.must_change_password
      and b.status in ('ACTIVE', 'SUSPENDED')
      and coalesce(auth.jwt()->>'aal', 'aal1') = 'aal2'
      and nynsa.touch_current_session()
  )
$$;

create or replace function nynsa.create_business_invitation(
  p_business_id uuid,
  p_employee_name text,
  p_email text,
  p_username text,
  p_role_key text
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_token text := encode(gen_random_bytes(32), 'hex');
  v_hash text := encode(digest(v_token, 'sha256'), 'hex');
  v_id uuid;
  v_expires_at timestamptz := now() + interval '7 days';
begin
  if not nynsa.has_permission(p_business_id, null, 'team.manage') then
    raise exception 'business owner permission required';
  end if;
  if p_role_key not in ('manager', 'staff') then
    raise exception 'invalid employee role';
  end if;
  if nullif(btrim(p_employee_name), '') is null
     or nullif(btrim(p_email), '') is null
     or nullif(btrim(p_username), '') is null then
    raise exception 'employee name, email, and username are required';
  end if;

  insert into nynsa.business_invitations (
    business_id, created_by, employee_name, email, username, role_key,
    token_hash, expires_at
  ) values (
    p_business_id,
    auth.uid(),
    btrim(p_employee_name),
    lower(btrim(p_email)),
    lower(btrim(p_username)),
    p_role_key,
    v_hash,
    v_expires_at
  )
  returning id into v_id;

  insert into nynsa.audit_events (
    actor_id, business_id, action, resource_type, resource_id, metadata
  ) values (
    auth.uid(),
    p_business_id,
    'business_invitation.created',
    'business_invitation',
    v_id::text,
    jsonb_build_object('email', lower(btrim(p_email)), 'role_key', p_role_key)
  );

  return jsonb_build_object(
    'id', v_id,
    'invitation_token', v_token,
    'expires_at', v_expires_at
  );
end;
$$;

create or replace function nynsa.is_business_subscription_active(p_business_id uuid)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from nynsa.memberships m
    join nynsa.businesses b on b.id = m.business_id
    join nynsa.profiles p on p.id = m.user_id
    join nynsa.subscriptions s on s.business_id = b.id
    where m.business_id = p_business_id
      and m.user_id = auth.uid()
      and m.status = 'ACTIVE'
      and not p.disabled
      and b.status = 'ACTIVE'
      and s.state = 'ACTIVE'
      and nynsa.touch_current_session()
  )
$$;

create or replace function nynsa.can_view_own_branch(
  p_business_id uuid,
  p_branch_id uuid
)
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from nynsa.memberships m
    join nynsa.businesses b on b.id = m.business_id
    join nynsa.profiles p on p.id = m.user_id
    join nynsa.branches br on br.business_id = b.id and br.id = p_branch_id
    where m.business_id = p_business_id
      and m.user_id = auth.uid()
      and m.status = 'ACTIVE'
      and not p.disabled
      and b.status = 'ACTIVE'
      and br.status = 'ACTIVE'
      and nynsa.touch_current_session()
      and (
        m.role_key = 'owner'
        or exists (
          select 1
          from nynsa.branch_assignments ba
          where ba.business_id = m.business_id
            and ba.membership_id = m.id
            and ba.branch_id = br.id
            and ba.status = 'ACTIVE'
            and ba.role_key in ('manager', 'staff')
        )
      )
  )
$$;

drop policy if exists businesses_member on nynsa.businesses;
create policy businesses_member on nynsa.businesses for select to authenticated
using (nynsa.can_access_business(id) or nynsa.can_view_own_membership(id));

drop policy if exists platform_admin_self on nynsa.platform_admins;
create policy platform_admin_self on nynsa.platform_admins for select to authenticated
using (
  nynsa.touch_current_session()
  and exists (
    select 1 from nynsa.profiles p
    where p.id = auth.uid() and not p.disabled
  )
  and (user_id = auth.uid() or nynsa.is_platform_ceo())
);

drop policy if exists profiles_self on nynsa.profiles;
create policy profiles_self on nynsa.profiles for select to authenticated
using (id = auth.uid() and nynsa.touch_current_session());

drop policy if exists applications_owner on nynsa.business_applications;
create policy applications_owner on nynsa.business_applications for select to authenticated
using (
  nynsa.touch_current_session()
  and exists (
    select 1 from nynsa.profiles p
    where p.id = auth.uid() and not p.disabled
  )
  and (applicant_id = auth.uid() or nynsa.is_platform_admin())
);

drop policy if exists applications_insert on nynsa.business_applications;
create policy applications_insert on nynsa.business_applications for insert to authenticated
with check (
  applicant_id = auth.uid()
  and nynsa.touch_current_session()
  and exists (
    select 1
    from nynsa.profiles p
    where p.id = auth.uid()
      and not p.disabled
      and not p.must_change_password
  )
);

drop policy if exists memberships_member on nynsa.memberships;
create policy memberships_member on nynsa.memberships for select to authenticated
using (
  (
    user_id = auth.uid()
    and nynsa.can_view_own_membership(business_id)
  )
  or nynsa.has_permission(business_id, null, 'team.manage')
  or (
    role_key = 'staff'
    and exists (
      select 1
      from nynsa.branch_assignments target_assignment
      where target_assignment.business_id = memberships.business_id
        and target_assignment.membership_id = memberships.id
        and target_assignment.role_key = 'staff'
        and target_assignment.status = 'ACTIVE'
        and nynsa.has_permission(
          memberships.business_id,
          target_assignment.branch_id,
          'staff.suspend'
        )
    )
  )
);

drop policy if exists invitations_owner on nynsa.business_invitations;
create policy invitations_owner on nynsa.business_invitations for select to authenticated
using (nynsa.has_permission(business_id, null, 'team.manage'));

alter table nynsa.branches enable row level security;
alter table nynsa.branch_assignments enable row level security;
alter table nynsa.session_activity enable row level security;
alter table nynsa.auth_signin_attempts enable row level security;

drop policy if exists branches_member on nynsa.branches;
create policy branches_member on nynsa.branches for select to authenticated
using (
  nynsa.can_access_branch(business_id, id)
  or nynsa.can_view_own_branch(business_id, id)
);

drop policy if exists branch_assignments_authorised_read on nynsa.branch_assignments;
create policy branch_assignments_authorised_read on nynsa.branch_assignments
for select to authenticated
using (nynsa.can_view_branch_assignment(business_id, branch_id, membership_id));

drop policy if exists audit_member on nynsa.audit_events;
create policy audit_member on nynsa.audit_events for select to authenticated
using (
  nynsa.touch_current_session()
  and exists (
    select 1 from nynsa.profiles p
    where p.id = auth.uid() and not p.disabled
  )
  and (
    actor_id = auth.uid()
  or (
    business_id is not null
    and branch_id is not null
    and (
      nynsa.has_permission(business_id, branch_id, 'audit.view')
      or nynsa.has_permission(business_id, branch_id, 'staff.suspend')
    )
  )
  or (
    business_id is not null
    and branch_id is null
    and nynsa.has_permission(business_id, null, 'team.manage')
  )
  )
);

drop policy if exists entitlements_member on nynsa.business_entitlements;
create policy entitlements_member on nynsa.business_entitlements for select to authenticated
using (nynsa.can_access_business(business_id));
drop policy if exists entitlements_owner_insert on nynsa.business_entitlements;

drop policy if exists subscriptions_member on nynsa.subscriptions;
create policy subscriptions_owner on nynsa.subscriptions for select to authenticated
using (nynsa.can_manage_billing(business_id));

drop policy if exists invoices_member on nynsa.invoices;
create policy invoices_owner on nynsa.invoices for select to authenticated
using (nynsa.can_manage_billing(business_id));

drop policy if exists support_member on nynsa.support_access_grants;
create policy support_member on nynsa.support_access_grants for select to authenticated
using (
  (
    requester_user_id = auth.uid()
    and nynsa.touch_current_session()
    and exists (
      select 1 from nynsa.profiles p
      where p.id = auth.uid() and not p.disabled
    )
  )
  or (
    business_id is not null
    and nynsa.has_permission(business_id, null, 'team.manage')
  )
);

drop policy if exists retail_metadata_member on nynsa.retailos_legacy_metadata;
create policy retail_metadata_member on nynsa.retailos_legacy_metadata for select to authenticated
using (nynsa.can_access_business(business_id));

create or replace function nynsa.resolve_staff_email(
  p_business_uid text,
  p_staff_id text
)
returns text
language sql
stable
security definer
set search_path = ''
as $$
  select case when pg_catalog.count(*) = 1 then pg_catalog.min(u.email) else null end
  from nynsa.businesses b
  join nynsa.memberships m on m.business_id = b.id
  join nynsa.profiles p on p.id = m.user_id
  join auth.users u on u.id = m.user_id
  join nynsa.subscriptions s on s.business_id = b.id
  where (p_business_uid is null or b.business_uid = p_business_uid)
    and b.status = 'ACTIVE'
    and s.state = 'ACTIVE'
    and m.staff_id = p_staff_id
    and m.status = 'ACTIVE'
    and p.disabled = false
    and (p_staff_id ~ '^[0-9]{10}$')
    and pg_catalog.left(p_staff_id, 4) = pg_catalog.left(b.business_uid, 4)
  group by m.staff_id
$$;

create or replace function nynsa.is_signin_rate_limited(
  p_account_hash text,
  p_ip_hash text
)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select (
    select count(*) >= 5
    from nynsa.auth_signin_attempts a
    where a.result = 'FAILURE'
      and a.account_hash = p_account_hash
      and a.created_at >= now() - interval '15 minutes'
  ) or (
    select count(*) >= 20
    from nynsa.auth_signin_attempts a
    where a.result = 'FAILURE'
      and a.ip_hash = p_ip_hash
      and a.created_at >= now() - interval '15 minutes'
  )
$$;

create or replace function nynsa.record_auth_event(p_event jsonb)
returns uuid
language plpgsql
volatile
security definer
set search_path = ''
as $$
declare
  v_event_id uuid;
  v_account_hash text := p_event->>'account_hash';
  v_ip_hash text := p_event->>'ip_hash';
  v_result text := coalesce(p_event->>'result', 'FAILURE');
begin
  if v_result not in ('SUCCESS', 'FAILURE', 'REFUSED') then
    raise exception 'Invalid authentication event result';
  end if;
  if v_account_hash is null or v_ip_hash is null then
    raise exception 'Authentication event hashes are required';
  end if;

  insert into nynsa.audit_events (
    actor_id, business_id, branch_id, action, resource_type, resource_id,
    metadata, source_ip, device, result
  ) values (
    nullif(p_event->>'actor_id', '')::uuid,
    nullif(p_event->>'business_id', '')::uuid,
    nullif(p_event->>'branch_id', '')::uuid,
    coalesce(p_event->>'action', 'authentication.sign_in'),
    'authentication',
    nullif(p_event->>'actor_id', ''),
    coalesce(p_event->'metadata', '{}'::jsonb),
    nullif(p_event->>'source_ip', '')::inet,
    nullif(pg_catalog.left(p_event->>'device', 500), ''),
    v_result
  )
  returning id into v_event_id;

  if v_result in ('SUCCESS', 'FAILURE') then
    insert into nynsa.auth_signin_attempts (account_hash, ip_hash, result)
    values (v_account_hash, v_ip_hash, v_result);
  end if;

  return v_event_id;
end;
$$;

create or replace function nynsa.complete_password_change(p_user_id uuid)
returns boolean
language plpgsql
volatile
security definer
set search_path = ''
as $$
begin
  update nynsa.profiles
  set must_change_password = false,
      updated_at = now()
  where id = p_user_id;
  if not found then
    raise exception 'Profile not found';
  end if;

  update nynsa.memberships
  set must_change_password = false,
      updated_at = now()
  where user_id = p_user_id;
  return true;
end;
$$;

alter function nynsa.approve_application(uuid) security definer;
alter function nynsa.approve_application(uuid) set search_path to pg_catalog;
alter function nynsa.revoke_business_invitation(uuid) security definer;
alter function nynsa.revoke_business_invitation(uuid) set search_path to pg_catalog;
alter function nynsa.create_business_invitation(uuid, text, text, text, text) security definer;
alter function nynsa.accept_business_invitation(text) security definer;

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
    'alter function nynsa.create_business_invitation(uuid, text, text, text, text) set search_path to pg_catalog, %I',
    v_crypto_schema
  );
  execute pg_catalog.format(
    'alter function nynsa.accept_business_invitation(text) set search_path to pg_catalog, %I',
    v_crypto_schema
  );
end;
$$;

revoke all on function nynsa.resolve_staff_email(text, text) from public, anon, authenticated;
grant execute on function nynsa.resolve_staff_email(text, text) to service_role;
revoke all on function nynsa.next_business_uid() from public, anon, authenticated;
grant execute on function nynsa.next_business_uid() to service_role;
revoke all on function nynsa.record_auth_event(jsonb) from public, anon, authenticated;
grant execute on function nynsa.record_auth_event(jsonb) to service_role;
revoke all on function nynsa.complete_password_change(uuid) from public, anon, authenticated;
grant execute on function nynsa.complete_password_change(uuid) to service_role;
revoke all on function nynsa.is_signin_rate_limited(text, text) from public, anon, authenticated;
grant execute on function nynsa.is_signin_rate_limited(text, text) to service_role;
revoke all on function nynsa.touch_current_session() from public, anon;
grant execute on function nynsa.touch_current_session() to authenticated;
revoke all on function nynsa.is_active_session(uuid, uuid) from public, anon;
grant execute on function nynsa.is_active_session(uuid, uuid) to authenticated;
revoke all on function nynsa.can_access_branch(uuid, uuid) from public, anon;
grant execute on function nynsa.can_access_branch(uuid, uuid) to authenticated;
revoke all on function nynsa.can_access_business(uuid) from public, anon;
grant execute on function nynsa.can_access_business(uuid) to authenticated;
revoke all on function nynsa.has_permission(uuid, uuid, text) from public, anon;
grant execute on function nynsa.has_permission(uuid, uuid, text) to authenticated;
revoke all on function nynsa.can_view_branch_assignment(uuid, uuid, uuid) from public, anon;
grant execute on function nynsa.can_view_branch_assignment(uuid, uuid, uuid) to authenticated;
revoke all on function nynsa.can_view_own_membership(uuid) from public, anon;
grant execute on function nynsa.can_view_own_membership(uuid) to authenticated;
revoke all on function nynsa.can_view_own_branch(uuid, uuid) from public, anon;
grant execute on function nynsa.can_view_own_branch(uuid, uuid) to authenticated;
revoke all on function nynsa.can_manage_billing(uuid) from public, anon;
grant execute on function nynsa.can_manage_billing(uuid) to authenticated;
revoke all on function nynsa.is_business_subscription_active(uuid) from public, anon;
grant execute on function nynsa.is_business_subscription_active(uuid) to authenticated;
revoke all on function nynsa.is_platform_admin() from public, anon;
grant execute on function nynsa.is_platform_admin() to authenticated;
revoke all on function nynsa.is_platform_ceo() from public, anon;
grant execute on function nynsa.is_platform_ceo() to authenticated;

revoke all on nynsa.session_activity, nynsa.auth_signin_attempts from anon, authenticated;
revoke insert, update, delete, truncate on nynsa.audit_events from anon, authenticated, service_role;
revoke insert on nynsa.business_entitlements from authenticated;
grant select on nynsa.branches, nynsa.branch_assignments to authenticated;
grant select on nynsa.audit_events to authenticated;
grant insert on nynsa.audit_events to service_role;
grant usage on schema nynsa to service_role;
revoke all on sequence nynsa.business_uid_prefix_seq from public, anon, authenticated;
grant usage, select on sequence nynsa.business_uid_prefix_seq to service_role;

notify pgrst, 'reload config';
