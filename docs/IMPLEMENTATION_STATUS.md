# NYNSA TECH Implementation Status

## Implemented in the repository

- Business-first sign-in and a separate NYNSA administrator sign-in, both routed through the FastAPI API and Supabase Auth.
- Staff sign-in does not ask for a Business UID; owners and managers must provide it. Server-side membership checks reject ambiguous same-name businesses.
- JWT verification, business/branch membership checks, MFA enforcement for owners, managers and administrators, session refresh/logout, password recovery, and forced password-change handling.
- Per-request session/profile checks and user-token PostgREST repositories so database reads remain subject to RLS.
- Additive PostgreSQL migrations for 10-digit business UIDs, Head Office branches, branch assignments, role checks, session activity, sign-in throttling, and audit events, applied to the new NYNSA Supabase project.
- A 27-assertion pgTAP suite for business and branch visibility, membership visibility, and selected table grants, executed against the linked project through Supabase's SQL query API.
- Responsive sign-in/workspace UI with business and branch switching, owner billing read view, and shared-computer idle sign-out.
- GitHub Actions jobs for Python tests, frontend build/syntax checks, and local Supabase migration/RLS tests.

These are repository implementations, not proof of a verified production deployment.

## Incomplete product workflows

- NYNSA administrator dashboards and position-specific actions are not implemented; the UI still identifies the workspace as unavailable.
- Company setup, branch creation/closure, branch transfers, owner/manager staff provisioning, temporary passwords, optional staff email, and CSV onboarding are not complete.
- Authenticator enrollment/recovery and identity-checked account recovery are not complete. MFA is required for protected roles, but first-time setup needs a user-facing workflow.
- Permission overrides are stored in the schema but are not yet incorporated into the database permission evaluator.
- Payment processing, billing changes, company orders, and broader business operations are not implemented as complete live product workflows.
- The SQL RLS test covers platform business/branch metadata; there is no NYNSA orders table in this schema to prove order-row isolation.

## Verification and deployment status

- Latest local checks: Python compilation and 30 Python tests passed; `npm run build` passed; `git diff --check` passed.
- Created and linked Supabase project `nxzubwvjwetlbhzrdkbo` (`nynsa-tech-platform`, Frankfurt, free nano tier). All four NYNSA migrations are recorded remotely. The PostgREST readiness query returned HTTP 200 after exposing `nynsa` and granting the server role read access only to the global product catalog.
- The pgTAP script returned plan `1..27` through `supabase db query --linked --file`. The standard `supabase test db --linked` command remains Docker-dependent. Whole-project lint reports an error in Supabase's built-in `extensions.domain_type_is`; the NYNSA-owned functions had no findings in that lint result. A schema-filtered lint attempt could not establish its temporary database connection.
- The new project is on the free nano tier; it may pause after inactivity and has no automatic backups. Do not treat it as a production database for major businesses.
- The production readiness probe change has not been deployed to Render. Render's dashboard requires a separate SSO sign-in, and the CLI does not expose environment-variable updates; production Supabase keys have not been installed in Render.
- The GitHub Actions workflow is local but has not been published, so there is no hosted CI result yet.
- A Vercel preview is deployed at https://nynsa-tech-platform-r8u93pq7p-lumora10.vercel.app. A separate production-target deployment was created with domain promotion disabled; the existing production domain was not changed. Both unique deployment URLs are protected by the Vercel project's SSO setting.
- The deployed Render API has not been configured against the new database and is not verified healthy. `render.yaml` now points at the new project and Vercel production origin, but production activation still requires configuring secret keys, trusted proxy ranges, custom SMTP, approved hosting plans, and a deployment. The existing production website has not been updated by this task.

Do not treat the platform as production-ready until the incomplete workflows are implemented and the database migration and tenant-isolation tests pass against a verified test environment.
