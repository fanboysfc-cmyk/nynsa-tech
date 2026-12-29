# NYNSA TECH Platform

The NYNSA TECH platform uses a Vercel-hosted frontend, a FastAPI service, and
Supabase Auth/PostgreSQL. The API validates Supabase access tokens and business
membership before returning a session; PostgreSQL RLS remains the final tenant
and branch boundary.

## Start locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[test]"
python -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Password sign-in requires a configured Supabase
project and is intentionally unavailable in an unconfigured development
environment; local in-memory test identities are not accepted by the login
routes.

## Supabase configuration

Set `SUPABASE_URL`, `SUPABASE_ANON_KEY` (the publishable key), and the server-only
`SUPABASE_SECRET_KEY` in the API environment. Never expose the secret key to
the frontend. `SUPABASE_JWT_SECRET` is only needed for projects that still
sign access tokens with HS256. Configure trusted proxy CIDRs in
`TRUSTED_PROXY_IPS` when the hosting platform does not provide trusted proxy
header handling. Render's Python runtime sets `FORWARDED_ALLOW_IPS=*`, and the
API uses Uvicorn's forwarded client address for per-IP throttles.
The API sends that validated address to Supabase Auth in `Sb-Forwarded-For`.
Expose the `nynsa` schema through the Supabase Data API and include it in the
API search path;
the repositories select it with PostgREST profile headers.

The NYNSA migration set has been applied to the new `nynsa-tech-platform`
Supabase project (`nxzubwvjwetlbhzrdkbo`, Frankfurt). The historical Clothing
Retail OS project was not modified. The project exposes the `nynsa` schema, and
the 27-assertion RLS suite completed against it through the linked Supabase SQL
query API. `supabase test db` still needs Docker to run its `pg_prove` container
on this workstation. Never use the service key for tenant data reads: API
repositories use the caller's access token so PostgreSQL RLS applies.

Users sign in with a unique username and password. Supabase continues to manage
passwords; the API resolves usernames to Auth identities through a server-only
database function, then checks the account and assigned access context before
issuing a session. If an account has multiple business roles, the user selects
one after authenticating. Public sign-up remains disabled. Administrator
bootstrap and business invitations assign usernames; existing accounts receive
non-email-derived recovery handles from the username migration.

Forgot-username recovery verifies control of the registered email with a
Supabase one-time code or magic link. The frontend consumes magic-link tokens
without storing them and asks the API to revoke the temporary Auth session
before revealing the username. Password recovery remains a separate email-link
flow. Actual email delivery depends on the configured Supabase SMTP provider
and its email template; it must be tested with a real account.

The username-authentication release was deployed to the live services on
2026-12-29 (release commit `d913dd5`). Its migration is recorded in the linked
Supabase project, and the production sign-in and administrator setup pages now
use the username flow. CI passed the backend, frontend, and isolated
Supabase/RLS jobs for this release. Real Gmail recovery delivery and the
Supabase recovery redirect/template still need end-to-end verification.

The local Supabase configuration exposes the `nynsa` schema and disables
public sign-up. With Docker running, validate database changes using:

```powershell
supabase start
supabase db reset --local
supabase test db --local
```

GitHub Actions runs these database tests alongside the backend and frontend
checks on pushes and pull requests. All three CI jobs passed on release commit
`d913dd5`, including the Docker-backed local migration and RLS tests. The new
Supabase project uses the free nano tier, which may pause after inactivity and
has no automatic backups; it is a development/staging target, not suitable for
major-business production.

## Live deployment

The frontend is live at https://nynsa-tech-platform.vercel.app. The FastAPI
service is live at https://nynsa-tech-api.onrender.com; its health and
database-readiness probes return HTTP 200, and Vercel's `/api/*` rewrite reaches
the API. Render uses the new Supabase publishable and server-only keys.

This is a deployed foundation, not a production-ready business platform.
Company/staff onboarding, administrator workflows, MFA enrollment and recovery,
orders, billing, permission overrides, and custom SMTP still need completion.
Legacy Supabase API keys remain enabled and must be retired after confirming all
clients use the new keys. Supabase and Render are on free tiers; Vercel is not
approved for commercial production use on the Hobby plan. No paid plans were
enabled.

