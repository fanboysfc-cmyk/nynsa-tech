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

Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and the server-only
`SUPABASE_SECRET_KEY` in the API environment. Never expose the secret key to
the frontend. `SUPABASE_JWT_SECRET` is only needed for projects that still
sign access tokens with HS256. Configure trusted proxy CIDRs in
`TRUSTED_PROXY_IPS` before relying on forwarded client IPs for per-IP throttles.
Supabase IP forwarding must also be enabled in the project settings for the
`Sb-Forwarded-For` header to affect Auth rate limiting. Expose the `nynsa`
schema through the Supabase Data API and include it in the API search path;
the repositories select it with PostgREST profile headers. Render starts
Uvicorn with proxy-header rewriting disabled; only the API's explicitly
configured trusted proxy CIDRs may supply a forwarded client address.

The NYNSA migration set has been applied to the new `nynsa-tech-platform`
Supabase project (`nxzubwvjwetlbhzrdkbo`, Frankfurt). The historical Clothing
Retail OS project was not modified. The project exposes the `nynsa` schema, and
the 27-assertion RLS suite completed against it through the linked Supabase SQL
query API. `supabase test db` still needs Docker to run its `pg_prove` container
on this workstation. Never use the service key for tenant data reads: API
repositories use the caller's access token so PostgreSQL RLS applies.

At business sign-in, owners and managers provide the Business UID; staff do
not. Staff can use their business name and Staff ID or email. The API still
checks the authenticated account's active membership and branch role, and
refuses ambiguous matches.

The local Supabase configuration exposes the `nynsa` schema and disables
public sign-up. With Docker running, validate database changes using:

```powershell
supabase start
supabase db reset --local
supabase test db --local
```

GitHub Actions is configured to run these database tests alongside the backend
and frontend checks on pushes and pull requests, and the `CI` workflow can also
be started manually from GitHub Actions. The workflow is local and has not yet
been published to GitHub. The new Supabase project uses the free nano tier,
which may pause after inactivity and has no automatic backups; it is a
development/staging target, not suitable for major-business production.

## Deployment readiness

The Render blueprint keeps its existing free plan to avoid unapproved charges.
Large-company production use still requires an approved paid Render instance,
Vercel Pro, verified Supabase project settings, configured secrets, deployed
and tested migrations, and automated tenant-isolation tests.

