# NYNSA TECH Authentication and Access Workflow

## Architecture and trust boundaries

- **Vercel frontend:** presents business-first sign-in, administrator sign-in, workspace navigation, and interaction state. It does not grant access.
- **FastAPI on Render:** authenticates through Supabase Auth, validates identity and current business context, applies business rules, and returns only authorized results.
- **Supabase Auth and PostgreSQL:** manage credentials and sessions; PostgreSQL RLS is the final data boundary, including requests made directly to the Supabase Data API.
- **GitHub:** stores code and runs backend, frontend, migration, and RLS checks on changes.

The browser must never receive the Supabase secret/service key. Read company data with the user's access token so RLS is applied. Use the server-only key only for narrowly scoped operations such as resolving a Staff ID, recording immutable audit events, or changing server-controlled account state after authorization.

## Organisation model

`NYNSA -> business -> branches -> memberships -> branch assignments`

- A business UID is ten numeric characters stored as text. Its first four digits are unique across businesses.
- Every business has one Head Office branch. A branch is closed by deactivation, preserving history.
- A membership belongs to one person and one business. Staff ID is text, business-scoped, and independent of branch.
- Owners cover all active branches. Managers and staff receive branch assignments; a person may have different roles in different branches and may belong to multiple businesses.
- Switching business or branch reloads authorization context and clears the visible business data.
- Roles and permissions live in database tables, not user-editable Auth metadata. Server checks and RLS must enforce business, branch, status, subscription, permission, and required MFA level.

## Sign-in

The business form is the primary path. NYNSA Administrator sign-in is a secondary link; only the chosen form is displayed.

**Business sign-in** asks for the registered business name, role, email or Staff ID, and password. Owners and managers must also enter the Business UID; staff do not see or enter it. Staff ID lookup resolves the existing Auth account by Staff ID and then checks that exact membership, the entered business name, and active branch assignment. It must not derive an email address from the Staff ID. If a Staff ID is ambiguous, or an email sign-in matches multiple same-name businesses, sign-in is refused rather than choosing a business. The role, name, business, and branch supplied by the form are comparison values only and never grant access. Business-name comparison ignores case and repeated whitespace.

**Administrator sign-in** is a separate portal. It asks for the administrator's generated NYNSA ID and password; it does not ask for an authenticator code, email, or position. Supabase Auth continues to manage the password using the private recovery email behind the scenes. The API resolves the ID to its Auth account through a service-role-only database function, then derives the position, active status, and dashboard destination from platform-admin records. The ID has the form `NYN-XXXX-XXXX` and is unique regardless of letter case. Usernames are profile labels, not administrator login credentials.

Every attempt goes through the API. Public sign-up is disabled; accounts are provisioned through approved invitations or owner/admin workflows. Incorrect identifiers, position, password, or business details return the same generic sign-in message. Failed attempts are rate-limited per account and IP and audited. Forwarded IP values are trusted only from configured proxies; Auth IP forwarding must also be configured in Supabase.

Business owners and managers require verified MFA for protected business access. Their enrollment and recovery workflows remain separate from platform-administrator authentication. Platform administrators use password-only sign-in; their selected permanent setup password is not subject to forced-change onboarding, and MFA enrollment is not required to enter an administrator dashboard. Initial administrator setup remains invitation-only and protected by the server-side one-time setup code and database-enforced position availability. Setup collects and confirms the chosen username and password, displays the generated NYNSA ID once, and uses database-derived role and dashboard access checks.

After successful administrator sign-in, the browser stores the server-issued tokens together with the administrator portal, database-derived position, and dashboard destination. On navigation or refresh, it restores that portal and validates the session through `/api/v1/me`; the endpoint must await the account lookup and forward the original Authorization header. A 401 ends the local session. A 403 reports insufficient access, while 500/503 and network failures preserve the saved session so a temporary backend problem does not force a new sign-in. The administrator dashboard RPC still checks the active session, account, and administrator role using the user's token.

## Every protected request

1. The browser sends its access token, selected business, and selected branch.
2. The API validates token signature, expiry, issuer, audience, subject, and session identifier.
3. The API checks that the account and session remain active, the membership and branch assignment are current, the business and subscription permit access, and the role/MFA level authorizes the action. Administrator access uses its active platform-admin record and position-specific permissions; business-owner and manager MFA checks are unchanged.
4. Data reads use the user's access token. PostgreSQL RLS independently enforces tenant and branch access.
5. The API returns only permitted rows and records required audit events.

An expired or revoked session requires sign-in again. A suspended account is refused. An inactive subscription directs the owner to billing and tells other users to contact the owner. A wrong branch or insufficient permission is denied; a record belonging to another business is reported as not found.

## Role boundaries

| Action | Owner | Manager | Staff |
| --- | --- | --- | --- |
| See company data | All branches | Assigned branches | Assigned branch and duties |
| Add or close branches | Yes | No | No |
| Appoint managers | Yes | No | No |
| Add staff | Yes; manager only if owner allows | If explicitly allowed | No |
| Move staff | Yes | No | No |
| Suspend staff | Yes | Assigned branches only | No |
| Billing | Yes | No | No |
| Audit log | Whole business | Assigned branches | Own activity |

Managers cannot act on owners or other managers. Each operation must check the target's role and branch assignment, not merely the actor's role.

NYNSA administrator capabilities are position-specific. Platform admins must not access company records unless an owner grants time-limited, audited support access. CEO, COO, CTO, CFO, and Head of Marketing permissions must be implemented explicitly; a submitted title is never authority.

## Provisioning, recovery, and membership changes

1. An authorized NYNSA admin registers the business, owner email, and subscription.
2. The system creates the business UID and Head Office branch.
3. The owner accepts an invitation, sets a password, and enrolls MFA.
4. The owner creates branches, appoints managers, and adds staff. Staff ID is unique within the business, email may be absent, and large-company onboarding may use CSV.
5. First sign-in with a temporary password requires a password change; staff without email are prompted to add one.
6. Email-based password recovery uses a secure reset link. Administrator NYNSA ID recovery accepts an email OTP or magic link, verifies the email-OTP claim and active administrator record on the server, returns only the NYNSA ID, and revokes the temporary Auth session. For business accounts without email, an authorized owner or branch manager issues a temporary password; the account remains restricted until it changes that password.
7. Adding an email to a placeholder account requires verification and the server-side Auth admin flow. Joining another business requires consent through the user's own verified email.
8. Suspension or departure deactivates only that business membership. Branch closure deactivates the branch; assigned members need reassignment before regaining branch access.
9. Staff-ID changes are requested and approved by an authorized owner/manager; users cannot edit their own Staff ID.
10. Lost MFA factors for business owners and managers require an identity check and the appropriate owner/NYNSA recovery authority.

These are required workflows. See [implementation status](./IMPLEMENTATION_STATUS.md) for what is currently implemented versus outstanding.

## Sessions and audit

- Maximum session lifetime: four days. Inactivity target: one day; shared branch computers sign out after 15 minutes of browser inactivity.
- Access tokens last one hour. The API checks that the session still exists and tracks last activity; the browser keeps session state in `sessionStorage`.
- Logout uses Supabase local scope, clears this application's session and business data, and returns to business sign-in.
- Audit records cover sign-ins/failures, MFA, account changes, business/branch/staff changes, role changes, refused requests, support access, and logout. Application users may add records only through authorized server flows; they cannot edit or delete audit history.
- Deleting an Auth account preserves its audit events and clears only the deleted actor's `actor_id` reference.

## Data model and testing

Core records include `admins`, `businesses`, `branches`, `profiles`, `memberships`, `branch_assignments`, `permissions`, `audit_events`, subscriptions, and company data. Business UIDs and Staff IDs remain text to preserve leading zeroes. Company records carry business and branch identifiers with indexes and RLS.

Run Python and frontend checks plus local Supabase migration/RLS tests before proposing a production migration. RLS tests must prove that different businesses cannot read one another's rows and that users cannot read branches outside their assignments. The current platform migration tests branch and business metadata; they do not prove access control for a not-yet-implemented orders data model.
