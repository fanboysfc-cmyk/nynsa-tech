# NYNSA TECH Implementation Status

## Implemented in the repository

- Business username/password sign-in remains separate from the platform administrator portal. The administrator portal uses a database-generated NYNSA ID plus password and MFA; a service-only database function resolves the ID to its private Supabase Auth email, and position/active status remain database-derived.
- Username recovery verifies the registered email through Supabase OTP or magic-link delivery, reveals the username only after server-side token verification, and ends the temporary Auth session. Administrator NYNSA ID recovery requires a verified email-OTP claim and active administrator record, reveals only the ID, and revokes the temporary Auth session. Password recovery remains a separate verified email-link flow.
- Restricted administrator bootstrap collects a chosen username, recovery email, and confirmed password, and displays the generated NYNSA ID once. Business invitation acceptance assigns an invitation username only if the Auth profile does not already have a global username; existing accounts receive deterministic non-email-derived recovery handles.
- Business context and role are selected or derived from the authenticated account's active database memberships; users cannot grant themselves access by typing a company, branch, or role.
- JWT verification, business/branch membership checks, MFA enforcement for owners, managers and administrators, session refresh/logout, password recovery, and forced password-change handling.
- First-time TOTP setup has a restricted API flow and accessible enrollment screen deployed in commit `371cee1`; the setup token does not establish a workspace session, which is only issued after verified MFA and context refresh.
- A five-seat NYNSA administrator bootstrap and role-specific dashboard implementation is now in the repository. The database enforces one CEO, CTO, COO, CFO, and Head of Marketing and Communications seat, and permanently rejects registration after its 24-hour deadline.
- Administrator bootstrap credentials are collected only on a separate, clearly labeled first-time setup page. The main sign-in document does not contain the bootstrap form or setup-code field; the setup page explicitly says it is invite-only.
- FastAPI documentation and OpenAPI routes are disabled when `APP_ENV=production`. Vercel and Render apply a restrictive same-origin Content Security Policy and security headers; API responses are marked `no-store`.
- Administrator dashboards use an authenticated, MFA-checked database summary function. Administrator records and Marketing announcement drafts are self-scoped under RLS; dashboards expose only their position's aggregate metrics and their own revenue allocation.
- Revenue allocations use successful subscription invoices only, remain grouped by currency, and show the stated 2% unallocated remainder. Figures are indicative allocations, not payouts or legal equity.
- Marketing and Communications can save private announcement drafts; drafts are not sent or published.
- Per-request session/profile checks and user-token PostgREST repositories so database reads remain subject to RLS.
- Additive PostgreSQL migrations for 10-digit business UIDs, Head Office branches, branch assignments, role checks, session activity, sign-in throttling, and audit events, applied to the new NYNSA Supabase project.
- A 60-assertion pgTAP suite for business and branch visibility, membership visibility, and selected table grants, executed against the linked project through Supabase's SQL query API.
- Responsive sign-in/workspace UI with business and branch switching, owner billing read view, and shared-computer idle sign-out.
- GitHub Actions jobs for Python tests, frontend build/syntax checks, and local Supabase migration/RLS tests.

The administrator bootstrap and dashboards described above are deployed to the
live Vercel and Render services, and the migration is applied to the linked
Supabase project.
The username-authentication release (GitHub PR #1, commit `d913dd5`) is also
deployed to both services, and migration
`20261229170000_username_authentication.sql` is recorded in Supabase.
The administrator NYNSA ID follow-on is currently awaiting validation and
deployment. Its migration is not applied to the production database.

## Incomplete product workflows

- The five NYNSA administrator dashboards are live. The production bootstrap status currently reports two of five administrator accounts created; each account must change its temporary password and complete MFA enrollment before accessing its dashboard.
- Company setup, branch creation/closure, branch transfers, owner/manager staff provisioning, temporary passwords, optional staff email, and CSV onboarding are not complete.
- Authenticator recovery is not complete. The Supabase SMTP provider and username-recovery email template remain unverified. Password and username recovery code paths are implemented, but actual Gmail delivery has not been tested with a real account.
- Permission overrides are stored in the schema but are not yet incorporated into the database permission evaluator.
- Payment processing, billing changes, company orders, and broader business operations are not implemented as complete live product workflows.
- The SQL RLS test covers platform business/branch metadata; there is no NYNSA orders table in this schema to prove order-row isolation.

## Verification and deployment status

- Latest local checks: 65 Python tests passed; backend compilation, frontend syntax validation for the business app and both administrator pages, `npm run build`, and `git diff --check` passed.
- The current administrator NYNSA ID changes pass the local Python tests, backend compilation, frontend syntax checks, and Vercel build. Production migration dry-run reports only `20261229191500_admin_nynsa_id_authentication.sql` as pending. The workstation's Docker Desktop engine is unavailable, so this change still needs the isolated database/RLS CI job before it can be applied.
- GitHub Actions passed all backend, frontend, and isolated Supabase migration/RLS jobs for release commit `d913dd5`. The PR's first database run found and fixed a pgTAP index assertion; the passing CI run validated the migration and full database test suite on a clean local Supabase instance.
- Migration `20261229170000_username_authentication.sql` is applied and recorded in the linked Supabase project. Render deployment `dep-dcput1vlot8c739mkfk0` and Vercel production deployment `dpl_A9DTFXDN7EBfCqoW6XTDqm5a2NZq` are live from release commit `d913dd5`.
- Post-deployment checks returned HTTP 200 for the Vercel home and administrator setup pages and Render `/health`; the username login route is present, and `/docs`, `/redoc`, and `/openapi.json` return 404. Vercel's CSP, `X-Content-Type-Options`, and `X-Frame-Options` headers were confirmed.
- On 2026-12-29, Render logged recovery HTTP 503 responses at 16:20:09 and 16:21:04 UTC. Supabase's Auth audit table had no recovery/password events in the checked window, and Render's access logs do not include the upstream Auth response. The recovery adapter's safe status/request-ID or network-exception diagnostics are deployed in commit `22be7d0`; they never log the account email, SMTP response body, or credentials. A real registered-account retry is needed to capture the upstream failure category.
- On 2026-12-29, Render access logs show the reported recovery and administrator-login HTTP 503s at 15:19:42 UTC, shortly after the API process started at 15:19:36 UTC. The available logs do not include response error codes or enough detail to establish the cause. A current recovery probe using a reserved `.invalid` address returned HTTP 200 without testing email delivery; a current invalid administrator-login probe returned the expected HTTP 401, showing the rate-limit, Auth, and failure-audit path is currently responding. No real administrator credentials were tested.
- Docker Desktop's Linux engine pipe is unavailable on this workstation. The current CI run successfully started a clean Supabase stack, applied all migrations, and passed the expanded 60-assertion pgTAP suite without touching production fixtures.
- The administrator bootstrap migration was applied on 2026-12-28 at 19:44:45 UTC. The database-enforced registration window is OPEN until 2026-12-29 at 19:44:45 UTC and will close permanently at that deadline or after all five seats are filled.
- Render has the private `PLATFORM_ADMIN_BOOTSTRAP_SECRET`; the live status endpoint confirms registration is enabled. The secret is server-side only and is never embedded in the frontend. The live status endpoint reports two administrator accounts created.
- The standalone `/admin-setup.html` page loads its same-origin script and includes the assigned-username field; no administrator account was created during deployment verification.
- Production `/docs`, `/redoc`, and `/openapi.json` return 404 on Render. Vercel and Render responses include the configured CSP and security headers; API responses use `Cache-Control: no-store`.
- The live Vercel portal and setup page return HTTP 200, the API rewrite reports bootstrap `OPEN`, and Render `/health` and `/api/v1/ready` return HTTP 200 with the database reachable. Protected API reads tested without a token return 401.
- GitHub Actions workflow `52370897693` passed on commit `711d922`: backend, frontend, and Docker-backed database/RLS jobs all succeeded.
- GitHub Actions workflow `52153341600` passed on commit `371cee1`: backend tests, frontend build/syntax checks, and Docker-backed local Supabase migration/RLS tests all succeeded.
- Created and linked Supabase project `nxzubwvjwetlbhzrdkbo` (`nynsa-tech-platform`, Frankfurt, free nano tier). All six NYNSA migrations are recorded remotely. The PostgREST readiness query returned HTTP 200 after exposing `nynsa` and granting the server role read access only to the global product catalog.
- The original pgTAP script returned plan `1..27` through `supabase db query --linked --file`. The expanded administrator/RLS suite returned plan `1..60` and passed in the rollback-only transaction described above. The standard `supabase test db --linked` command remains Docker-dependent. Whole-project lint reports an error in Supabase's built-in `extensions.domain_type_is`; the NYNSA-owned functions had no findings in that lint result. A schema-filtered lint attempt could not establish its temporary database connection.
- The new project is on the free nano tier; it may pause after inactivity and has no automatic backups. Do not treat it as a production database for major businesses.
- Production frontend is deployed at https://nynsa-tech-platform.vercel.app. Its `/api/*` rewrite reaches Render.
- Render service `nynsa-tech-api` is configured with the new project's publishable and server-only API keys and deployed from release commit `d913dd5`. `/health` returns HTTP 200.
- Supabase legacy `anon` and `service_role` keys remain enabled pending approval to deactivate them. The Render service now uses the new key types; no Supabase key is configured in Vercel.
- The production recovery endpoint uses `https://nynsa-tech-platform.vercel.app/` as its redirect. Supabase's Site URL and Redirect URL allow-list were not verifiable from the available dashboard session; confirm both in Supabase before relying on recovery links. Gmail SMTP delivery is unverified; an API success response alone does not prove delivery, so confirm a real message in provider logs and the recipient inbox.
- The deployed Render and Supabase services remain on free tiers, and Vercel is on Hobby. No paid-plan upgrade was made.

Do not treat the whole platform as production-ready until the incomplete business workflows, production-tier hosting, backups/monitoring, and required tenant-isolation coverage are addressed.
