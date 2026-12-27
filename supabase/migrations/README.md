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

The 27-assertion pgTAP suite completed against the linked database through
`supabase db query --linked --file`, which avoids Docker. The standard
`supabase test db --linked` runner remains unavailable on this workstation
because it requires Docker's `pg_prove` image. Future migrations must still:

1. Be reviewed against a verified live catalog.
2. Add no destructive operations.
3. Preserve existing `public` RetailOS compatibility.
4. Include staging RLS/grant tests before deployment.

The linked project currently uses the free nano tier. It can pause after
inactivity and does not include automatic backups, so it is not production-ready
for major businesses. The Render blueprint points to this new project, but
Render's runtime secrets and production deployment still need configuration.
