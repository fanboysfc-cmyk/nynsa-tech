begin;
create extension if not exists pgtap;

insert into auth.users(id,email) values
  ('10000000-0000-0000-0000-000000000001','tenant-a@example.com'),
  ('10000000-0000-0000-0000-000000000002','tenant-b@example.com'),
  ('10000000-0000-0000-0000-000000000003','manager-a@example.com'),
  ('10000000-0000-0000-0000-000000000004','staff-a@example.com'),
  ('10000000-0000-0000-0000-000000000005','manager-b@example.com')
on conflict(id) do update set email=excluded.email;

insert into nynsa.profiles(id,display_name,email_verified,disabled)
select id,email,true,false
from auth.users
where id between '10000000-0000-0000-0000-000000000001'::uuid
  and '10000000-0000-0000-0000-000000000005'::uuid
on conflict(id) do update set disabled=false;

insert into nynsa.businesses(id,public_id,business_uid,display_name)
values
  ('20000000-0000-0000-0000-000000000001','NYN-BIZ-000001','1111000001','Tenant A'),
  ('20000000-0000-0000-0000-000000000002','NYN-BIZ-000002','2222000001','Tenant B')
on conflict(id) do update
set business_uid=excluded.business_uid,display_name=excluded.display_name;

insert into nynsa.plans(id,key,name,price,currency,interval)
values ('90000000-0000-0000-0000-000000000001','rls-test','RLS test',0,'GHS','MONTHLY')
on conflict(key) do nothing;

insert into nynsa.subscriptions(id,business_id,plan_id,state)
select
  case when b.business_uid like '1111%' then '40000000-0000-0000-0000-000000000001'::uuid
       else '40000000-0000-0000-0000-000000000002'::uuid end,
  b.id,
  (select id from nynsa.plans where key='rls-test'),
  'ACTIVE'
from nynsa.businesses b
where b.business_uid in ('1111000001','2222000001')
on conflict(business_id) do update set state='ACTIVE';

insert into nynsa.branches(id,business_id,name,status,is_head_office)
values
  ('50000000-0000-0000-0000-000000000002','20000000-0000-0000-0000-000000000001','Branch Two','ACTIVE',false),
  ('50000000-0000-0000-0000-000000000003','20000000-0000-0000-0000-000000000001','Branch Three','ACTIVE',false)
on conflict(id) do update set status='ACTIVE';

insert into nynsa.memberships(id,business_id,user_id,role_key,status,username,staff_id)
values
  ('30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000001','owner','ACTIVE','owner-a',null),
  ('30000000-0000-0000-0000-000000000002','20000000-0000-0000-0000-000000000002','10000000-0000-0000-0000-000000000002','owner','ACTIVE','owner-b',null),
  ('30000000-0000-0000-0000-000000000003','20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000003','manager','ACTIVE','manager-a','1111000002'),
  ('30000000-0000-0000-0000-000000000004','20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000004','staff','ACTIVE','staff-a','1111000001'),
  ('30000000-0000-0000-0000-000000000005','20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000005','manager','ACTIVE','manager-b','1111000003')
on conflict(business_id,user_id) do update set status='ACTIVE';

insert into nynsa.branch_assignments(business_id,membership_id,branch_id,role_key,status)
values
  ('20000000-0000-0000-0000-000000000001','30000000-0000-0000-0000-000000000003','50000000-0000-0000-0000-000000000002','manager','ACTIVE'),
  ('20000000-0000-0000-0000-000000000001','30000000-0000-0000-0000-000000000004','50000000-0000-0000-0000-000000000002','staff','ACTIVE')
on conflict(membership_id,branch_id) do update set status='ACTIVE',role_key=excluded.role_key;

create or replace function nynsa.touch_current_session()
returns boolean
language sql
volatile
security definer
set search_path = ''
as $$ select true $$;

select no_plan();

select has_table('nynsa','branches','branch table exists');
select has_table('nynsa','branch_assignments','branch assignments table exists');
select has_table('nynsa','session_activity','session activity table exists');
select has_table('nynsa','auth_signin_attempts','sign-in attempt table exists');
select ok(has_schema_privilege('service_role','nynsa','USAGE'),'server role can invoke the platform API schema');
select ok(
  has_table_privilege('service_role','nynsa.products','SELECT'),
  'server role can read the global product catalog for readiness checks'
);
set local role service_role;
select is(
  nynsa.resolve_staff_email(null,'1111000001'),
  'staff-a@example.com',
  'staff ID resolves its account without a business UID'
);
reset role;
select has_column('nynsa','businesses','business_uid','business UID is persisted as text');
select has_column('nynsa','memberships','staff_id','staff ID is persisted as text');
select has_column('nynsa','audit_events','branch_id','audit events are branch-scoped');
select ok(exists (
  select 1 from pg_policies
  where schemaname = 'nynsa' and tablename = 'businesses'
    and policyname = 'businesses_member'
), 'business membership policy exists');
select ok(exists (
  select 1 from pg_policies
  where schemaname = 'nynsa' and tablename = 'memberships'
    and policyname = 'memberships_member'
), 'membership visibility policy exists');
select ok(exists (
  select 1 from pg_policies
  where schemaname = 'nynsa' and tablename = 'branches'
    and policyname = 'branches_member'
), 'branch isolation policy exists');
select ok(exists (
  select 1 from pg_policies
  where schemaname = 'nynsa' and tablename = 'branch_assignments'
    and policyname = 'branch_assignments_authorised_read'
), 'assignment visibility policy exists');
select ok(exists (
  select 1 from pg_policies
  where schemaname = 'nynsa' and tablename = 'audit_events'
    and policyname = 'audit_member'
), 'audit visibility policy exists');
select is((
  select count(*)::int
  from pg_class c join pg_namespace n on n.oid=c.relnamespace
  where n.nspname='nynsa' and c.relkind='r' and c.relrowsecurity
), 23, 'all platform tables enable RLS');
select is_empty(
  $$
  select 1 from information_schema.role_table_grants
  where table_schema='nynsa' and grantee='anon'
  $$,
  'anon has no platform table grants'
);
select is_empty(
  $$
  select 1 from information_schema.role_table_grants
  where table_schema='nynsa'
    and grantee='authenticated'
    and table_name='audit_events'
    and privilege_type in ('INSERT','UPDATE','DELETE','TRUNCATE')
  $$,
  'authenticated users cannot modify audit events'
);
select is_empty(
  $$
  select 1 from information_schema.role_table_grants
  where table_schema='nynsa'
    and grantee='authenticated'
    and table_name='business_entitlements'
    and privilege_type='INSERT'
  $$,
  'users cannot grant themselves product entitlements'
);

set local role authenticated;
select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000001","role":"authenticated","aal":"aal2"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',true);
select is((select count(*)::int from nynsa.businesses),1,'owner sees only their business');
select is(
  (select count(*)::int from nynsa.branches where business_id='20000000-0000-0000-0000-000000000001'),
  3,
  'owner sees all branches in their business'
);
select lives_ok(
  $$select nynsa.create_business_invitation(
      '20000000-0000-0000-0000-000000000001',
      'Staff Test',
      'staff-test@example.com',
      'staff-test',
      'staff'
    )$$,
  'owner can invite branch staff'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000003","role":"authenticated","aal":"aal2"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000003',true);
select is(
  (select count(*)::int from nynsa.branches where business_id='20000000-0000-0000-0000-000000000001'),
  2,
  'manager sees only assigned branches'
);
select is(
  (select count(*)::int from nynsa.memberships where business_id='20000000-0000-0000-0000-000000000001'),
  2,
  'manager can see self and assigned staff but not owners or other managers'
);
select is(
  (select count(*)::int from nynsa.businesses where id='20000000-0000-0000-0000-000000000002'),
  0,
  'manager cannot read another business'
);
select throws_ok(
  $$select nynsa.create_business_invitation(
      '20000000-0000-0000-0000-000000000001',
      'Other Manager',
      'other-manager@example.com',
      'other-manager',
      'manager'
    )$$,
  'P0001',
  'business owner permission required',
  'manager cannot appoint managers'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000002","role":"authenticated","aal":"aal2"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000002',true);
select is(
  (select count(*)::int from nynsa.branches where business_id='20000000-0000-0000-0000-000000000002'),
  1,
  'second business owner sees only their own branch'
);

select * from finish();
rollback;
