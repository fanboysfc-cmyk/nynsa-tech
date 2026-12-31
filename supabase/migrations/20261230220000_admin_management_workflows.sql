create table if not exists nynsa.platform_admin_work_items (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  department text not null
    check (department in ('engineering', 'operations', 'marketing')),
  item_type text not null,
  title text not null
    check (pg_catalog.length(pg_catalog.btrim(title)) between 3 and 160),
  description text not null default ''
    check (pg_catalog.length(description) <= 10000),
  parent_id uuid references nynsa.platform_admin_work_items(id) on delete restrict,
  status text not null default 'planned'
    check (status in ('planned', 'in_progress', 'blocked', 'completed', 'cancelled')),
  priority text not null default 'normal'
    check (priority in ('low', 'normal', 'high', 'urgent')),
  assignee text check (assignee is null or pg_catalog.length(pg_catalog.btrim(assignee)) <= 120),
  starts_at date,
  due_at date,
  created_by uuid not null default auth.uid()
    references nynsa.platform_admins(user_id) on delete restrict,
  updated_by uuid not null default auth.uid()
    references nynsa.platform_admins(user_id) on delete restrict,
  created_at timestamptz not null default pg_catalog.transaction_timestamp(),
  updated_at timestamptz not null default pg_catalog.transaction_timestamp(),
  check (
    (department = 'engineering' and item_type in ('project', 'task', 'milestone', 'issue', 'resource'))
    or (department = 'operations' and item_type in ('project', 'task', 'process', 'issue'))
    or (department = 'marketing' and item_type in ('campaign', 'task', 'calendar_event', 'content_plan', 'resource'))
  ),
  check (parent_id is null or parent_id <> id),
  check (starts_at is null or due_at is null or due_at >= starts_at)
);

create index if not exists platform_admin_work_items_department_status_idx
  on nynsa.platform_admin_work_items (department, status, due_at);
create index if not exists platform_admin_work_items_updated_idx
  on nynsa.platform_admin_work_items (updated_at desc);
create index if not exists platform_admin_work_items_parent_idx
  on nynsa.platform_admin_work_items (parent_id);

create table if not exists nynsa.platform_admin_campaign_metrics (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  campaign_id uuid not null
    references nynsa.platform_admin_work_items(id) on delete restrict,
  metric_name text not null
    check (pg_catalog.length(pg_catalog.btrim(metric_name)) between 2 and 100),
  metric_value numeric(16, 4) not null check (metric_value >= 0),
  unit text not null
    check (pg_catalog.length(pg_catalog.btrim(unit)) between 1 and 24),
  measured_at date not null,
  source text not null
    check (pg_catalog.length(pg_catalog.btrim(source)) between 3 and 200),
  created_by uuid not null default auth.uid()
    references nynsa.platform_admins(user_id) on delete restrict,
  updated_by uuid not null default auth.uid()
    references nynsa.platform_admins(user_id) on delete restrict,
  created_at timestamptz not null default pg_catalog.transaction_timestamp(),
  updated_at timestamptz not null default pg_catalog.transaction_timestamp()
);

create index if not exists platform_admin_campaign_metrics_campaign_date_idx
  on nynsa.platform_admin_campaign_metrics (campaign_id, measured_at desc);

create table if not exists nynsa.platform_admin_financial_records (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  record_type text not null
    check (record_type in ('revenue', 'expenditure', 'budget', 'commitment')),
  title text not null
    check (pg_catalog.length(pg_catalog.btrim(title)) between 3 and 160),
  description text not null default ''
    check (pg_catalog.length(description) <= 10000),
  amount numeric(14, 2) not null check (amount > 0),
  currency text not null check (currency ~ '^[A-Z]{3}$'),
  record_date date not null default current_date,
  period_start date,
  period_end date,
  reference text check (reference is null or pg_catalog.length(pg_catalog.btrim(reference)) <= 200),
  status text not null default 'recorded'
    check (status in ('planned', 'recorded', 'void')),
  created_by uuid not null default auth.uid()
    references nynsa.platform_admins(user_id) on delete restrict,
  updated_by uuid not null default auth.uid()
    references nynsa.platform_admins(user_id) on delete restrict,
  created_at timestamptz not null default pg_catalog.transaction_timestamp(),
  updated_at timestamptz not null default pg_catalog.transaction_timestamp(),
  check (period_start is null or period_end is null or period_end >= period_start)
);

create index if not exists platform_admin_financial_records_type_date_idx
  on nynsa.platform_admin_financial_records (record_type, record_date desc);

create table if not exists nynsa.platform_admin_notifications (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  created_by uuid not null default auth.uid()
    references nynsa.platform_admins(user_id) on delete restrict,
  title text not null
    check (pg_catalog.length(pg_catalog.btrim(title)) between 3 and 160),
  body text not null
    check (pg_catalog.length(pg_catalog.btrim(body)) between 10 and 10000),
  audience_positions text[] not null
    check (
      pg_catalog.cardinality(audience_positions) between 1 and 5
      and audience_positions <@ array[
        'CEO', 'CTO', 'COO', 'CFO', 'Head of Marketing & Communications'
      ]::text[]
    ),
  status text not null default 'draft'
    check (status in ('draft', 'published', 'withdrawn')),
  published_at timestamptz,
  withdrawn_at timestamptz,
  created_at timestamptz not null default pg_catalog.transaction_timestamp(),
  updated_at timestamptz not null default pg_catalog.transaction_timestamp()
);

create index if not exists platform_admin_notifications_status_updated_idx
  on nynsa.platform_admin_notifications (status, updated_at desc);

create table if not exists nynsa.platform_admin_audit (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  actor_id uuid references auth.users(id) on delete set null,
  actor_position text not null,
  actor_display_name text not null,
  resource_scope text not null
    check (resource_scope in ('engineering', 'operations', 'marketing', 'finance', 'notifications')),
  resource_type text not null,
  resource_id uuid not null,
  operation text not null check (operation in ('insert', 'update')),
  before_data jsonb,
  after_data jsonb not null,
  created_at timestamptz not null default pg_catalog.transaction_timestamp()
);

create index if not exists platform_admin_audit_scope_created_idx
  on nynsa.platform_admin_audit (resource_scope, created_at desc);
create index if not exists platform_admin_audit_actor_created_idx
  on nynsa.platform_admin_audit (actor_id, created_at desc);

alter table nynsa.platform_admin_work_items enable row level security;
alter table nynsa.platform_admin_campaign_metrics enable row level security;
alter table nynsa.platform_admin_financial_records enable row level security;
alter table nynsa.platform_admin_notifications enable row level security;
alter table nynsa.platform_admin_audit enable row level security;

revoke all on nynsa.platform_admin_work_items,
  nynsa.platform_admin_campaign_metrics,
  nynsa.platform_admin_financial_records,
  nynsa.platform_admin_notifications,
  nynsa.platform_admin_audit
  from public, anon, authenticated;
grant select, insert, update on nynsa.platform_admin_work_items to authenticated;
grant select, insert, update on nynsa.platform_admin_campaign_metrics to authenticated;
grant select, insert, update on nynsa.platform_admin_financial_records to authenticated;
grant select, insert, update on nynsa.platform_admin_notifications to authenticated;
grant select on nynsa.platform_admin_audit to authenticated;

create policy platform_admin_work_items_read
  on nynsa.platform_admin_work_items for select to authenticated
using (
  nynsa.has_platform_position('CEO')
  or nynsa.has_platform_position('CTO')
  or nynsa.has_platform_position('COO')
  or nynsa.has_platform_position('CFO')
  or nynsa.has_platform_position('Head of Marketing & Communications')
);

create policy platform_admin_work_items_insert
  on nynsa.platform_admin_work_items for insert to authenticated
with check (
  created_by = auth.uid()
  and updated_by = auth.uid()
  and (
    (department = 'engineering' and nynsa.has_platform_position('CTO'))
    or (department = 'operations' and nynsa.has_platform_position('COO'))
    or (department = 'marketing' and nynsa.has_platform_position('Head of Marketing & Communications'))
  )
);

create policy platform_admin_work_items_update
  on nynsa.platform_admin_work_items for update to authenticated
using (
  (department = 'engineering' and nynsa.has_platform_position('CTO'))
  or (department = 'operations' and nynsa.has_platform_position('COO'))
  or (department = 'marketing' and nynsa.has_platform_position('Head of Marketing & Communications'))
)
with check (
  updated_by = auth.uid()
  and (
    (department = 'engineering' and nynsa.has_platform_position('CTO'))
    or (department = 'operations' and nynsa.has_platform_position('COO'))
    or (department = 'marketing' and nynsa.has_platform_position('Head of Marketing & Communications'))
  )
);

create policy platform_admin_campaign_metrics_read
  on nynsa.platform_admin_campaign_metrics for select to authenticated
using (
  nynsa.has_platform_position('CEO')
  or nynsa.has_platform_position('CTO')
  or nynsa.has_platform_position('COO')
  or nynsa.has_platform_position('CFO')
  or nynsa.has_platform_position('Head of Marketing & Communications')
);

create policy platform_admin_campaign_metrics_insert
  on nynsa.platform_admin_campaign_metrics for insert to authenticated
with check (
  created_by = auth.uid()
  and updated_by = auth.uid()
  and nynsa.has_platform_position('Head of Marketing & Communications')
);

create policy platform_admin_campaign_metrics_update
  on nynsa.platform_admin_campaign_metrics for update to authenticated
using (nynsa.has_platform_position('Head of Marketing & Communications'))
with check (
  updated_by = auth.uid()
  and nynsa.has_platform_position('Head of Marketing & Communications')
);

create policy platform_admin_financial_records_read
  on nynsa.platform_admin_financial_records for select to authenticated
using (
  nynsa.has_platform_position('CEO')
  or nynsa.has_platform_position('CFO')
);

create policy platform_admin_financial_records_insert
  on nynsa.platform_admin_financial_records for insert to authenticated
with check (
  created_by = auth.uid()
  and updated_by = auth.uid()
  and nynsa.has_platform_position('CFO')
);

create policy platform_admin_financial_records_update
  on nynsa.platform_admin_financial_records for update to authenticated
using (nynsa.has_platform_position('CFO'))
with check (
  updated_by = auth.uid()
  and nynsa.has_platform_position('CFO')
);

create policy platform_admin_notifications_read
  on nynsa.platform_admin_notifications for select to authenticated
using (
  nynsa.has_platform_position('CEO')
  or (
    status = 'published'
    and (
      (audience_positions @> array['CTO']::text[] and nynsa.has_platform_position('CTO'))
      or (audience_positions @> array['COO']::text[] and nynsa.has_platform_position('COO'))
      or (audience_positions @> array['CFO']::text[] and nynsa.has_platform_position('CFO'))
      or (
        audience_positions @> array['Head of Marketing & Communications']::text[]
        and nynsa.has_platform_position('Head of Marketing & Communications')
      )
    )
  )
);

create policy platform_admin_notifications_insert
  on nynsa.platform_admin_notifications for insert to authenticated
with check (
  created_by = auth.uid()
  and nynsa.has_platform_position('CEO')
);

create policy platform_admin_notifications_update
  on nynsa.platform_admin_notifications for update to authenticated
using (nynsa.has_platform_position('CEO'))
with check (
  created_by = auth.uid()
  and nynsa.has_platform_position('CEO')
);

create policy platform_admin_audit_read
  on nynsa.platform_admin_audit for select to authenticated
using (
  (
    actor_id = auth.uid()
    and (
      nynsa.has_platform_position('CEO')
      or nynsa.has_platform_position('CTO')
      or nynsa.has_platform_position('COO')
      or nynsa.has_platform_position('CFO')
      or nynsa.has_platform_position('Head of Marketing & Communications')
    )
  )
  or nynsa.has_platform_position('CEO')
  or (resource_scope = 'engineering' and nynsa.has_platform_position('CTO'))
  or (resource_scope = 'operations' and nynsa.has_platform_position('COO'))
  or (resource_scope = 'marketing' and nynsa.has_platform_position('Head of Marketing & Communications'))
  or (resource_scope = 'finance' and nynsa.has_platform_position('CFO'))
);

create or replace function nynsa.audit_platform_admin_record()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_before jsonb;
  v_after jsonb;
  v_scope text;
  v_actor_position text;
  v_actor_display_name text;
begin
  if auth.uid() is null
    or not (
      nynsa.has_platform_position('CEO')
      or nynsa.has_platform_position('CTO')
      or nynsa.has_platform_position('COO')
      or nynsa.has_platform_position('CFO')
      or nynsa.has_platform_position('Head of Marketing & Communications')
    ) then
    raise exception 'active administrator session required';
  end if;

  select a.position, coalesce(p.display_name, a.position)
  into v_actor_position, v_actor_display_name
  from nynsa.platform_admins a
  join nynsa.profiles p on p.id = a.user_id
  where a.user_id = auth.uid()
    and a.is_active
    and not p.disabled;
  if not found then
    raise exception 'active administrator session required';
  end if;

  if tg_op = 'UPDATE' then
    v_before := pg_catalog.to_jsonb(old);
    if new.id <> old.id or new.created_by is distinct from old.created_by then
      raise exception 'administrator record identity is immutable';
    end if;
    new.created_at := old.created_at;
    new.updated_at := pg_catalog.transaction_timestamp();
    if tg_table_name = 'platform_admin_work_items'
      or tg_table_name = 'platform_admin_campaign_metrics'
      or tg_table_name = 'platform_admin_financial_records' then
      new.updated_by := auth.uid();
    end if;
  else
    new.created_at := pg_catalog.transaction_timestamp();
    new.updated_at := new.created_at;
  end if;
  if tg_table_name = 'platform_admin_work_items' then
    if new.parent_id is not null
      and not exists (
        select 1
        from nynsa.platform_admin_work_items parent
        where parent.id = new.parent_id
          and parent.department = new.department
          and (
            (new.department in ('engineering', 'operations') and parent.item_type = 'project')
            or (new.department = 'operations' and parent.item_type = 'process')
            or (new.department = 'marketing' and parent.item_type = 'campaign')
          )
      ) then
      raise exception 'work item parent must be a project, process, or campaign in the same department';
    end if;
  elsif tg_table_name = 'platform_admin_campaign_metrics' then
    if not exists (
      select 1
      from nynsa.platform_admin_work_items campaign
      where campaign.id = new.campaign_id
        and campaign.department = 'marketing'
        and campaign.item_type = 'campaign'
    ) then
      raise exception 'campaign metrics must reference a Marketing campaign';
    end if;
  end if;
  v_after := pg_catalog.to_jsonb(new);

  if tg_table_name = 'platform_admin_work_items' then
    v_scope := new.department;
  else
    v_scope := tg_argv[0];
  end if;

  if tg_table_name = 'platform_admin_notifications' then
    if tg_op = 'INSERT' then
      new.published_at := case
        when new.status = 'published' then pg_catalog.transaction_timestamp()
        else null
      end;
      new.withdrawn_at := null;
    else
      if old.status = 'withdrawn' then
        raise exception 'withdrawn notification is immutable';
      end if;
      if old.status = 'published' and new.status = 'draft' then
        raise exception 'published notification cannot be reverted to draft';
      end if;
      if new.status = 'published' then
        new.published_at := coalesce(old.published_at, pg_catalog.transaction_timestamp());
        new.withdrawn_at := null;
      else
        new.published_at := old.published_at;
        new.withdrawn_at := case
          when new.status = 'withdrawn' then pg_catalog.transaction_timestamp()
          else old.withdrawn_at
        end;
      end if;
    end if;
    v_after := pg_catalog.to_jsonb(new);
  end if;

  insert into nynsa.platform_admin_audit (
    actor_id, actor_position, actor_display_name, resource_scope, resource_type,
    resource_id, operation, before_data, after_data
  ) values (
    auth.uid(),
    v_actor_position,
    v_actor_display_name,
    v_scope,
    tg_table_name,
    (v_after->>'id')::uuid,
    pg_catalog.lower(tg_op),
    v_before,
    v_after
  );

  return new;
end;
$$;

revoke all on function nynsa.audit_platform_admin_record() from public, anon, authenticated;

create trigger platform_admin_work_items_audit
  before insert or update on nynsa.platform_admin_work_items
  for each row execute function nynsa.audit_platform_admin_record('engineering');

create trigger platform_admin_financial_records_audit
  before insert or update on nynsa.platform_admin_financial_records
  for each row execute function nynsa.audit_platform_admin_record('finance');

create trigger platform_admin_campaign_metrics_audit
  before insert or update on nynsa.platform_admin_campaign_metrics
  for each row execute function nynsa.audit_platform_admin_record('marketing');

create trigger platform_admin_notifications_audit
  before insert or update on nynsa.platform_admin_notifications
  for each row execute function nynsa.audit_platform_admin_record('notifications');

notify pgrst, 'reload schema';
