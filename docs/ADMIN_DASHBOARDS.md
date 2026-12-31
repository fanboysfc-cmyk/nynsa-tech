# NYNSA TECH Administrator Dashboards

The administrator dashboard work builds on the existing Supabase Auth, NYNSA
ID lookup, FastAPI authorization, active-session checks, and user-token-scoped
PostgREST/RLS flow. It does not create, reset, or alter administrator accounts.
The current administrator position continues to come from `nynsa.platform_admins`,
not browser state.

## Persistent data

Migration `20261230220000_admin_management_workflows.sql` adds:

- `platform_admin_work_items` for engineering projects, tasks, milestones,
  issues and resources; operations projects, tasks, processes and issues; and
  Marketing campaigns, tasks, calendar items, content plans and resources.
  Items can be assigned a parent project/process/campaign and an optional
  free-text assignee.
- `platform_admin_campaign_metrics` for dated, sourced Marketing measurements.
  These are manually entered, not imported from an analytics provider.
- `platform_admin_financial_records` for manually entered revenue, expenditure,
  budget and commitment records. These are not reconciled to subscription
  invoices.
- `platform_admin_notifications` for CEO-authored notices with a selected
  administrator audience and `draft`, `published`, or `withdrawn` lifecycle.
- `platform_admin_audit` for immutable before/after record snapshots, actor ID,
  actor position/name, resource, operation and timestamp.

No rows are seeded. Empty states are shown until the company enters verified
records. In particular, the existing `revenue_share_bps` values describe
revenue-sharing allocations only. The current database has no verified equity
or shareholder ledger, so the dashboards do not present those values as legal
ownership.

## Authorization

| Area | Read access | Write access |
| --- | --- | --- |
| Engineering work | All active platform administrators | CTO |
| Operations work | All active platform administrators | COO |
| Marketing work and campaign metrics | All active platform administrators | Head of Marketing & Communications |
| Financial records | CEO and CFO | CFO |
| Company notices | CEO sees all; other administrators see only published notices addressed to their position | CEO |
| Audit history | CEO sees all; responsible role sees its domain; each administrator can see their own actions | Database triggers only |

Each API route checks the trusted database position. PostgreSQL RLS applies the
same boundary to direct Supabase requests made with a user token. The new tables
grant no business-user access; writes use the caller's token, never the
service-role key. Audit rows cannot be updated or deleted by authenticated
users. Published notifications cannot be reverted to drafts, and withdrawn
notices are immutable.

## API

- `GET/POST/PATCH /api/v1/admin/work-items`
- `GET/POST/PATCH /api/v1/admin/campaign-metrics`
- `GET/POST/PATCH /api/v1/admin/financial-records`
- `GET/POST/PATCH /api/v1/admin/notifications`
- `GET /api/v1/admin/audit`

Updates are audited in PostgreSQL. Financial and campaign amounts are stored
with the supplied currency/unit and source; the application does not invent
values, perform currency conversion, or claim external verification.

## Known data limitations

- There is no internal employee directory; work-item assignees are entered as
  names and are not identity-verified.
- Campaign performance is user-entered with a required source because no
  analytics integration exists.
- Revenue-sharing entitlements are not legal equity, and no equity data is
  available to show.
- The manual finance ledger is separate from the subscription invoice system
  until a reconciliation workflow is designed and authorized.
- The migration is additive and has not been applied to production. Review and
  validate it locally/through CI before any deployment.
