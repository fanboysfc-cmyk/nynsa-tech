create extension if not exists pgcrypto;

create schema if not authorization postgres;
create sequence if not exists nynsa.business_public_id_seq start 124;

do $$ begin
  create type nynsa.application_status as enum (
    'SUBMITTED','UNDER_REVIEW','INFORMATION_REQUESTED','APPROVED','REJECTED'
  );
exception when duplicate_object then null;
end $$;

do $$ begin
  create type nynsa.product_status as enum (
    'PLANNED','IN_DEVELOPMENT','AVAILABLE','MAINTENANCE','DISABLED','RETIRED'
  );
exception when duplicate_object then null;
end $$;

do $$ begin
  create type nynsa.subscription_state as enum (
    'PENDING','ACTIVE','RENEWAL_DUE','GRACE_PERIOD','SUSPENDED','CANCELLED'
  );
exception when duplicate_object then null;
end $$;

do $$ begin
  create type nynsa.payment_state as enum (
    'PENDING','SUCCESSFUL','FAILED','REFUNDED','REVERSED'
  );
exception when duplicate_object then null;
end $$;

create table if not exists nynsa.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text,
  email_verified boolean not null default false,
  disabled boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists nynsa.platform_admins (
  user_id uuid primary key references auth.users(id) on delete cascade,
  is_active boolean not null default true,
  position text,
  destination text,
  granted_by uuid references auth.users(id),
  granted_at timestamptz not null default now()
);

create table if not exists nynsa.businesses (
  id uuid primary key default gen_random_uuid(),
  public_id text unique,
  display_name text not null,
  legal_name text,
  registration_number text,
  contact_email text,
  contact_phone text,
  business_category text,
  country text not null default 'Ghana',
  currency text not null default 'GHS',
  status text not null default 'ACTIVE'
    check (status in ('PENDING','ACTIVE','SUSPENDED','CLOSED')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists nynsa.business_applications (
  id uuid primary key default gen_random_uuid(),
  applicant_id uuid not null references auth.users(id),
  business_name text not null,
  business_category text,
  contact_email text,
  contact_phone text,
  country text not null default 'Ghana',
  requested_products text[] not null default '{}',
  registration_details jsonb not null default '{}'::jsonb,
  status nynsa.application_status not null default 'SUBMITTED',
  review_notes text,
  reviewed_by uuid references auth.users(id),
  submitted_at timestamptz not null default now(),
  reviewed_at timestamptz,
  approved_business_id uuid references nynsa.businesses(id),
  unique (applicant_id, business_name)
);

create table if not exists nynsa.roles (
  key text primary key,
  name text not null,
  description text
);

insert into nynsa.roles(key,name) values
  ('nynsa_tech_admin','NYNSA TECH Admin'),
  ('owner','Business Owner'),
  ('manager','Business Manager'),
  ('receptionist','Receptionist'),
  ('accountant','Accountant')
on conflict(key) do nothing;

create table if not exists nynsa.permissions (
  key text primary key,
  description text not null
);

create table if not exists nynsa.role_permissions (
  role_key text not null references nynsa.roles(key) on delete cascade,
  permission_key text not null references nynsa.permissions(key) on delete cascade,
  primary key(role_key,permission_key)
);

create table if not exists nynsa.memberships (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete restrict,
  user_id uuid not null references auth.users(id) on delete cascade,
  role_key text not null references nynsa.roles(key),
  username text,
  status text not null default 'ACTIVE'
    check (status in ('INVITED','PENDING','ACTIVE','SUSPENDED','REMOVED')),
  invited_by uuid references auth.users(id),
  invited_at timestamptz,
  accepted_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(business_id,user_id)
);

create table if not exists nynsa.business_invitations (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete cascade,
  created_by uuid not null references auth.users(id),
  employee_name text not null,
  email text not null,
  username text not null,
  role_key text not null references nynsa.roles(key),
  token_hash text unique not null,
  expires_at timestamptz not null,
  accepted_at timestamptz,
  revoked_at timestamptz,
  used_by uuid references auth.users(id),
  created_at timestamptz not null default now()
);

create table if not exists nynsa.membership_permission_overrides (
  membership_id uuid not null references nynsa.memberships(id) on delete cascade,
  permission_key text not null references nynsa.permissions(key) on delete cascade,
  effect text not null check (effect in ('ALLOW','DENY')),
  created_by uuid references auth.users(id),
  created_at timestamptz not null default now(),
  primary key(membership_id,permission_key)
);

create table if not exists nynsa.products (
  id uuid primary key default gen_random_uuid(),
  key text unique not null,
  name text not null,
  description text,
  category text,
  status nynsa.product_status not null default 'PLANNED',
  availability_metadata jsonb not null default '{}'::jsonb,
  version text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

insert into nynsa.products(key,name,description,status) values
  ('retailos','RetailOS','Retail operations, inventory and POS','IN_DEVELOPMENT'),
  ('nynsa-ai','NYNSA AI','AI products and business automation','IN_DEVELOPMENT'),
  ('nynsa-web','NYNSA Web','Web development products and services','PLANNED'),
  ('nynsa-systems','NYNSA Systems','Business systems and workflow automation','PLANNED'),
  ('nynsa-robotics','NYNSA Robotics','Robotics and physical engineering','PLANNED')
on conflict(key) do nothing;

create table if not exists nynsa.plans (
  id uuid primary key default gen_random_uuid(),
  key text unique not null,
  name text not null,
  description text,
  price numeric(12,2) not null check (price >= 0),
  currency text not null default 'GHS',
  interval text not null check (interval in ('MONTHLY','QUARTERLY','ANNUAL')),
  grace_period_days integer not null default 7 check (grace_period_days >= 0),
  status text not null default 'ACTIVE'
    check (status in ('DRAFT','ACTIVE','RETIRED')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists nynsa.plan_entitlements (
  plan_id uuid not null references nynsa.plans(id) on delete cascade,
  product_id uuid not null references nynsa.products(id) on delete cascade,
  primary key(plan_id,product_id)
);

create table if not exists nynsa.business_entitlements (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete cascade,
  product_id uuid not null references nynsa.products(id) on delete cascade,
  status text not null default 'ACTIVE'
    check (status in ('ACTIVE','SUSPENDED','REVOKED','EXPIRED')),
  starts_at timestamptz not null default now(),
  expires_at timestamptz,
  created_at timestamptz not null default now(),
  unique(business_id,product_id)
);

create table if not exists nynsa.subscriptions (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete restrict,
  plan_id uuid not null references nynsa.plans(id),
  state nynsa.subscription_state not null default 'PENDING',
  current_period_start timestamptz,
  current_period_end timestamptz,
  grace_period_end timestamptz,
  cancelled_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(business_id)
);

create table if not exists nynsa.invoices (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete restrict,
  subscription_id uuid not null references nynsa.subscriptions(id) on delete restrict,
  invoice_number text unique not null,
  amount numeric(12,2) not null check (amount >= 0),
  currency text not null default 'GHS',
  due_at timestamptz,
  billing_period_start timestamptz,
  billing_period_end timestamptz,
  status nynsa.payment_state not null default 'PENDING',
  created_at timestamptz not null default now()
);

create table if not exists nynsa.payment_attempts (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete restrict,
  invoice_id uuid not null references nynsa.invoices(id) on delete restrict,
  provider text not null,
  provider_reference text,
  amount numeric(12,2) not null check (amount >= 0),
  currency text not null default 'GHS',
  state nynsa.payment_state not null default 'PENDING',
  idempotency_key text not null,
  created_at timestamptz not null default now(),
  unique(invoice_id,idempotency_key)
);

create table if not exists nynsa.payment_events (
  id uuid primary key default gen_random_uuid(),
  payment_attempt_id uuid not null references nynsa.payment_attempts(id) on delete restrict,
  provider_event_id text,
  event_type text not null,
  payload jsonb not null,
  signature_valid boolean,
  processed_at timestamptz,
  created_at timestamptz not null default now(),
  unique(provider_event_id)
);

create table if not exists nynsa.notification_outbox (
  id uuid primary key default gen_random_uuid(),
  business_id uuid references nynsa.businesses(id) on delete cascade,
  recipient_user_id uuid references auth.users(id) on delete cascade,
  event_type text not null,
  payload jsonb not null default '{}'::jsonb,
  status text not null default 'PENDING'
    check (status in ('PENDING','PROCESSING','DELIVERED','FAILED','CANCELLED')),
  attempt_count integer not null default 0,
  next_attempt_at timestamptz,
  delivered_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists nynsa.support_access_grants (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references nynsa.businesses(id) on delete cascade,
  requester_user_id uuid not null references auth.users(id),
  supporter_user_id uuid references auth.users(id),
  reason text not null,
  approved_scope text not null,
  owner_consent boolean not null default false,
  status text not null default 'REQUESTED'
    check (status in ('REQUESTED','APPROVED','DENIED','REVOKED','EXPIRED')),
  expires_at timestamptz,
  approved_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists nynsa.audit_events (
  id uuid primary key default gen_random_uuid(),
  actor_id uuid references auth.users(id),
  business_id uuid references nynsa.businesses(id) on delete set null,
  action text not null,
  resource_type text,
  resource_id text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists nynsa.retailos_legacy_metadata (
  business_id uuid primary key references nynsa.businesses(id) on delete cascade,
  legacy_project_ref text not null,
  legacy_business_id uuid,
  mapping_status text not null default 'UNVERIFIED'
    check (mapping_status in ('UNVERIFIED','MAPPED','BLOCKED')),
  verified_at timestamptz,
  notes text,
  created_at timestamptz not null default now()
);

create index if not exists idx_memberships_user on nynsa.memberships(user_id);
create index if not exists idx_memberships_business on nynsa.memberships(business_id);
create index if not exists idx_applications_status on nynsa.business_applications(status);
create index if not exists idx_entitlements_business on nynsa.business_entitlements(business_id);
create index if not exists idx_subscriptions_business on nynsa.subscriptions(business_id);
create index if not exists idx_invoices_business on nynsa.invoices(business_id);
create index if not exists idx_payment_attempt_invoice on nynsa.payment_attempts(invoice_id);
create index if not exists idx_notification_status on nynsa.notification_outbox(status,next_attempt_at);
create index if not exists idx_support_business on nynsa.support_access_grants(business_id);
create index if not exists idx_audit_business on nynsa.audit_events(business_id);

create or replace function nynsa.is_platform_admin()
returns boolean language sql stable
set search_path = ''
as $$ select exists (
  select 1 from nynsa.platform_admins p
  where p.user_id = auth.uid() and p.is_active
) $$;

create or replace function nynsa.is_member(p_business_id uuid)
returns boolean language sql stable
set search_path = ''
as $$ select exists (
  select 1 from nynsa.memberships m
  where m.business_id = p_business_id
    and m.user_id = auth.uid()
    and m.status = 'ACTIVE'
) $$;

create or replace function nynsa.has_role(p_business_id uuid,p_role text)
returns boolean language sql stable
set search_path = ''
as $$ select exists (
  select 1 from nynsa.memberships m
  where m.business_id = p_business_id
    and m.user_id = auth.uid()
    and m.status = 'ACTIVE'
    and m.role_key = p_role
) $$;

create or replace function nynsa.approve_application(p_application_id uuid)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_application nynsa.business_applications%rowtype;
  v_business_id uuid;
  v_membership_id uuid;
  v_product_key text;
  v_product_id uuid;
begin
  if not nynsa.is_platform_admin() then
    raise exception 'platform admin permission required';
  end if;

  select * into v_application
  from nynsa.business_applications
  where id = p_application_id
  for update;

  if not found then
    raise exception 'application not found';
  end if;
  if v_application.status = 'APPROVED' then
    return jsonb_build_object(
      'application_id', v_application.id,
      'business_id', v_application.approved_business_id,
      'idempotent', true
    );
  end if;
  if v_application.status not in ('SUBMITTED','UNDER_REVIEW','INFORMATION_REQUESTED') then
    raise exception 'application cannot be approved';
  end if;

  insert into nynsa.businesses(display_name,business_category,contact_email,contact_phone,country,public_id)
  values (
    v_application.business_name,
    v_application.business_category,
    v_application.contact_email,
    v_application.contact_phone,
    v_application.country,
    'NYN-BIZ-' || lpad(nextval('nynsa.business_public_id_seq')::text,6,'0')
  )
  on conflict do nothing
  returning id into v_business_id;

  if v_business_id is null then
    raise exception 'business provisioning conflict';
  end if;

  insert into nynsa.memberships(business_id,user_id,role_key,status,username,accepted_at)
  values (v_business_id,v_application.applicant_id,'owner','ACTIVE','owner',now())
  on conflict(business_id,user_id) do update set role_key='owner',status='ACTIVE',username='owner'
  returning id into v_membership_id;

  foreach v_product_key in array coalesce(v_application.requested_products,'{}')
  loop
    select id into v_product_id from nynsa.products where key=v_product_key;
    if v_product_id is not null then
      insert into nynsa.business_entitlements(business_id,product_id,status)
      values(v_business_id,v_product_id,'ACTIVE')
      on conflict(business_id,product_id) do update set status='ACTIVE';
    end if;
  end loop;

  update nynsa.business_applications
  set status='APPROVED',
      reviewed_by=auth.uid(),
      reviewed_at=now(),
      approved_business_id=v_business_id
  where id=p_application_id;

  insert into nynsa.audit_events(actor_id,business_id,action,resource_type,resource_id,metadata)
  values(auth.uid(),v_business_id,'business_application.approved','business_application',p_application_id::text,
         jsonb_build_object('membership_id',v_membership_id));

  return jsonb_build_object(
    'application_id',p_application_id,
    'business_id',v_business_id,
    'membership_id',v_membership_id,
    'idempotent',false
  );
end;
$$;

create or replace function nynsa.revoke_business_invitation(p_invitation_id uuid)
returns void
language plpgsql
security invoker
set search_path = ''
as $$
declare v_business_id uuid;
begin
  select business_id into v_business_id
  from nynsa.business_invitations
  where id=p_invitation_id
  for update;
  if not found then raise exception 'invitation not found'; end if;
  if not nynsa.has_role(v_business_id,'owner') then
    raise exception 'business owner permission required';
  end if;
  update nynsa.business_invitations
  set revoked_at=now()
  where id=p_invitation_id and accepted_at is null and revoked_at is null;
  insert into nynsa.audit_events(actor_id,business_id,action,resource_type,resource_id,metadata)
  values(auth.uid(),v_business_id,'business_invitation.revoked','business_invitation',
         p_invitation_id::text,'{}'::jsonb);
end;
$$;

create or replace function nynsa.create_business_invitation(
  p_business_id uuid,
  p_employee_name text,
  p_email text,
  p_username text,
  p_role_key text
) returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_token text := encode(gen_random_bytes(32),'hex');
  v_hash text := encode(digest(v_token,'sha256'),'hex');
  v_id uuid;
begin
  if not nynsa.has_role(p_business_id,'owner') then
    raise exception 'business owner permission required';
  end if;
  if p_role_key not in ('manager','receptionist','accountant') then
    raise exception 'invalid employee role';
  end if;
  insert into nynsa.business_invitations(
    business_id,created_by,employee_name,email,username,role_key,token_hash,expires_at
  ) values (
    p_business_id,auth.uid(),btrim(p_employee_name),lower(btrim(p_email)),lower(btrim(p_username)),
    p_role_key,v_hash,now()+interval '7 days'
  ) returning id into v_id;
  insert into nynsa.audit_events(actor_id,business_id,action,resource_type,resource_id,metadata)
  values(auth.uid(),p_business_id,'business_invitation.created','business_invitation',v_id::text,
         jsonb_build_object('email',lower(btrim(p_email)),'role_key',p_role_key));
  return jsonb_build_object('id',v_id,'invitation_token',v_token,'expires_at',now()+interval '7 days');
end;
$$;

create or replace function nynsa.accept_business_invitation(p_invitation_token text)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_hash text := encode(digest(p_invitation_token,'sha256'),'hex');
  v_invitation nynsa.business_invitations%rowtype;
  v_membership_id uuid;
begin
  select * into v_invitation
  from nynsa.business_invitations
  where token_hash=v_hash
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
  if lower(coalesce(auth.jwt()->>'email','')) <> lower(v_invitation.email) then
    raise exception 'invitation email mismatch';
  end if;
  insert into nynsa.memberships(
    business_id,user_id,role_key,status,username,accepted_at
  ) values (
    v_invitation.business_id,auth.uid(),v_invitation.role_key,'ACTIVE',
    v_invitation.username,now()
  )
  on conflict(business_id,user_id) do update
    set role_key=excluded.role_key,status='ACTIVE',username=excluded.username,accepted_at=now()
  returning id into v_membership_id;
  update nynsa.business_invitations
  set accepted_at=now(),used_by=auth.uid()
  where id=v_invitation.id;
  insert into nynsa.audit_events(actor_id,business_id,action,resource_type,resource_id,metadata)
  values(auth.uid(),v_invitation.business_id,'business_invitation.accepted','business_invitation',
         v_invitation.id::text,jsonb_build_object('role_key',v_invitation.role_key));
  return jsonb_build_object(
    'business_id',v_invitation.business_id,
    'membership_id',v_membership_id,
    'role_key',v_invitation.role_key
  );
end;
$$;

alter table nynsa.profiles enable row level security;
alter table nynsa.platform_admins enable row level security;
alter table nynsa.businesses enable row level security;
alter table nynsa.business_applications enable row level security;
alter table nynsa.memberships enable row level security;
alter table nynsa.business_invitations enable row level security;
alter table nynsa.membership_permission_overrides enable row level security;
alter table nynsa.products enable row level security;
alter table nynsa.plans enable row level security;
alter table nynsa.plan_entitlements enable row level security;
alter table nynsa.business_entitlements enable row level security;
alter table nynsa.subscriptions enable row level security;
alter table nynsa.invoices enable row level security;
alter table nynsa.payment_attempts enable row level security;
alter table nynsa.payment_events enable row level security;
alter table nynsa.notification_outbox enable row level security;
alter table nynsa.support_access_grants enable row level security;
alter table nynsa.audit_events enable row level security;
alter table nynsa.retailos_legacy_metadata enable row level security;

create policy profiles_self on nynsa.profiles for select to authenticated
using (id = auth.uid());

create policy platform_admin_self on nynsa.platform_admins for select to authenticated
using (user_id = auth.uid() or nynsa.is_platform_admin());

create policy businesses_member on nynsa.businesses for select to authenticated
using (nynsa.is_member(id));

create policy applications_owner on nynsa.business_applications for select to authenticated
using (applicant_id = auth.uid() or nynsa.is_platform_admin());

create policy applications_insert on nynsa.business_applications for insert to authenticated
with check (applicant_id = auth.uid());

create policy memberships_member on nynsa.memberships for select to authenticated
using (nynsa.is_member(business_id) or user_id = auth.uid());

create policy invitations_owner on nynsa.business_invitations for select to authenticated
using (nynsa.has_role(business_id,'owner') or created_by = auth.uid());

create policy entitlements_member on nynsa.business_entitlements for select to authenticated
using (nynsa.is_member(business_id));

create policy entitlements_owner_insert on nynsa.business_entitlements for insert to authenticated
with check (nynsa.has_role(business_id,'owner'));

create policy subscriptions_member on nynsa.subscriptions for select to authenticated
using (nynsa.is_member(business_id));

create policy invoices_member on nynsa.invoices for select to authenticated
using (nynsa.is_member(business_id));

create policy notification_self on nynsa.notification_outbox for select to authenticated
using (recipient_user_id = auth.uid());

create policy support_member on nynsa.support_access_grants for select to authenticated
using (nynsa.is_member(business_id) or requester_user_id = auth.uid());

create policy audit_member on nynsa.audit_events for select to authenticated
using (nynsa.is_member(business_id));

create policy retail_metadata_member on nynsa.retailos_legacy_metadata for select to authenticated
using (nynsa.is_member(business_id));

revoke all on all tables in schema nynsa from anon,authenticated;
grant usage on schema nynsa to anon,authenticated;

grant select on
  nynsa.profiles,nynsa.platform_admins,nynsa.businesses,nynsa.business_applications,nynsa.memberships,
  nynsa.products,nynsa.plans,nynsa.plan_entitlements,nynsa.business_entitlements,
  nynsa.subscriptions,nynsa.invoices,nynsa.notification_outbox,nynsa.support_access_grants,
  nynsa.audit_events,nynsa.retailos_legacy_metadata
to authenticated;

grant insert on nynsa.business_applications to authenticated;
grant insert on nynsa.business_entitlements to authenticated;
grant select on nynsa.business_invitations to authenticated;
revoke all on function nynsa.approve_application(uuid) from public,anon;
grant execute on function nynsa.approve_application(uuid) to authenticated;
revoke all on function nynsa.create_business_invitation(uuid,text,text,text,text) from public,anon;
grant execute on function nynsa.create_business_invitation(uuid,text,text,text,text) to authenticated;
revoke all on function nynsa.accept_business_invitation(text) from public,anon;
grant execute on function nynsa.accept_business_invitation(text) to authenticated;
revoke all on function nynsa.revoke_business_invitation(uuid) from public,anon;
grant execute on function nynsa.revoke_business_invitation(uuid) to authenticated;
