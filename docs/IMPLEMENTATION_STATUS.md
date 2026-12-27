# NYNSA TECH Implementation Status

## Implemented in the repository

- Business-first sign-in and a separate NYNSA administrator sign-in, both routed through the FastAPI API and Supabase Auth.
- Staff sign-in does not ask for a Business UID; owners and managers must provide it. Server-side membership checks reject ambiguous same-name businesses.
- JWT verification, business/branch membership checks, MFA enforcement for owners, managers and administrators, session refresh/logout, password recovery, and forced password-change handling.
- First-time TOTP setup now has a restricted API flow and an accessible enrollment screen in the working tree; the setup token does not establish a workspace session, which is only issued after verified MFA and context refresh.
- Per-request session/profile checks and user-token PostgREST repositories so database reads remain subject to RLS.
- Additive PostgreSQL migrations for 10-digit business UIDs, Head Office branches, branch assignments, role checks, session activity, sign-in throttling, and audit events, applied to the new NYNSA Supabase project.
- A 27-assertion pgTAP suite for business and branch visibility, membership visibility, and selected table grants, executed against the linked project through Supabase's SQL query API.
- Responsive sign-in/workspace UI with business and branch switching, owner billing read view, and shared-computer idle sign-out.
- GitHub Actions jobs for Python tests, frontend build/syntax checks, and local Supabase migration/RLS tests.

These are repository implementations, not proof of a verified production deployment.

## Incomplete product workflows

- NYNSA administrator dashboards and position-specific actions are not implemented; the UI still identifies the workspace as unavailable.
- Company setup, branch creation/closure, branch transfers, owner/manager staff provisioning, temporary passwords, optional staff email, and CSV onboarding are not complete.
- Authenticator recovery and identity-checked account recovery are not complete. The first-time TOTP setup code passes local tests and the frontend build but is not deployed; no administrator account has been bootstrapped.
- Permission overrides are stored in the schema but are not yet incorporated into the database permission evaluator.
- Payment processing, billing changes, company orders, and broader business operations are not implemented as complete live product workflows.
- The SQL RLS test covers platform business/branch metadata; there is no NYNSA orders table in this schema to prove order-row isolation.

## Verification and deployment status

- Latest local checks: Python compilation and 41 Python tests passed; `npm run build`, JavaScript syntax validation, and `git diff --check` passed.
- GitHub Actions workflow passed on commit `3778f65`: backend tests, frontend build/syntax checks, and Docker-backed local Supabase migration/RLS tests all succeeded.
- Created and linked Supabase project `nxzubwvjwetlbhzrdkbo` (`nynsa-tech-platform`, Frankfurt, free nano tier). All four NYNSA migrations are recorded remotely. The PostgREST readiness query returned HTTP 200 after exposing `nynsa` and granting the server role read access only to the global product catalog.
- The pgTAP script returned plan `1..27` through `supabase db query --linked --file`. The standard `supabase test db --linked` command remains Docker-dependent. Whole-project lint reports an error in Supabase's built-in `extensions.domain_type_is`; the NYNSA-owned functions had no findings in that lint result. A schema-filtered lint attempt could not establish its temporary database connection.
- The new project is on the free nano tier; it may pause after inactivity and has no automatic backups. Do not treat it as a production database for major businesses.
- Production frontend is deployed at https://nynsa-tech-platform.vercel.app. Its `/api/*` rewrite reaches Render.
- Render service `nynsa-tech-api` is configured with the new project's publishable and server-only API keys and deployed from commit `3778f65`. `/health` and `/api/v1/ready` both return HTTP 200; the readiness response confirms the database is reachable.
- Supabase legacy `anon` and `service_role` keys remain enabled pending approval to deactivate them. The Render service now uses the new key types; no Supabase key is configured in Vercel.
- Custom SMTP is not configured, so recovery/invitation email delivery is not production-ready. Account provisioning and first-user setup are also incomplete.
- The deployed Render and Supabase services remain on free tiers, and Vercel is on Hobby. No paid-plan upgrade was made.

Do not treat the platform as production-ready until the incomplete workflows are implemented and the database migration and tenant-isolation tests pass against a verified test environment.
