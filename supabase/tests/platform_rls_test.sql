begin;
create extension if not exists pgtap;

select no_plan();

select ok(
  (select provolatile = 's'
   from pg_proc
   where oid = 'nynsa.touch_current_session()'::regprocedure),
  'the RLS session validator is safe in read-only transactions'
);
select ok(
  (select provolatile = 'v'
   from pg_proc
   where oid = 'nynsa.is_active_session(uuid,uuid)'::regprocedure)
  and has_function_privilege(
    'authenticated',
    'nynsa.record_current_session_activity()',
    'EXECUTE'
  )
  and not has_function_privilege(
    'anon',
    'nynsa.record_current_session_activity()',
    'EXECUTE'
  ),
  'session activity is recorded only through the authenticated write-capable check'
);

insert into auth.users(id,email) values
  ('10000000-0000-0000-0000-000000000001','tenant-a@example.com'),
  ('10000000-0000-0000-0000-000000000002','tenant-b@example.com'),
  ('10000000-0000-0000-0000-000000000003','manager-a@example.com'),
  ('10000000-0000-0000-0000-000000000004','staff-a@example.com'),
  ('10000000-0000-0000-0000-000000000005','manager-b@example.com'),
  ('10000000-0000-0000-0000-000000000006','cto-admin@example.com'),
  ('10000000-0000-0000-0000-000000000007','cfo-admin@example.com'),
  ('10000000-0000-0000-0000-000000000008','marketing-admin@example.com'),
  ('10000000-0000-0000-0000-000000000009','ceo-admin@example.com'),
  ('10000000-0000-0000-0000-000000000010','coo-admin@example.com'),
  ('10000000-0000-0000-0000-000000000011','duplicate-seat@example.com')
on conflict(id) do update set email=excluded.email;

insert into nynsa.profiles(id,display_name,email_verified,disabled)
select id,email,true,false
from auth.users
where id between '10000000-0000-0000-0000-000000000001'::uuid
  and '10000000-0000-0000-0000-000000000005'::uuid
on conflict(id) do update set disabled=false;

insert into nynsa.profiles(
  id, display_name, email_verified, disabled, must_change_password
)
select id, email, true, false, false
from auth.users
where id between '10000000-0000-0000-0000-000000000006'::uuid
  and '10000000-0000-0000-0000-000000000010'::uuid
on conflict(id) do update
set disabled=false, must_change_password=false;

insert into nynsa.platform_admins(user_id, position)
values
  ('10000000-0000-0000-0000-000000000006','CTO'),
  ('10000000-0000-0000-0000-000000000007','CFO'),
  ('10000000-0000-0000-0000-000000000008','Head of Marketing & Communications'),
  ('10000000-0000-0000-0000-000000000009','CEO'),
  ('10000000-0000-0000-0000-000000000010','COO')
on conflict(user_id) do update
set position=excluded.position, is_active=true;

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

insert into nynsa.invoices(
  business_id, subscription_id, invoice_number, amount, currency, status
)
values
  ('20000000-0000-0000-0000-000000000001','40000000-0000-0000-0000-000000000001','RLS-REV-GHS-PAID',1000,'GHS','SUCCESSFUL'),
  ('20000000-0000-0000-0000-000000000001','40000000-0000-0000-0000-000000000001','RLS-REV-USD-PAID',200,'USD','SUCCESSFUL'),
  ('20000000-0000-0000-0000-000000000001','40000000-0000-0000-0000-000000000001','RLS-REV-GHS-REVERSED',500,'GHS','REVERSED'),
  ('20000000-0000-0000-0000-000000000001','40000000-0000-0000-0000-000000000001','RLS-REV-USD-REFUNDED',200,'USD','REFUNDED')
on conflict(invoice_number) do update
set amount=excluded.amount, currency=excluded.currency, status=excluded.status;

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
stable
security definer
set search_path = ''
as $$ select true $$;
select has_table('nynsa','branches','branch table exists');
select has_table('nynsa','branch_assignments','branch assignments table exists');
select has_table('nynsa','session_activity','session activity table exists');
select has_table('nynsa','auth_signin_attempts','sign-in attempt table exists');
select has_table('nynsa','platform_admin_positions','administrator positions table exists');
select has_table('nynsa','platform_admin_bootstrap','administrator bootstrap state exists');
select has_table('nynsa','platform_announcements','administrator announcement drafts exist');
select has_table('nynsa','platform_admin_work_items','administrator work items exist');
select has_table('nynsa','platform_admin_campaign_metrics','campaign metrics exist');
select has_table('nynsa','platform_admin_financial_records','financial records exist');
select has_table('nynsa','platform_admin_notifications','administrator notifications exist');
select has_table('nynsa','platform_admin_audit','administrator audit records exist');
select ok(
  (select closed_at is null
     and started_at >= transaction_timestamp() - interval '10 minutes'
     and expires_at > transaction_timestamp()
     and expires_at - started_at = interval '24 hours'
   from nynsa.platform_admin_bootstrap
   where singleton),
  'deployment opens the remaining administrator setup window for 24 hours'
);
select is(
  (select sum(revenue_share_bps)::int from nynsa.platform_admin_positions),
  9800,
  'administrator allocations preserve the stated 2 percent company remainder'
);
select is(
  (select count(*)::int from nynsa.platform_admin_positions where revenue_share_bps=2375),
  4,
  'the four chief positions each receive 23.75 percent'
);
select is(
  (select revenue_share_bps::int
   from nynsa.platform_admin_positions
   where position='Head of Marketing & Communications'),
  300,
  'Marketing and Communications receives 3 percent'
);
select is(
  (select count(*)::int
   from pg_constraint
   where conrelid='nynsa.platform_admins'::regclass
     and conname='platform_admins_one_per_position'),
  1,
  'the database enforces one administrator per position'
);
select throws_ok(
  $$insert into nynsa.platform_admins(user_id,position)
    values('10000000-0000-0000-0000-000000000011','CTO')$$,
  '23505',
  'duplicate key value violates unique constraint "platform_admins_one_per_position"',
  'the database rejects a second administrator for the same position'
);
select has_column('nynsa','platform_admins','nynsa_id','platform administrator sign-in ID is persisted');
select has_index(
  'nynsa',
  'platform_admins',
  'platform_admins_nynsa_id_ci_unique',
  'administrator IDs are unique ignoring case'
);
select is(
  (select count(*)::int from nynsa.platform_admins
   where nynsa_id ~ '^NYN-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{4}$'),
  5,
  'each seeded administrator receives a generated NYNSA ID'
);
select is(
  (select count(distinct nynsa_id)::int from nynsa.platform_admins),
  5,
  'all generated administrator IDs are distinct'
);
select ok(
  has_function_privilege('service_role','nynsa.resolve_platform_admin_email(text)','EXECUTE')
  and not has_function_privilege('authenticated','nynsa.resolve_platform_admin_email(text)','EXECUTE')
  and has_function_privilege('service_role','nynsa.platform_admin_nynsa_id_for_user(uuid)','EXECUTE')
  and not has_function_privilege('authenticated','nynsa.platform_admin_nynsa_id_for_user(uuid)','EXECUTE'),
  'only the server role can resolve administrator identity data'
);
select ok(
  has_function_privilege('authenticated','nynsa.update_platform_admin_profile(text,text)','EXECUTE')
  and not has_function_privilege('anon','nynsa.update_platform_admin_profile(text,text)','EXECUTE'),
  'only authenticated users can invoke the protected profile update function'
);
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
select has_column('nynsa','profiles','username','global username is stored outside Auth metadata');
select has_index(
  'nynsa',
  'profiles',
  'profiles_username_ci_unique',
  'usernames have a case-insensitive unique index'
);
select ok(
  has_function_privilege('service_role','nynsa.resolve_username_email(text)','EXECUTE')
  and not has_function_privilege('authenticated','nynsa.resolve_username_email(text)','EXECUTE'),
  'only the server role can resolve usernames to Auth email addresses'
);
select has_column('nynsa','audit_events','branch_id','audit events are branch-scoped');
select ok(exists (
  select 1
  from pg_constraint c
  where c.conrelid = 'nynsa.audit_events'::regclass
    and c.conname = 'audit_events_actor_id_fkey'
    and pg_get_constraintdef(c.oid) ilike '%ON DELETE SET NULL%'
), 'deleting an auth user preserves audit events without the actor link');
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
select is(
  (select count(*)::int
   from pg_class c join pg_namespace n on n.oid=c.relnamespace
   where n.nspname='nynsa' and c.relkind='r' and c.relrowsecurity),
  31,
  'all tenant and administrator data tables enable RLS'
);
select is(
  (select count(*)::int
   from pg_class c join pg_namespace n on n.oid=c.relnamespace
   where n.nspname='nynsa'
     and c.relname = any(array[
       'platform_admin_work_items',
       'platform_admin_campaign_metrics',
       'platform_admin_financial_records',
       'platform_admin_notifications',
       'platform_admin_audit'
     ])
     and c.relrowsecurity),
  5,
  'every new administrator workflow table enables RLS'
);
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
    '{"sub":"10000000-0000-0000-0000-000000000001","role":"authenticated","aal":"aal1"}',
    true
);
select is(
    nynsa.can_manage_billing('20000000-0000-0000-0000-000000000001'),
    false,
    'business owner billing remains gated on MFA'
);
select set_config(
    'request.jwt.claims',
    '{"sub":"10000000-0000-0000-0000-000000000001","role":"authenticated","aal":"aal2"}',
    true
);
select throws_ok(
  $$select nynsa.platform_admin_dashboard_summary()$$,
  'P0001',
  'administrator access required',
  'business owners cannot access the administrator dashboard RPC'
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

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000006","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000006',true);
select is((select count(*)::int from nynsa.platform_admins),1,
  'CTO can read only the CTO administrator record');
select is(
  (select count(*)::int from nynsa.platform_admins
   where user_id='10000000-0000-0000-0000-000000000007'),
  0,
  'CTO cannot read the CFO administrator record'
);
select ok(nynsa.has_platform_position('CTO'),'CTO role check succeeds for the CTO session');
select ok(not nynsa.has_platform_position('CFO'),'CTO cannot satisfy the CFO role check');
select is(
  nynsa.platform_admin_dashboard_summary()->>'position',
  'CTO',
  'CTO dashboard is bound to the authenticated administrator position'
);
select is(
  nynsa.platform_admin_dashboard_summary()->>'nynsa_id',
  (select nynsa_id from nynsa.platform_admins
   where user_id='10000000-0000-0000-0000-000000000006'),
  'CTO dashboard returns only the authenticated administrator NYNSA ID'
);
select is(
  nynsa.update_platform_admin_profile('  Chief   Technology Officer  ','CTO.Test')->>'ok',
  'true',
  'CTO can update their own profile through the protected function'
);
select is(
  (select username from nynsa.profiles
   where id='10000000-0000-0000-0000-000000000006'),
  'cto.test',
  'profile update normalizes the username and changes only the caller profile'
);
select is(
  (select display_name from nynsa.profiles
   where id='10000000-0000-0000-0000-000000000006'),
  'Chief Technology Officer',
  'profile update normalizes whitespace in the display name'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'metrics'->>'sign_in_failures_24h')::int >= 0,
  true,
  'CTO dashboard exposes a nonnegative aggregate sign-in metric without account identities'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'revenue'->0->>'total_collected')::numeric,
  1000::numeric,
  'revenue excludes refunded and reversed invoices'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'revenue'->0->>'my_allocation')::numeric,
  237.50::numeric,
  'CTO dashboard calculates 23.75 percent of GHS invoice revenue'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'revenue'->0->>'company_reserve')::numeric,
  20.00::numeric,
  'CTO dashboard keeps the remaining 2 percent unallocated'
);
select is(
  jsonb_array_length(nynsa.platform_admin_dashboard_summary()->'revenue'),
  2,
  'revenue is grouped by currency instead of being converted or combined'
);
select throws_ok(
  $$insert into nynsa.platform_announcements(created_by,title,body)
    values('10000000-0000-0000-0000-000000000006','Unauthorized draft','Not allowed')$$,
  '42501',
  'new row violates row-level security policy for table "platform_announcements"',
  'CTO cannot create Marketing announcement drafts'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000008","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000008',true);
select lives_ok(
  $$insert into nynsa.platform_announcements(created_by,title,body)
    values('10000000-0000-0000-0000-000000000008','Service update','A planned platform update.')$$,
  'Marketing can save a private announcement draft'
);
select is(
  (select count(*)::int from nynsa.platform_announcements),
  1,
  'Marketing can read its own announcement draft'
);
select lives_ok(
  $$insert into nynsa.platform_admin_work_items(
      id, department, item_type, title
    ) values (
      '30000000-0000-0000-0000-000000000003',
      'marketing', 'campaign', 'Q1 campaign'
    )$$,
  'Marketing can create a persistent campaign'
);
select lives_ok(
  $$insert into nynsa.platform_admin_campaign_metrics(
      campaign_id, metric_name, metric_value, unit, measured_at, source
    ) values (
      '30000000-0000-0000-0000-000000000003',
      'Reach', 1200, 'people', current_date, 'Verified analytics report'
    )$$,
  'Marketing can record a sourced campaign metric'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='marketing' and actor_id=auth.uid()),
  2,
  'campaign and metric changes are recorded in the audit log'
);
select is(
  (select count(*)::int from nynsa.platform_admin_work_items),
  1,
  'Marketing can read persistent management work'
);
select is(
  (select count(*)::int from nynsa.platform_admin_campaign_metrics),
  1,
  'Marketing can read its sourced campaign metrics'
);
select is(
  nynsa.platform_admin_dashboard_summary()->>'position',
  'Head of Marketing & Communications',
  'Marketing receives its dedicated administrator dashboard'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'revenue'->0->>'my_allocation')::numeric,
  30.00::numeric,
  'Marketing dashboard calculates 3 percent of GHS invoice revenue'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000007","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000007',true);
select is(
  (select count(*)::int from nynsa.platform_announcements),
  0,
  'CFO cannot read Marketing announcement drafts'
);
select is((select count(*)::int from nynsa.platform_admins),1,
  'CFO can read only the CFO administrator record');
select is(
  nynsa.platform_admin_dashboard_summary()->>'position',
  'CFO',
  'CFO receives a position-specific dashboard'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'metrics'->>'invoices_successful')::int,
  2,
  'CFO sees only the successful invoice aggregate'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000009","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000009',true);
select is(
  nynsa.platform_admin_dashboard_summary()->>'position',
  'CEO',
  'CEO receives a position-specific dashboard'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'metrics'->>'businesses_active')::int,
  2,
  'CEO dashboard exposes aggregate business health'
);
select ok(
  nynsa.is_platform_admin() and nynsa.is_platform_ceo(),
  'CEO-only platform checks accept the authenticated password session'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000010","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000010',true);
select is(
  nynsa.platform_admin_dashboard_summary()->>'position',
  'COO',
  'COO receives a position-specific dashboard'
);
select is(
  (nynsa.platform_admin_dashboard_summary()->'metrics'->>'applications_submitted')::int,
  0,
  'COO dashboard exposes operational application aggregates'
);
select lives_ok(
  $$insert into nynsa.platform_admin_work_items(
      id, department, item_type, title
    ) values (
      '30000000-0000-0000-0000-000000000004',
      'operations', 'task', 'Quarterly operations review'
    )$$,
  'COO can create an operations task'
);
select lives_ok(
  $$update nynsa.platform_admin_work_items
    set title='Updated operations review'
    where id='30000000-0000-0000-0000-000000000004'$$,
  'COO can update an operations task'
);
select is(
  (select title from nynsa.platform_admin_work_items
   where id='30000000-0000-0000-0000-000000000004'),
  'Updated operations review',
  'COO update persists within its authorized department'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='operations' and actor_id=auth.uid()),
  2,
  'COO can read its operation audit history'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000006","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000006',true);
select lives_ok(
  $$insert into nynsa.platform_admin_work_items(
      id, department, item_type, title
    ) values (
      '30000000-0000-0000-0000-000000000001',
      'engineering', 'project', 'Platform engineering project'
    )$$,
  'CTO can create an engineering project'
);
select lives_ok(
  $$insert into nynsa.platform_admin_work_items(
      id, department, item_type, title, parent_id
    ) values (
      '30000000-0000-0000-0000-000000000002',
      'engineering', 'milestone', 'First milestone',
      '30000000-0000-0000-0000-000000000001'
    )$$,
  'CTO can attach a milestone to an engineering project'
);
select is(
  (select count(*)::int from nynsa.platform_admin_work_items
   where department='engineering'),
  2,
  'CTO can read persistent engineering work items'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='engineering' and actor_id=auth.uid()),
  2,
  'work-item creation is recorded with an administrator actor'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='marketing'),
  0,
  'CTO cannot read Marketing audit details'
);
select throws_ok(
  $$insert into nynsa.platform_admin_work_items(
      department, item_type, title
    ) values ('marketing', 'campaign', 'Unauthorized campaign')$$,
  '42501',
  'new row violates row-level security policy for table "platform_admin_work_items"',
  'CTO cannot create Marketing records'
);
select throws_ok(
  $$insert into nynsa.platform_admin_financial_records(
      record_type, title, amount, currency, record_date
    ) values ('expenditure', 'Unauthorized expense', 100, 'GHS', current_date)$$,
  '42501',
  'new row violates row-level security policy for table "platform_admin_financial_records"',
  'CTO cannot create financial records'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000007","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000007',true);
select lives_ok(
  $$insert into nynsa.platform_admin_financial_records(
      record_type, title, amount, currency, record_date
    ) values ('expenditure', 'Hosting renewal', 1250.00, 'GHS', current_date)$$,
  'CFO can create a persistent financial record'
);
select is(
  (select count(*)::int from nynsa.platform_admin_financial_records),
  1,
  'CFO can read the financial ledger'
);
select is(
  (select count(*)::int from nynsa.platform_admin_campaign_metrics),
  1,
  'CFO can view sourced Marketing performance metrics'
);
select lives_ok(
  $$update nynsa.platform_admin_campaign_metrics
    set metric_value=9999$$,
  'CFO update attempt on Marketing metrics is safely filtered by RLS'
);
select is(
  (select metric_value from nynsa.platform_admin_campaign_metrics),
  1200::numeric,
  'CFO cannot modify Marketing performance metrics'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='finance' and actor_id=auth.uid()),
  1,
  'financial changes are recorded for the CFO audit view'
);
select throws_ok(
  $$insert into nynsa.platform_admin_notifications(
      title, body, audience_positions, status
    ) values ('Unauthorized notice', 'A message for administrators.', array['CFO'], 'published')$$,
  '42501',
  'new row violates row-level security policy for table "platform_admin_notifications"',
  'CFO cannot create CEO-managed notifications'
);
select throws_ok(
  $$insert into nynsa.platform_admin_campaign_metrics(
      campaign_id, metric_name, metric_value, unit, measured_at, source
    ) values (
      '30000000-0000-0000-0000-000000000003',
      'Reach', 1, 'people', current_date, 'Unauthorized source'
    )$$,
  '42501',
  'new row violates row-level security policy for table "platform_admin_campaign_metrics"',
  'CFO cannot modify Marketing performance metrics'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000009","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000009',true);
select is(
  (select count(*)::int from nynsa.platform_admin_work_items),
  4,
  'CEO has oversight read access to department work'
);
select is(
  (select count(*)::int from nynsa.platform_admin_financial_records),
  1,
  'CEO can review financial records'
);
select throws_ok(
  $$insert into nynsa.platform_admin_work_items(
      department, item_type, title
    ) values ('operations', 'task', 'CEO writes operations')$$,
  '42501',
  'new row violates row-level security policy for table "platform_admin_work_items"',
  'CEO oversight does not grant department write access'
);
select lives_ok(
  $$insert into nynsa.platform_admin_notifications(
      title, body, audience_positions, status
    ) values
      ('Private draft', 'This message is not yet published.', array['CTO'], 'draft'),
      ('CFO notice', 'This published finance notice is for the CFO.', array['CFO'], 'published'),
      ('CTO notice', 'This published engineering notice is for the CTO.', array['CTO'], 'published'),
      ('Marketing notice', 'This published campaign notice is for Marketing.', array['Head of Marketing & Communications'], 'published')$$,
  'CEO can save drafts and publish audience-targeted notices'
);
select is(
  (select count(*)::int from nynsa.platform_admin_notifications),
  4,
  'CEO can see all notice states'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='notifications' and actor_id=auth.uid()),
  4,
  'notice creation is recorded in the administrator audit log'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit),
  11,
  'CEO can review all administrator audit history'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000008","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000008',true);
select is(
  (select count(*)::int from nynsa.platform_admin_notifications),
  1,
  'Marketing sees only the published notice addressed to Marketing'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='finance'),
  0,
  'Marketing cannot read finance audit details'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000010","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000010',true);
select is(
  (select count(*)::int from nynsa.platform_admin_notifications),
  0,
  'COO cannot read notices addressed to other positions'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000006","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000006',true);
select is(
  (select count(*)::int from nynsa.platform_admin_notifications),
  1,
  'CTO sees only the published notice addressed to the CTO'
);
select is(
  (select count(*)::int from nynsa.platform_admin_financial_records),
  0,
  'CTO cannot read detailed financial records'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='finance'),
  0,
  'CTO cannot read financial audit details'
);
select lives_ok(
  $$update nynsa.platform_admin_financial_records
    set amount=9999
    where title='Hosting renewal'$$,
  'CTO update attempt on CFO records is safely filtered by RLS'
);
select is(
  (select count(*)::int from nynsa.platform_admin_work_items
   where department='operations'),
  1,
  'CTO can read COO work without gaining permission to modify it'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000007","role":"authenticated","aal":"aal1"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000007',true);
select is(
  (select count(*)::int from nynsa.platform_admin_notifications),
  1,
  'CFO sees only published notices addressed to the CFO'
);
select lives_ok(
  $$update nynsa.platform_admin_financial_records
    set status='void'
    where title='Hosting renewal'$$,
  'CFO can update an authorized financial record'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit
   where resource_scope='finance' and actor_id=auth.uid()),
  2,
  'financial updates record before-and-after audit entries'
);

select set_config(
  'request.jwt.claims',
  '{"sub":"10000000-0000-0000-0000-000000000001","role":"authenticated","aal":"aal2"}',
  true
);
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',true);
select is(
  (select count(*)::int from nynsa.platform_admin_work_items),
  0,
  'business owners cannot read administrator work items'
);
select is(
  (select count(*)::int from nynsa.platform_admin_financial_records),
  0,
  'business owners cannot read administrator financial records'
);
select is(
  (select count(*)::int from nynsa.platform_admin_campaign_metrics),
  0,
  'business owners cannot read administrator campaign metrics'
);
select is(
  (select count(*)::int from nynsa.platform_admin_notifications),
  0,
  'business owners cannot read administrator notices'
);
select is(
  (select count(*)::int from nynsa.platform_admin_audit),
  0,
  'business owners cannot read administrator audit records'
);
select lives_ok(
  $$update nynsa.platform_admin_work_items
    set title='Unauthorized business update'$$,
  'business-owner work-item update is filtered by RLS'
);
select lives_ok(
  $$update nynsa.platform_admin_campaign_metrics
    set metric_value=9999$$,
  'business-owner campaign-metric update is filtered by RLS'
);
select lives_ok(
  $$update nynsa.platform_admin_financial_records
    set amount=9999$$,
  'business-owner financial-record update is filtered by RLS'
);
select lives_ok(
  $$update nynsa.platform_admin_notifications
    set title='Unauthorized business update'$$,
  'business-owner notification update is filtered by RLS'
);
select throws_ok(
  $$insert into nynsa.platform_admin_work_items(department, item_type, title)
    values ('operations', 'task', 'Unauthorized business task')$$,
  'P0001',
  'active administrator session required',
  'business owners cannot create administrator work'
);
select throws_ok(
  $$insert into nynsa.platform_admin_financial_records(
      record_type, title, amount, currency
    ) values ('expenditure', 'Unauthorized business expense', 1, 'GHS')$$,
  'P0001',
  'active administrator session required',
  'business owners cannot create administrator financial records'
);
select throws_ok(
  $$insert into nynsa.platform_admin_notifications(
      title, body, audience_positions
    ) values ('Unauthorized business notice', 'Not an administrator notice.', array['CEO'])$$,
  'P0001',
  'active administrator session required',
  'business owners cannot create administrator notifications'
);
select ok(
  not has_table_privilege('authenticated','nynsa.platform_admin_audit','INSERT')
  and not has_table_privilege('authenticated','nynsa.platform_admin_audit','UPDATE')
  and not has_table_privilege('authenticated','nynsa.platform_admin_audit','DELETE'),
  'business users have no direct administrator audit write privileges'
);

reset role;
select is(
  (select count(*)::int from nynsa.platform_admin_work_items
   where title='Unauthorized business update'),
  0,
  'business-owner updates do not change administrator work'
);
select is(
  (select metric_value from nynsa.platform_admin_campaign_metrics),
  1200::numeric,
  'business-owner updates do not change Marketing metrics'
);
select is(
  (select amount from nynsa.platform_admin_financial_records
   where title='Hosting renewal'),
  1250.00::numeric,
  'CTO and business-owner updates do not change financial records'
);
select is(
  (select status from nynsa.platform_admin_financial_records
   where title='Hosting renewal'),
  'void',
  'CFO can update the financial record status'
);
select is(
  (select count(*)::int from nynsa.platform_admin_notifications
   where title='Unauthorized business update'),
  0,
  'business-owner updates do not change administrator notifications'
);
delete from nynsa.platform_admin_notifications
where created_by='10000000-0000-0000-0000-000000000009';
delete from nynsa.platform_admin_work_items
where created_by='10000000-0000-0000-0000-000000000010';
delete from nynsa.platform_admins
where user_id in (
  '10000000-0000-0000-0000-000000000009',
  '10000000-0000-0000-0000-000000000010'
);
update nynsa.platform_admin_bootstrap
set closed_at=null,
    started_at=transaction_timestamp(),
    expires_at=transaction_timestamp() + interval '24 hours'
where singleton;
update auth.users
set email_confirmed_at=transaction_timestamp()
where id='10000000-0000-0000-0000-000000000009';
update nynsa.profiles
set must_change_password=true
where id='10000000-0000-0000-0000-000000000009';
set local role service_role;
select set_config('request.jwt.claims','{"role":"service_role"}',true);
select set_config('request.jwt.claim.role','service_role',true);
select is(
  nynsa.register_platform_admin_with_username(
    '10000000-0000-0000-0000-000000000009',
    'ceo-admin@example.com',
    'Chief Executive Officer',
    'ceo-recreated',
    'CEO',
    '203.0.113.1'::inet,
    'test',
    'account-hash',
    'ip-hash'
  )->>'ok',
  'true',
  'administrator setup completes with a permanent password profile'
);
reset role;
select is(
  (select must_change_password
   from nynsa.profiles
   where id='10000000-0000-0000-0000-000000000009'),
  false,
  'administrator setup does not force a password change'
);
update nynsa.platform_admin_bootstrap
set closed_at=null,
    started_at=transaction_timestamp() - interval '25 hours',
    expires_at=transaction_timestamp() - interval '1 hour'
where singleton;
set local role service_role;
select is(
  nynsa.platform_admin_bootstrap_status()->>'state',
  'LOCKED',
  'bootstrap status reports locked after the database deadline'
);
select is(
  nynsa.register_platform_admin_with_username(
    '10000000-0000-0000-0000-000000000009',
    'other-admin@example.com',
    'Other Admin',
    'other-ceo',
    'CEO',
    '203.0.113.1'::inet,
    'test',
    'account-hash',
    'ip-hash'
  )->>'code',
  'BOOTSTRAP_LOCKED',
  'the database refuses administrator creation after the 24-hour deadline'
);
reset role;

select * from finish();
rollback;
