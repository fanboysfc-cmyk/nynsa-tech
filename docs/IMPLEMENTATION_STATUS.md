# NYNSA TECH Implementation Status

## Role-based dashboard release

- The existing administrator authentication, NYNSA ID mapping, session
  restoration, profile, password-change, and logout workflows remain in place.
- Role dashboards now use live summary data and persistent department work
  records. CEO notices are audience-targeted and persistent; CFO entries and
  Marketing campaign metrics have role-checked data-entry workflows.
- Migration `20261230220000_admin_management_workflows.sql` adds the work,
  campaign-metric, financial-record, notice, and audit tables with RLS and
  before/after audit triggers; it is applied to production.
- Migration `20261231102323_extend_platform_admin_bootstrap.sql` reopened the
  production setup window through 2027-01-01 10:43:02 UTC while administrator
  seats remain available. Ordinary redeployments do not extend it.
- The login page secondary links are grouped below the form. The main
  administrator ID/password flow and its recovery/setup destinations remain.
- See [ADMIN_DASHBOARDS.md](./ADMIN_DASHBOARDS.md) for the initial permission
  matrix and data-source limitations.

## Implemented in the repository

- Business username/password sign-in remains separate from the platform administrator portal. Administrators sign in with a database-generated NYNSA ID and password, without mandatory MFA enrollment or authenticator verification. A service-only database function resolves the ID to its private Supabase Auth email; active status, position, and dashboard destination remain database-derived.
- Username recovery verifies the registered email through Supabase OTP or magic-link delivery, reveals the username only after server-side token verification, and ends the temporary Auth session. Administrator NYNSA ID recovery requires a verified email-OTP claim and active administrator record, reveals only the ID, and revokes the temporary Auth session. Password recovery remains a separate verified email-link flow.
- Restricted administrator bootstrap collects a chosen username, recovery email, and confirmed password, and displays the generated NYNSA ID once. Business invitation acceptance assigns an invitation username only if the Auth profile does not already have a global username; existing accounts receive deterministic non-email-derived recovery handles.
- Business context and role are selected or derived from the authenticated account's active database memberships; users cannot grant themselves access by typing a company, branch, or role.
- JWT verification, business/branch membership checks, MFA enforcement for business owners and managers, session refresh/logout, password recovery, and forced password-change handling for accounts that use temporary passwords.
- A five-seat NYNSA administrator bootstrap and role-specific dashboard implementation is now in the repository. The database enforces one CEO, CTO, COO, CFO, and Head of Marketing and Communications seat, and permanently rejects registration after its 24-hour deadline.
- Administrator bootstrap credentials are collected only on a separate, clearly labeled first-time setup page. The main sign-in document does not contain the bootstrap form or setup-code field; the setup page explicitly says it is invite-only.
- FastAPI documentation and OpenAPI routes are disabled when `APP_ENV=production`. Vercel and Render apply a restrictive same-origin Content Security Policy and security headers; API responses are marked `no-store`.
- Administrator dashboards use authenticated database summary functions with active-session, account, and position checks; administrator MFA is not required. Administrator records and Marketing announcement drafts are self-scoped under RLS; dashboards expose only their position's aggregate metrics and their own revenue allocation.
- Each administrator dashboard shows that account's NYNSA ID and uses real stored summaries; illustrative sample metrics are not presented. Account settings support protected name/username changes, Supabase-confirmed recovery-email updates, and password changes; profile edits are enforced by an authenticated role-checked database function.
- Administrator setup links are removed when all five positions are assigned, and the setup page redirects to administrator sign-in without disabling sign-in itself.
- Revenue allocations use successful subscription invoices only, remain grouped by currency, and show the stated 2% unallocated remainder. Figures are indicative allocations, not payouts or legal equity.
- Marketing and Communications can save private announcement drafts; drafts are not sent or published.
- Per-request session/profile checks and user-token PostgREST repositories so database reads remain subject to RLS.
- Additive PostgreSQL migrations for 10-digit business UIDs, Head Office branches, branch assignments, role checks, session activity, sign-in throttling, and audit events, applied to the new NYNSA Supabase project.
- A pgTAP suite for business and branch visibility, membership visibility, selected table grants, and administrator role gates.
- Responsive sign-in/workspace UI with business and branch switching, owner billing read view, and shared-computer idle sign-out.
- GitHub Actions jobs for Python tests, frontend build/syntax checks, and local Supabase migration/RLS tests.

The administrator bootstrap and dashboards described above are deployed to the
live Vercel and Render services, and the migration is applied to the linked
Supabase project.
The username-authentication release (GitHub PR #1, commit `d913dd5`) is also
deployed to both services, and migration
`20261229170000_username_authentication.sql` is recorded in Supabase.
The administrator NYNSA ID release (GitHub PR #2, commit `4f5fad2`) is
deployed to both services. Migration
`20261229191500_admin_nynsa_id_authentication.sql` is applied to Supabase.

The password-only administrator authentication release (GitHub commit
`83650ff`, including the initial implementation in `c1423c5`) is deployed.
Migration `20261230100000_admin_password_login_without_mfa.sql` is applied to
the linked Supabase project. GitHub Actions run `52815923248` passed the
backend, frontend, and migration/RLS jobs. Render deployment
`dep-dcql3dqvcj2c73a0i550` is live, and Vercel production deployment
`dpl_6GkhTPZp7DWtof3geizi2yUKu7zP` is ready. Post-deployment checks confirmed
the administrator login and setup pages return HTTP 200, the administrator
login page no longer contains the MFA field, readiness reports the database
reachable, and an unauthenticated dashboard request returns HTTP 401.

## Incomplete product workflows

- The five NYNSA administrator dashboards are live. The latest verified production bootstrap status before this release had zero of five accounts created and all five positions available. The audited bootstrap window expires at 2026-12-30 19:51:02 UTC; removing accounts does not extend it.
- Company setup, branch creation/closure, branch transfers, owner/manager staff provisioning, temporary passwords, optional staff email, and CSV onboarding are not complete.
- Authenticator recovery is not complete. The Supabase SMTP provider and username-recovery email template remain unverified. Password and username recovery code paths are implemented, but actual Gmail delivery has not been tested with a real account.
- Permission overrides are stored in the schema but are not yet incorporated into the database permission evaluator.
- Payment processing, billing changes, company orders, and broader business operations are not implemented as complete live product workflows.
- The SQL RLS test covers platform business/branch metadata; there is no NYNSA orders table in this schema to prove order-row isolation.

## Verification and deployment status

- Latest local checks before this dashboard/settings release: 69 Python tests passed; backend compilation, frontend syntax checks for the business app and both administrator pages, `npm run build`, and `git diff --check` passed. The Docker-backed SQL/RLS suite still requires CI because the local Docker engine is unavailable.
- The administrator NYNSA ID release passed the local Python tests, backend compilation, frontend syntax checks, Vercel build, and isolated database/RLS CI. Production migration dry-run is up to date; a read-only aggregate check confirmed both existing administrator records have valid, distinct IDs without exposing personal fields.
- GitHub Actions passed all backend, frontend, and isolated Supabase migration/RLS jobs for release commit `d913dd5`. The PR's first database run found and fixed a pgTAP index assertion; the passing CI run validated the migration and full database test suite on a clean local Supabase instance.
- Migration `20261229170000_username_authentication.sql` is applied and recorded in the linked Supabase project. Render deployment `dep-dcput1vlot8c739mkfk0` and Vercel production deployment `dpl_A9DTFXDN7EBfCqoW6XTDqm5a2NZq` are live from release commit `d913dd5`.
- Post-deployment checks returned HTTP 200 for the Vercel home and administrator setup pages and Render `/health`; the username login route is present, and `/docs`, `/redoc`, and `/openapi.json` return 404. Vercel's CSP, `X-Content-Type-Options`, and `X-Frame-Options` headers were confirmed.
- On 2026-12-29, Render logged recovery HTTP 503 responses at 16:20:09 and 16:21:04 UTC. Supabase's Auth audit table had no recovery/password events in the checked window, and Render's access logs do not include the upstream Auth response. The recovery adapter's safe status/request-ID or network-exception diagnostics are deployed in commit `22be7d0`; they never log the account email, SMTP response body, or credentials. A real registered-account retry is needed to capture the upstream failure category.
- On 2026-12-29, Render access logs show the reported recovery and administrator-login HTTP 503s at 15:19:42 UTC, shortly after the API process started at 15:19:36 UTC. The available logs do not include response error codes or enough detail to establish the cause. A current recovery probe using a reserved `.invalid` address returned HTTP 200 without testing email delivery; a current invalid administrator-login probe returned the expected HTTP 401, showing the rate-limit, Auth, and failure-audit path is currently responding. No real administrator credentials were tested.
- Docker Desktop's Linux engine pipe is unavailable on this workstation. GitHub Actions started a clean Supabase stack, applied all migrations, and passed the 68-assertion pgTAP suite without touching production fixtures.
- The administrator bootstrap migration was applied on 2026-12-28 at 19:44:45 UTC. Its original 24-hour registration period ended at 2026-12-29 19:44:45 UTC; an explicit follow-up extended the database window through 2026-12-30 19:51:02 UTC and wrote `platform_admin.bootstrap_window_extended` to the audit table.
- Render has the private `PLATFORM_ADMIN_BOOTSTRAP_SECRET`; it is server-side only and never embedded in the frontend. The secret is configured. Before this release, the database bootstrap state was `OPEN` with zero administrator accounts and five positions remaining.
- The production `/admin-login.html` page and its script/styles return HTTP 200. It presents NYNSA ID/password sign-in and verified email recovery. The restricted `/admin-setup.html` flow now confirms the chosen username/password and displays the generated ID once.
- Production `/docs`, `/redoc`, and `/openapi.json` return 404 on Render. Vercel and Render responses include the configured CSP and security headers; API responses use `Cache-Control: no-store`.
- The live Vercel portal and setup page return HTTP 200, and Render `/health` and `/api/v1/ready` return HTTP 200 with the database reachable. Before this release, the setup page reported zero of five positions assigned and the extended 24-hour deadline.
- GitHub Actions run `52598684739` passed on the merged release: backend, frontend, and Docker-backed database/RLS jobs all succeeded, including 68 pgTAP assertions.
- Render deployment `dep-dcq0rd5g1s2s73emprpg` is live from commit `4f5fad2`; `/api/v1/ready` reports the database reachable. Vercel production deployment `dpl_9FxCD4tP9Pmy7PYLAmpwDYPrkK6L` serves the new administrator sign-in page.
- GitHub Actions workflow `52153341600` passed on commit `371cee1`: backend tests, frontend build/syntax checks, and Docker-backed local Supabase migration/RLS tests all succeeded.
- Created and linked Supabase project `nxzubwvjwetlbhzrdkbo` (`nynsa-tech-platform`, Frankfurt, free nano tier). All seven NYNSA migrations are recorded remotely. The PostgREST readiness query returned HTTP 200 after exposing `nynsa` and granting the server role read access only to the global product catalog.
- The original pgTAP script returned plan `1..27` through `supabase db query --linked --file`. The expanded administrator/RLS suite returned plan `1..60` and passed in the rollback-only transaction described above. The standard `supabase test db --linked` command remains Docker-dependent. Whole-project lint reports an error in Supabase's built-in `extensions.domain_type_is`; the NYNSA-owned functions had no findings in that lint result. A schema-filtered lint attempt could not establish its temporary database connection.
- The new project is on the free nano tier; it may pause after inactivity and has no automatic backups. Do not treat it as a production database for major businesses.
- Production frontend is deployed at https://nynsa-tech-platform.vercel.app. Its `/api/*` rewrite reaches Render.
- Render service `nynsa-tech-api` is configured with the new project's publishable and server-only API keys and deployed from release commit `d913dd5`. `/health` returns HTTP 200.
- Supabase legacy `anon` and `service_role` keys remain enabled pending approval to deactivate them. The Render service now uses the new key types; no Supabase key is configured in Vercel.
- The production recovery endpoint uses `https://nynsa-tech-platform.vercel.app/` as its redirect. Supabase's Site URL and Redirect URL allow-list were not verifiable from the available dashboard session; confirm both in Supabase before relying on recovery links. Gmail SMTP delivery is unverified; an API success response alone does not prove delivery, so confirm a real message in provider logs and the recipient inbox.
- The deployed Render and Supabase services remain on free tiers, and Vercel is on Hobby. No paid-plan upgrade was made.

Do not treat the whole platform as production-ready until the incomplete business workflows, production-tier hosting, backups/monitoring, and required tenant-isolation coverage are addressed.
