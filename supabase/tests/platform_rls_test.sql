begin;
create extension if not exists pgtap;

insert into auth.users(id,email) values
  ('10000000-0000-0000-0000-000000000001','tenant-a@example.com'),
  ('10000000-0000-0000-0000-000000000002','tenant-b@example.com')
on conflict(id) do update set email=excluded.email;

insert into nynsa.businesses(id,public_id,display_name) values
  ('20000000-0000-0000-0000-000000000001','NYN-BIZ-000001','Tenant A'),
  ('20000000-0000-0000-0000-000000000002','NYN-BIZ-000002','Tenant B')
on conflict(id) do update set display_name=excluded.display_name;

insert into nynsa.memberships(id,business_id,user_id,role_key,status,username)
values
  ('30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000001','owner','ACTIVE','owner-a'),
  ('30000000-0000-0000-0000-000000000002','20000000-0000-0000-0000-000000000002','10000000-0000-0000-0000-000000000002','owner','ACTIVE','owner-b')
on conflict(business_id,user_id) do update set status='ACTIVE';

select plan(18);

select has_table('nynsa','businesses','businesses table exists');
select has_table('nynsa','memberships','memberships table exists');
select has_table('nynsa','business_applications','applications table exists');
select has_table('nynsa','subscriptions','subscriptions table exists');
select has_table('nynsa','business_entitlements','entitlements table exists');
select has_table('nynsa','audit_events','audit table exists');
select has_table('nynsa','support_access_grants','support grant table exists');
select has_table('nynsa','retailos_legacy_metadata','RetailOS metadata table exists');
select has_table('nynsa','platform_admins','platform admins table exists');
select has_table('nynsa','business_invitations','business invitations table exists');
select has_column('nynsa','businesses','public_id','business public ID exists');
select has_policy('nynsa','businesses','businesses_member','tenant member policy exists');
select has_policy('nynsa','memberships','memberships_member','membership read policy exists');
select has_policy('nynsa','business_applications','applications_insert','applicant insert policy exists');
select has_policy('nynsa','business_entitlements','entitlements_owner_insert','owner entitlement policy exists');
select is((
  select count(*)::int
  from pg_class c join pg_namespace n on n.oid=c.relnamespace
  where n.nspname='nynsa' and c.relkind='r'
    and c.relrowsecurity
), 15, 'protected tables enable RLS');
select is_empty(
  $$
  select 1
  from information_schema.role_table_grants
  where table_schema='nynsa' and grantee='anon'
  $$,
  'anon has no nynsa table grants'
);
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',true);
select is(
  (select count(*)::int from nynsa.businesses),
  1,
  'tenant A sees only tenant A businesses'
);

select * from finish();
rollback;
