# NYNSA TECH Implementation Status

## Implemented in the repository

- Business-first sign-in and a separate NYNSA administrator sign-in, both routed through the FastAPI API and Supabase Auth.
- Staff sign-in does not ask for a Business UID; owners and managers must provide it. Server-side membership checks reject ambiguous same-name businesses.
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
- A 27-assertion pgTAP suite for business and branch visibility, membership visibility, and selected table grants, executed against the linked project through Supabase's SQL query API.
- Responsive sign-in/workspace UI with business and branch switching, owner billing read view, and shared-computer idle sign-out.
- GitHub Actions jobs for Python tests, frontend build/syntax checks, and local Supabase migration/RLS tests.

The administrator bootstrap and dashboards described above are deployed to the
live Vercel and Render services, and the migration is applied to the linked
Supabase project.

## Incomplete product workflows

- The five NYNSA administrator dashboards are live. The production bootstrap status currently reports two of five administrator accounts created; each account must change its temporary password and complete MFA enrollment before accessing its dashboard.
- Company setup, branch creation/closure, branch transfers, owner/manager staff provisioning, temporary passwords, optional staff email, and CSV onboarding are not complete.
- Authenticator recovery and identity-checked account recovery are not complete. Supabase email authentication is enabled and SMTP has been configured, but delivery has not been independently verified in Resend or a recipient inbox. The portal now consumes Supabase recovery-link tokens and allows a verified email-OTP session to update only its own password before requiring a fresh sign-in.
- Permission overrides are stored in the schema but are not yet incorporated into the database permission evaluator.
- Payment processing, billing changes, company orders, and broader business operations are not implemented as complete live product workflows.
- The SQL RLS test covers platform business/branch metadata; there is no NYNSA orders table in this schema to prove order-row isolation.

## Verification and deployment status

- Latest local checks: 55 Python tests passed; `npm run build`, JavaScript syntax validation for both frontend entry points, and `git diff --check` passed.
- Docker Desktop's Linux engine pipe was unavailable, so `supabase test db` could not connect to local PostgreSQL. As a workaround, the new migration and expanded 60-assertion pgTAP suite passed against the linked Supabase database inside a single `BEGIN`/`ROLLBACK` transaction; the migration was not applied or persisted.
- The administrator bootstrap migration was applied on 2026-12-28 at 19:44:45 UTC. The database-enforced registration window is OPEN until 2026-12-29 at 19:44:45 UTC and will close permanently at that deadline or after all five seats are filled.
- Render has the private `PLATFORM_ADMIN_BOOTSTRAP_SECRET`; the live status endpoint confirms registration is enabled. The secret is server-side only and is never embedded in the frontend. The live status endpoint reports two administrator accounts created.
- Commit `830bd64` is deployed to Render and Vercel. The standalone `/admin-setup.html` page loads its same-origin script and reports the live bootstrap state; no administrator account was created during verification.
- Production `/docs`, `/redoc`, and `/openapi.json` return 404 on Render. Vercel and Render responses include the configured CSP and security headers; API responses use `Cache-Control: no-store`.
- The live Vercel portal and setup page return HTTP 200, the API rewrite reports bootstrap `OPEN`, and Render `/health` and `/api/v1/ready` return HTTP 200 with the database reachable. Protected API reads tested without a token return 401.
- GitHub Actions workflow `52370897693` passed on commit `711d922`: backend, frontend, and Docker-backed database/RLS jobs all succeeded.
- GitHub Actions workflow `52153341600` passed on commit `371cee1`: backend tests, frontend build/syntax checks, and Docker-backed local Supabase migration/RLS tests all succeeded.
- Created and linked Supabase project `nxzubwvjwetlbhzrdkbo` (`nynsa-tech-platform`, Frankfurt, free nano tier). All five NYNSA migrations are recorded remotely. The PostgREST readiness query returned HTTP 200 after exposing `nynsa` and granting the server role read access only to the global product catalog.
- The original pgTAP script returned plan `1..27` through `supabase db query --linked --file`. The expanded administrator/RLS suite returned plan `1..60` and passed in the rollback-only transaction described above. The standard `supabase test db --linked` command remains Docker-dependent. Whole-project lint reports an error in Supabase's built-in `extensions.domain_type_is`; the NYNSA-owned functions had no findings in that lint result. A schema-filtered lint attempt could not establish its temporary database connection.
- The new project is on the free nano tier; it may pause after inactivity and has no automatic backups. Do not treat it as a production database for major businesses.
- Production frontend is deployed at https://nynsa-tech-platform.vercel.app. Its `/api/*` rewrite reaches Render.
- Render service `nynsa-tech-api` is configured with the new project's publishable and server-only API keys and deployed from commit `df6c7c2`. `/health` and `/api/v1/ready` both return HTTP 200; the readiness response confirms the database is reachable.
- Supabase legacy `anon` and `service_role` keys remain enabled pending approval to deactivate them. The Render service now uses the new key types; no Supabase key is configured in Vercel.
- Supabase SMTP settings have been saved for Resend and Email auth is enabled. Recovery API success is not proof of delivery; check Resend delivery events and the recipient inbox. The recovery redirect uses `https://nynsa-tech-platform.vercel.app/`, which must remain in Supabase's redirect allow-list.
- The deployed Render and Supabase services remain on free tiers, and Vercel is on Hobby. No paid-plan upgrade was made.

Do not treat the whole platform as production-ready until the incomplete business workflows, production-tier hosting, backups/monitoring, and required tenant-isolation coverage are addressed.
