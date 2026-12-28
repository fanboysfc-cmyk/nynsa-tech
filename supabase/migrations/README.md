# NYNSA platform migrations

The NYNSA platform schema and branch/auth guard migrations have been applied to
the fresh Supabase project `nynsa-tech-platform`
(`nxzubwvjwetlbhzrdkbo`, organization `nynsa-tech`, region `eu-central-1`).
The historical Clothing Retail OS project `nhiqjhskepffduwmrggs` was not
modified.

The migration set includes:

- Platform profiles and administrators.
- Businesses and applications.
- Memberships, roles, permissions and overrides.
- Products, plans, entitlements and subscriptions.
- Invoices, payment attempts/events and notification outbox.
- Support access grants and audit events.
- RetailOS legacy mapping metadata.
- Branches and branch assignments, tenant/branch RLS policies, session limits,
  sign-in throttling, and the server-only readiness-catalog grant.

The additive `20261227160000_platform_admin_bootstrap_and_dashboards.sql`
migration defines five unique administrator seats, their revenue allocations,
private role dashboards, and owner-scoped Marketing announcement drafts. Its
24-hour bootstrap timer starts when the migration is applied and is not extended
by redeployment. Apply it only after the API and private
`PLATFORM_ADMIN_BOOTSTRAP_SECRET` are ready. The migration is in the repository
but has not yet been applied to the linked project.

The 27-assertion pgTAP suite completed against the linked database through
`supabase db query --linked --file`. The GitHub Actions workflow also passed
the Docker-backed local migration and RLS suite on commit `3778f65`. Future
migrations must still:

1. Be reviewed against a verified live catalog.
2. Add no destructive operations.
3. Preserve existing `public` RetailOS compatibility.
4. Include staging RLS/grant tests before deployment.

The expanded administrator/RLS suite now also checks all five dashboards,
cross-administrator visibility, invoice allocation by currency, and the
database-enforced setup deadline. All 60 assertions passed against the linked
database with the new migration and suite enclosed in a single `BEGIN`/`ROLLBACK`
transaction, so the test did not apply the migration or start its 24-hour setup
window. The Docker-backed local run remains unavailable because Docker
Desktop's Linux engine pipe could not be reached.

The linked project currently uses the free nano tier. It can pause after
inactivity and does not include automatic backups, so it is not production-ready
for major businesses. The Render API is deployed and its readiness endpoint
confirms database connectivity; the hosted service remains on a free plan.
