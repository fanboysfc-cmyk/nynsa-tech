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
by redeployment. The API and private `PLATFORM_ADMIN_BOOTSTRAP_SECRET` were
ready before the migration was applied to the linked project on 2026-12-28 at
19:44:45 UTC. The live bootstrap window closes at 2026-12-29 19:44:45 UTC.
Redeployments do not reset this deadline.

The 27-assertion pgTAP suite completed against the linked database through
`supabase db query --linked --file`. The GitHub Actions workflow also passed
the Docker-backed local migration and RLS suite on commit `3778f65`. Future
migrations must still:

1. Be reviewed against a verified live catalog.
2. Add no destructive operations.
3. Preserve existing `public` RetailOS compatibility.
4. Include staging RLS/grant tests before deployment.

The expanded administrator/RLS suite checks all five dashboards,
cross-administrator visibility, invoice allocation by currency, and the
database-enforced setup deadline. All 60 assertions passed against the linked
database in a rollback-only transaction before release. The GitHub Actions
Docker-backed migration/RLS suite also passed on release commit `711d922`.

The linked project currently uses the free nano tier. It can pause after
inactivity and does not include automatic backups, so it is not production-ready
for major businesses. The Render API is deployed and its readiness endpoint
confirms database connectivity; the hosted service remains on a free plan.
