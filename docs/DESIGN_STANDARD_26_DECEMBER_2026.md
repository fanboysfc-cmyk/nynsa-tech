# NYNSA TECH — AUTONOMOUS REPOSITORY DISCOVERY, PLATFORM IMPLEMENTATION AND VERIFICATION
**Execution mode: Autonomous engineering.**
**Priority: Correctness, preservation of existing work, security, and a working implementation.**
**Do not stop after planning. Do not ask the user to locate the repository. Do not wait for the user to make ordinary technical decisions.**

You are acting as the principal software architect, senior full-stack engineer, database/security engineer, QA engineer and technical documentation lead for NYNSA TECH.

The user will be away for approximately an hour. During that time, independently locate the correct project, choose the safest working arrangement, implement as much of the approved platform as can be completed reliably, test it, and leave a review-ready result.

The user's intention is to return to inspect the work and make further adjustments. Therefore, preserve all existing work and make your changes easy to review.

---

# 1. PRIMARY OBJECTIVE
Build the **NYNSA TECH unified technology platform**, not a marketing website and not another isolated RetailOS application.

The platform is intended to bring the following product divisions together under one secure platform:

1. **RetailOS** — retail management, inventory, point of sale and business operations.
2. **NYNSA AI** — AI products, assistants and business automation.
3. **NYNSA Web** — web development products and services.
4. **NYNSA Systems** — business systems and workflow automation.
5. **NYNSA Robotics** — robotics and physical engineering products.
These are modules within one platform. They should share identity, tenant management, memberships, role-based permissions, product entitlements, subscriptions, billing, notifications, audit records and support infrastructure.

The result must be a coherent, extensible, secure software platform with a functioning implementation foundation.

Do not create five unrelated applications or five production databases.

Do not represent planned products as completed or operational.

# 2. AUTONOMOUS REPOSITORY DISCOVERY — DO THIS FIRST
The user has explicitly authorised you to find the canonical repository yourself.

You must not ask the user for its path.

## 2.1 Inspect the current environment
Begin by identifying:

- Current VS Code workspace and absolute path.
- Current working directory.
- Whether the workspace is a Git repository.
- Git branch, remote origins and working-tree state.
- Existing project files and documentation.
- Whether GitHub CLI or an authenticated GitHub integration is available.
- Whether the installed Supabase plugin and its skills are actually loaded in this agent session.
Do not assume the current workspace is the correct project. A previous agent found that the active workspace was a scratch directory.

## 2.2 Search for the canonical project
Search sensible locations first, including:

- The current VS Code workspace.
- The user's normal project and development directories.
- Desktop and Documents, where relevant.
- Existing local Git repositories.
- Recent accessible Copilot workspace/conversation context.
- The authenticated GitHub account's repositories, if GitHub access is available.
Use targeted searches. Do not indiscriminately scan the entire disk or access unrelated private data.

Inspect Git remotes, repository names, descriptions, README files, project structure, commit history and existing Phase 1/Phase 2 documentation.

The expected repository is a **new private repository specifically intended for the unified NYNSA TECH platform**.

## 2.3 Strictly exclude unrelated projects
Do not mistake any of these for the canonical repository:

- The older Clothing Retail OS repository located previously under a Copilot chats directory.
- The NYNSA TECH marketing website repository.
- The Keyway Home Discovery repository.
- A temporary workspace or scratch directory.
- Any unrelated repository merely containing the word NYNSA.
The old Clothing Retail OS codebase and its database are relevant legacy resources for the RetailOS module, but they are not the canonical home for the unified platform.

## 2.4 Choose the working arrangement
Apply the following decision hierarchy:

**Case A — Correct local repository found and usable**

Work directly in that repository.

First inspect `git status`. Preserve pre-existing changes. If the working tree is clean, create a clearly named local implementation branch such as:

`agent/phase-3-platform-implementation`

Check whether the branch already exists before creating or switching to it.

If the working tree is already dirty, do not reset, discard, stash, overwrite or otherwise disturb pre-existing changes. Stay on the current branch and protect all existing modifications. Avoid editing files already modified by the user unless absolutely necessary and safe.

**Case B — Correct GitHub repository found, but no usable local copy exists**

Clone the verified repository into a separate, clean development location under the user's project area.

Use a sensible directory name such as:

`NYNSA-TECH-PLATFORM`

Before cloning, confirm that the destination does not contain existing user work. Never delete or overwrite an existing folder to make room.

Verify the cloned repository's remote origin, repository identity, default branch and project documentation before editing anything.

Create a local implementation branch after cloning. Do not push it.

**Case C — A local copy exists but is unsuitable for safe implementation**

Inspect the remote and existing working-tree state. Where a verified remote exists, use a clean clone in a separate location rather than damaging or overwriting the original checkout. Preserve and report any important uncommitted work that the clone does not contain.

**Case D — More than one plausible canonical repository exists**

Compare repository ownership, descriptions, remotes, documentation, project purpose and Phase 1 audit materials. Select only when the evidence establishes the correct repository.

**Case E — No canonical repository can be established**

Do not create an unrelated replacement repository. Do not modify the old RetailOS or marketing repository. Stop repository-specific implementation and report exactly what you searched, what candidates were found and why none could safely be confirmed.

This is the only discovery situation in which you should stop for lack of user input. Never guess the identity of the canonical repository.

## 2.5 Git preservation rules

- Never use destructive commands such as `git reset --hard`, `git clean -fd`, or `git checkout .`.
- Never overwrite user files to force a clean working tree.
- Never amend or rewrite existing commits.
- Never push, publish, deploy or create a pull request.
- Do not commit automatically. Leave the changes available for the user's review.
- Do not change repository visibility or GitHub permissions.
- Do not create a new GitHub repository.
**At the end, report the exact working directory, repository remote, branch and Git status.**

---

# 3. READ THE AUTHORITATIVE PROJECT MATERIAL BEFORE IMPLEMENTING
Once the correct repository is established, inspect its complete structure and read the relevant documents before making architectural changes.

Read, where available:

- Phase 1 audit documentation.
- The Phase 2 database security audit.
- The Phase 2 findings register.
- The Phase 2 platform gap analysis.
- The Phase 2 remediation roadmap.
- The remote audit and other existing technical documentation.
- The complete 1,043-line evidence snapshot supplied earlier in this work.
- The approved design standard dated **26 December 2026**.
The four Phase 2 documents expected include:

- `docs/PHASE_2_DATABASE_SECURITY_AUDIT.md`
- `docs/PHASE_2_FINDINGS_REGISTER.md`
- `docs/PHASE_2_PLATFORM_GAP_ANALYSIS.md`
- `docs/PHASE_2_REMEDIATION_ROADMAP.md`
Use the actual files and accessible evidence, not assumptions about their contents.

Read long evidence files in manageable chunks until the entire relevant source has been examined. Do not silently skip sections.

## 3.1 Evidence reconciliation
Reconcile the 1,043-line evidence snapshot against the four Phase 2 documents.

Update only discrepancies established by the evidence.

For each significant finding, distinguish:

- Currently verified.
- Previously observed but not reverified.
- Inferred.
- Unverified because access was unavailable.
- Remediated locally but not applied to production.
- Requires a separate production change and approval.
Never convert a historical observation into a current fact.

Never invent database tables, columns, policies, functions, triggers, migration results or successful production checks.

If an authoritative source is inaccessible, report that limitation and continue with work that does not depend on it.

Do not rewrite the audit merely to make it appear complete.

## 3.2 Design standard availability
The 26 December 2026 design standard is authoritative.

If the original document is available, read it in full and follow it.

If it is not available, use the requirements in Section 10 below as the minimum standard, clearly document that the original source could not be independently inspected, and do not claim that you read it.

---

# 4. APPROVED TECHNOLOGY ARCHITECTURE
Use this architecture unless the canonical repository already contains a documented, approved implementation decision that must be preserved.

Layer | Approved technology

Frontend | HTML, CSS and JavaScript

Backend | Python with FastAPI

Database | Supabase PostgreSQL

Authentication | Supabase Auth

File storage | Supabase Storage

Frontend hosting | Vercel

Backend hosting | Render

AI provider abstraction | GroqCloud as the initial candidate

Source control | GitHub

Architecture | Modular monolith initially
Important:

- Do not introduce React simply because it is familiar or convenient.
- Do not introduce microservices without a demonstrated need.
- Do not create separate production databases for each product module.
- Do not introduce unnecessary frameworks or dependencies.
- Preserve existing approved decisions and working code.
- Keep frontend, backend and database responsibilities clearly separated.
Inspect the repository before selecting its exact directory structure. Prefer a consistent existing structure where one already exists.

The implementation should be maintainable, documented and suitable for future development by a small engineering team.

---

# 5. PLATFORM DOMAIN AND SHARED SERVICES
Implement the shared platform foundation first. Every module must depend on these shared services rather than inventing its own identity and permission system.

The shared domain should cover:

- User identities.
- Business tenants.
- Business membership.
- Roles and granular permissions.
- Founder/platform administration.
- Product/module registry.
- Product availability.
- Product entitlements.
- Subscription plans and subscriptions.
- Invoices and payment records.
- Notification events and delivery infrastructure.
- Audit records.
- Support records.
- Business onboarding and approval.
- Workspace selection and tenant context.
Use clear domain boundaries and avoid duplicated business rules.

## 5.1 Product availability
Support these product states:

- `PLANNED`
- `IN_DEVELOPMENT`
- `AVAILABLE`
- `MAINTENANCE`
- `DISABLED`
- `RETIRED`
Product availability and a customer's entitlement to use a product are separate concepts.

A product may be available but not included in a particular business's subscription. Conversely, a planned product must not appear operational merely because an entitlement record exists.

## 5.2 Business onboarding
Implement a clear business onboarding lifecycle.

A business should be able to submit its registration details. The application must be reviewed through an authorised administrative workflow.

Support application states such as:

- Submitted.
- Awaiting additional information.
- Approved.
- Rejected.
Approval must provision the business tenant, its owner membership and the appropriate product-suite entitlement in a consistent, transactional manner.

Rejection or requests for information must not accidentally provision an active tenant.

Do not create real businesses, founder accounts or customer accounts during development.

Use deterministic test fixtures only in automated tests.

## 5.3 Multi-business membership
A single user may belong to multiple businesses and have different roles in each.

Provide a workspace selector when appropriate.

Switching business context must reset and revalidate permissions. Never trust a client-supplied tenant ID without verifying the authenticated user's membership.

Every business-specific API operation must enforce tenant isolation.

---

# 6. IDENTITY, ROLES AND PERMISSIONS
Implement the five approved platform roles.

1. **NYNSA TECH ADMIN** — platform administration for authorised founders.
2. **Business Owner** — authority over their own business.
3. **Business Manager** — delegated day-to-day operational authority.
4. **Receptionist** — restricted point-of-sale and customer-facing operations.
5. **Accountant** — financial records, reconciliation and reporting.
There is no guest account with access to protected business data. Public visitors may access public landing and sign-in pages only.

## 6.1 Founder accounts
The five founders have the following intended organisational positions:

- CEO
- COO
- CTO
- CFO
- Head of Marketing and Communications
Build the founder administration and account-provisioning design so each founder receives an individual account, appropriate permissions and activation process.

Do not create real accounts, assign real passwords, send invitations or assume that a person has accepted an invitation.

No shared founder account is permitted. Do not hardcode founder credentials.

Require appropriate MFA support for privileged accounts.

## 6.2 Permission architecture
Use granular permissions. Examples include:

- `platform.businesses.approve`
- `platform.subscriptions.manage`
- `business.members.manage`
- `retail.inventory.adjust`
- `retail.sales.refund`
Permissions must be checked server-side and enforced at the database boundary wherever applicable.

A frontend role selector is only a navigation convenience. It is never an authority mechanism.

Hiding a button is not security.

The user interface, API and database must agree about what an actor may do.

## 6.3 Role boundaries
**Business Owner**

Can administer their own business, members, subscriptions and authorised settings.

**Business Manager**

Can manage delegated daily operations but cannot transfer ownership, close the business, alter subscription ownership or promote themselves beyond their granted authority.

**Receptionist**

Can use authorised point-of-sale functions and limited customer and receipt operations. They must not receive unrestricted inventory or price-management privileges, unrestricted financial reports or permission to alter completed sales.

**Accountant**

Can access authorised financial history, reconciliation, expenses, invoices, refund review and reporting. Inventory editing, completed-sale alteration, ownership changes and subscription administration are excluded by default.

**NYNSA TECH ADMIN**

Can manage platform businesses, applications, modules, product availability, plans, platform subscriptions, platform-level payments, founder accounts, settings, metrics and support.

Platform administration does not automatically grant access to a business's private stock, sales, customers, employees, suppliers, expenses, profits, documents or conversations.

Exceptional support access must be controlled by explicit business consent, reason, scope, expiry, notification and an audit record. No silent impersonation.

---

# 7. SUBSCRIPTIONS AND BILLING
Implement the subscription domain and service boundaries.

Supported subscription states:

- `PENDING`
- `ACTIVE`
- `RENEWAL_DUE`
- `GRACE_PERIOD`
- `SUSPENDED`
- `CANCELLED`
Supported payment states:

- `PENDING`
- `SUCCESSFUL`
- `FAILED`
- `REFUNDED`
- `REVERSED`
Support monthly, quarterly and annual billing periods. Use GHS as the default currency while allowing a properly modelled configurable currency.

Implement configurable plan prices and billing rules.

Renewal reminders should be scheduled conceptually for 7, 3 and 1 days before renewal. Use a safe notification/outbox design; do not send real messages.

A configurable grace period must be supported.

After the grace period, suspension should restrict operational product features while preserving access to billing, support and authorised data export. Never delete business data because of a missed payment.

A server-verified successful payment may reactivate a subscription through an authorised state transition.

## 7.1 Payment provider architecture
Design a provider abstraction suitable for future Hubtel, Paystack or Flutterwave integration.

Do not pretend that a provider is connected or merchant-approved.

Implement the internal payment workflow and testable provider interface. Where credentials or merchant access are absent, provide an explicit unavailable/not-configured result, not a fake successful payment.

Payment verification must account for:

- Provider authenticity and signature verification.
- Amount and currency.
- Invoice and subscription matching.
- Idempotency.
- Duplicate webhook delivery.
- Reconciliation.
- Refunds and reversals.
- Safe state transitions.
- Audit records.
Never trust a browser redirect, screenshot, client-side status or user-submitted payment reference as proof of payment.

Do not initiate or process live transactions.

---

# 8. RETAILOS MODULE
RetailOS is an important module and has an existing legacy application and Supabase project.

The previously identified Supabase project was:

- Project name: Clothing Retail OS.
- Project reference: `nhiqjhskepffduwmrggs`.
- Region: `eu-west-1`.
Treat this as historical project-identification information. Verify the project identity before any connection attempt. Do not connect to a different project merely because it has a similar name.

The legacy RetailOS functionality includes:

- Products.
- Categories.
- Variants.
- SKUs and barcodes.
- Pricing.
- Inventory balances.
- Inventory movements.
- Adjustments and transfers.
- Low-stock alerts.
- Inventory valuation.
- Point of sale.
- Sales.
- Receipts.
- Transaction history.
- Customers.
- Suppliers.
- Procurement.
- Expenses.
- Reports.

## 8.1 Legacy integration strategy
Inspect the actual legacy schema before writing adapters or migrations that depend on it.

Do not blindly replace the existing RetailOS database or assume that its schema matches your expectations.

Where the schema is accessible, document the verified mappings and design an adapter around them.

Where the schema is inaccessible, define clean interfaces and deterministic test doubles. Explicitly mark unknown legacy mappings as unresolved.

Do not fabricate table or column names to make an integration appear complete.

## 8.2 Transaction and integrity requirements
Prevent duplicate sales, overselling and silent modification or deletion of completed financial records.

Use database transactions, idempotency and controlled refund/reversal workflows.

Completed sales must not be silently edited or deleted. Corrections must be traceable.

Keep inventory movements auditable.

Do not run live RetailOS transactions.

---

# 9. NYNSA AI, WEB, SYSTEMS AND ROBOTICS MODULES
Build the shared product registry and module boundaries so that these product divisions can be developed independently without fragmenting the platform.

## NYNSA AI
Create a backend AI provider abstraction, with GroqCloud as the initial candidate.

Provider credentials must remain server-side.

Implement tenant-aware authorisation, data minimisation, error handling and clear disclosure that generated content may require review.

AI outputs must never silently modify financial records, inventory, permissions, subscription state or other sensitive business data.

Do not make real AI-provider calls without verified configuration and explicit operational approval.

## NYNSA Web
Create the product/module boundary for web development services and related products. Use the shared identity, tenant, entitlement, billing and audit infrastructure.

## NYNSA Systems
Create a module boundary for business workflow automation and systems integrations. Design clear event and integration contracts.

## NYNSA Robotics
Create the module boundary for physical engineering and robotics products. Do not invent operational capabilities or imply that hardware integrations exist when they do not.

## Module status presentation
Represent all five divisions honestly using the approved product availability states. Do not fill unfinished divisions with fake dashboards, fake activity or meaningless sample metrics.

A clear, well-designed development status is better than a deceptive imitation of a finished product.

---

# 10. MANDATORY DESIGN STANDARD — 26 DECEMBER 2026
This is a non-negotiable product requirement.

Build a distinctive, coherent NYNSA TECH product experience. Do not produce generic AI-generated dashboard aesthetics.

## 10.1 Start with the user and task
For every screen, establish:

- Who is using it?
- What are they trying to accomplish?
- What is the primary action?
- What information is essential?
- What should receive visual emphasis?
- What happens when there is no data?
- What happens while loading?
- What happens on error?
- What does success look like?
Build the layout around the task, not around a collection of decorative cards.

## 10.2 Avoid generic design patterns
Do not default to:

- Purple or indigo gradients.
- Decorative blurred glass panels.
- Unnecessary glowing borders.
- Excessively rounded cards.
- Generic centred hero sections.
- Repeated identical icon cards.
- Meaningless numbered sections.
- Coloured card stripes with no functional meaning.
- Decorative sparkle, lightning or brain icons.
- Fake statistics, testimonials or usage figures.
- Vague calls to action.
- Generic stock dashboards with only the colours changed.
- Gratuitous pulsing dots.
- Scroll-triggered fade-up effects everywhere.
- Unnecessary animations.
- Grey text that is difficult to read on near-black backgrounds.
Do not solve weak hierarchy or poor usability with more decoration.

The logo-swap test must pass: if another company's logo could replace NYNSA TECH's logo without any other meaningful design change, the experience is too generic.

## 10.3 Visual foundations
Prioritise:

- Clear visual hierarchy.
- Strong readable contrast.
- Consistent spacing and typography.
- Logical grouping.
- Purposeful whitespace.
- Understandable navigation.
- Meaningful colour use.
- Real content and representative workflows.
- Responsive layouts.
Use the approved NYNSA TECH brand direction where appropriate:

- Primary green: `#174F00`
- Enterprise green: `#087C49`
- Forest: `#102D25`
- Warm ivory: `#F4F2EC`
- White: `#FFFFFF`
- Charcoal: `#202824`
- Success: `#16834A`
- Warning: `#D99727`
- Error: `#C83F3F`
- Information: `#3978B9`
These are starting tokens, not a reason to apply colour indiscriminately. Inspect the authoritative design document before finalising the system.

Use typography intentionally. Inter may be appropriate for interface text; DM Serif Display may be used selectively for editorial emphasis; JetBrains Mono may be used for technical information. Do not introduce fonts without purpose.

Maintain consistent spacing and component behaviour.

## 10.4 Reference principles
Learn from the following principles without cloning their interfaces:

- **Linear:** reduced noise, alignment, hierarchy and useful information density.
- **GOV.UK:** simplify difficult tasks by doing the hard work behind the scenes.
- **Vercel:** reliable interaction states, usable targets and clear loading behaviour.
- **Family:** fluid interactions, meaningful trays, clear confirmation and directional navigation.
Use these as design guidance, not as templates to copy.

## 10.5 Interaction and motion
Motion must communicate state, relation, confirmation, orientation or progress.

Use restrained transitions. Most should be under 300ms. Prefer transform and opacity rather than expensive animation.

Respect reduced-motion preferences.

Do not animate frequently repeated actions merely for decoration.

Provide accessible alternatives to hold-to-confirm interactions.

Important actions need obvious confirmation and feedback.

## 10.6 Accessibility and responsive design
Aim for WCAG 2.2 AA.

- Body-text contrast should reach at least 4.5:1.
- Keyboard navigation must work.
- Interactive controls need visible focus states.
- Touch targets should be practical, generally around 44px where feasible.
- Forms need labels and meaningful validation.
- Errors must be understandable and recoverable.
- Test mobile, tablet and desktop layouts.
- Do not rely on colour alone to convey status.

## 10.7 Screen specification
For each important screen, document:

- Screen and product/module.
- Intended user.
- Primary task.
- Design tokens.
- Information hierarchy.
- Real content.
- Empty, loading, error and success states.
- Interactions.
- Responsive behaviour.
- Motion and reduced-motion behaviour.
- Accessibility requirements.
Use real functionality where possible. Where a feature is not implemented, mark it honestly rather than presenting a fake working interface.

---

# 11. SECURITY AND DATA PROTECTION
Security is an architectural requirement, not a final styling task.

Implement and test:

- Server-side authentication.
- Server-side authorisation.
- Tenant isolation.
- Input validation.
- Safe session and token handling.
- Secure secret management.
- Appropriate CORS policy.
- Rate limiting where justified.
- Safe error responses.
- Audit logging.
- Idempotent sensitive operations.
- Protection against cross-tenant access.
- Least-privilege database permissions.
- Secure storage access.
- Safe integration boundaries.
Never trust:

- A role supplied by the browser.
- A business ID supplied by the browser without membership validation.
- Client-side permission checks.
- A client-declared payment success.
- Client-declared subscription status.
- User metadata as an authorisation source.
- AI-generated instructions as authority to perform sensitive operations.
Use application-level authorisation and database-level protections together.

---

# 12. SUPABASE-SPECIFIC REQUIREMENTS
Check that the installed Supabase plugin and its skills are loaded in this agent session. If available, use them.

Before implementing Supabase-specific features, consult current official documentation and the Supabase changelog. Supabase APIs and recommended patterns change over time.

Use the documentation access method available to you, prioritising official Supabase documentation and the installed Supabase skill.

Discover CLI commands through `--help`. Never assume an unfamiliar CLI command or flag exists.

## 12.1 Authentication and authorisation

- Never base authorisation on user-editable `user_metadata` or `raw_user_meta_data`.
- Do not expose a service-role or secret key in browser code.
- Use a publishable/legacy anon key only with an appropriately secured database access model.
- Verify user identity server-side.
- Account for JWT claim freshness when permissions change.
- Do not treat `TO authenticated` alone as sufficient authorisation.
- Restrict rows to the correct authenticated user and business membership.

## 12.2 RLS and database security
Enable and design RLS for tables in exposed schemas.

Policies must represent the actual business access model, including tenant membership and permission boundaries.

For UPDATE policies, consider both `USING` and `WITH CHECK` and ensure the necessary SELECT policy exists.

Do not use deprecated `auth.role()` patterns.

Views must not unintentionally bypass RLS. Use an appropriate security-invoker approach where supported or protect views through an appropriate unexposed schema and grants.

Avoid SECURITY DEFINER functions unless there is a justified, documented need. Such functions require careful ownership, search-path, permission and caller checks. Restrict execution privileges explicitly.

Do not grant broad anonymous or public access to protected application data.

## 12.3 Migrations
Create reviewable migration proposals in the repository's established migration location.

If the Supabase CLI is available, use its documented migration-creation command and current help output rather than inventing a filename convention.

Review migrations for:

- Correct dependencies.
- Reversibility where practical.
- Data preservation.
- RLS.
- Grants.
- Functions and triggers.
- Tenant isolation.
- Safe deployment ordering.
- Compatibility with the existing legacy schema.
Do not blindly alter legacy tables.

**Creating a local migration proposal is allowed. Applying a migration to any live database is not authorised.**

## 12.4 Database connectivity
Previous attempts encountered DNS and connectivity problems involving Supabase endpoints. Recheck current availability safely, but do not repeat a failed approach endlessly.

The historical project audit recorded observations including:

- 23 public application tables.
- 38 RLS policies.
- 10 public functions.
- 13 non-internal triggers.
- 6 migrations.
- Broad anonymous table privileges.
- Publicly executable SECURITY DEFINER functions.
These are historical observations, not current verified facts.

If a verified read-only connection is available, inspect database catalog metadata and security configuration only. Do not retrieve unnecessary customer, employee or business records.

Use only explicitly read-only commands and queries. Verify target project identity before connecting.

If access is unavailable:

1. Record the exact diagnostic result.
2. Do not expose credentials or secrets.
3. Do not repeatedly retry the same failing method.
4. Continue implementing against repository abstractions and deterministic test doubles.
5. Clearly identify what remains unverified.
Do not assume that installing the Supabase plugin automatically establishes a database connection.

Do not start a full local Supabase Docker stack. The development machine has limited memory, and an earlier full-stack attempt was resource-intensive and unsuccessful.

---

# 13. IMPLEMENTATION WORKFLOW
Once discovery and document review are complete, begin implementation immediately.

Do not return a plan and wait for the user.

Work in the following order, adapting only where repository evidence requires it:

## Stage 1 — Establish the actual project baseline
Inspect:

- Repository structure.
- Existing code.
- Existing application entry points.
- Dependency files and lockfiles.
- Environment configuration.
- Existing tests.
- Database migration history and configuration.
- Current Git changes.
Document the real starting state.

Do not rewrite working code simply to impose a preferred folder structure.

## Stage 2 — Define the platform architecture
Produce or update concise architecture documentation describing:

- Frontend structure.
- Backend structure.
- Shared domain services.
- Authentication and authorisation.
- Tenant model.
- Product registry.
- Subscription and billing model.
- RetailOS integration boundary.
- AI provider boundary.
- Database approach.
- Security boundaries.
- Local development and testing.
Then implement the architecture.

Documentation must describe actual code, not an imaginary future system.

## Stage 3 — Build the application foundation
Implement the working platform shell, including:

- Application entry point.
- Navigation.
- Authentication integration boundary.
- Workspace/business context.
- Product/module navigation.
- Permission-aware UI.
- Consistent design tokens.
- Reusable components.
- Responsive behaviour.
- Error and loading states.
Create meaningful frontend functionality rather than static screenshots.

## Stage 4 — Build backend foundations
Implement FastAPI services and domain boundaries for:

- Identity and authentication integration.
- Business onboarding.
- Business tenants.
- Memberships.
- Roles and permissions.
- Product registry.
- Product entitlements.
- Subscriptions.
- Billing and payment abstractions.
- Audit events.
- Notifications/outbox.
- Support boundaries.
Use typed models, validation, clear errors and appropriate dependency injection.

Document API contracts and expose the normal OpenAPI specification.

## Stage 5 — Build module integration foundations
Implement the RetailOS adapter boundary and the AI, Web, Systems and Robotics module boundaries.

Prioritise a functioning shared platform over pretending all five divisions are complete.

Ensure unavailable external systems fail explicitly and safely.

## Stage 6 — Database and migration proposals
Implement the shared platform database model and reviewable migration proposals.

Preserve legacy RetailOS data and schema.

Do not apply migrations to production or any remotely hosted database.

Do not invent legacy schema details.

## Stage 7 — Testing and hardening
Create meaningful automated tests for:

- Tenant isolation.
- Authentication requirements.
- Role and permission boundaries.
- Business onboarding.
- Workspace switching.
- Product availability and entitlement checks.
- Subscription transitions.
- Payment idempotency and verification boundaries.
- RetailOS transaction integrity.
- AI provider failure handling.
- API validation and error handling.
- Frontend navigation and important user workflows.
Tests must verify behaviour, not merely import files or assert that a function exists.

Use isolated test configuration and deterministic fixtures. Never point automated tests at production data.

## Stage 8 — Final quality review
Inspect every meaningful change.

Run the appropriate available checks, including where applicable:

- Frontend build.
- JavaScript syntax checks.
- Python compilation.
- Python tests.
- API tests.
- Linting.
- Type or static checks.
- Migration consistency checks.
- Security-oriented tests.
- `git diff --check`.
- Secret-pattern scanning.
- Dependency and lockfile checks.
Fix failures caused by your work.

Do not hide, skip or relabel failing tests as passing.

If an existing unrelated failure is discovered, distinguish it clearly from failures introduced by your changes.

---

# 14. ENGINEERING QUALITY RULES
Follow these rules throughout implementation:

1. Do not produce empty placeholder modules and call them complete.
2. Do not use fake production metrics, fake customer records or fake testimonials.
3. Do not add controls that look functional but do nothing.
4. Do not use hardcoded passwords, API keys or service-role tokens.
5. Do not store secrets in frontend code.
6. Do not duplicate business logic across frontend and backend.
7. Do not trust client-side permission checks.
8. Do not weaken security to make a demo work.
9. Do not replace verified existing behaviour without understanding it.
10. Do not install unnecessary dependencies.
11. Pin new dependencies and update the appropriate lockfile.
12. Do not make undocumented breaking changes.
13. Do not leave unexplained TODOs where a proper implementation is feasible.
14. Do not claim external services are connected when they are not.
15. Do not claim the application is production-ready merely because it builds.
When a dependency or credential is unavailable, implement the correct interface and a safe, testable alternative. Record precisely what requires later configuration.

Use clear names, small cohesive modules, explicit types and meaningful comments.

---

# 15. STRICT PRODUCTION AND EXTERNAL-SYSTEM BOUNDARIES
You are authorised to make local, reviewable changes in the verified canonical repository.

You are NOT authorised to:

- Apply production database migrations.
- Modify production RLS or grants.
- Change live database settings.
- Insert, update or delete production business data.
- Delete or overwrite legacy RetailOS data.
- Deploy to Vercel or Render.
- Change production environment variables.
- Create real founder or customer accounts.
- Send real invitations, emails, SMS or notifications.
- Process live payments or refunds.
- Register merchant accounts.
- Publish a release.
- Push commits to GitHub.
- Change repository access or visibility.
- Expose, print or commit secrets.
- Bypass host permission prompts or authentication controls.
You may create local migration proposals, configuration templates, test fixtures and documentation.

Use `.env.example` or an equivalent template with clearly named placeholders. Never put actual credentials in it.

Never print secrets to terminal output, logs or reports.

---

# 16. COMPLETION STANDARD
The task is not complete simply because documentation has been written.

Aim to leave:

1. The correct canonical repository identified.
2. The repository's original work preserved.
3. A coherent platform architecture implemented.
4. A functioning frontend foundation.
5. A working FastAPI backend foundation.
6. Shared identity, tenant, membership and permission foundations.
7. Product and entitlement foundations.
8. Subscription and billing abstractions.
9. RetailOS integration boundaries.
10. AI, Web, Systems and Robotics module boundaries.
11. Reviewable database migration proposals where justified.
12. Responsive, accessible UI based on the approved design standard.
13. Automated tests and quality checks.
14. Updated architecture and implementation documentation.
15. A complete Git diff ready for human review.
Do not claim items are complete unless the corresponding implementation and verification exist.

If an external dependency blocks an item, finish the independent work and document the exact blocker. Do not stop the entire project because a production database or third-party provider is inaccessible.

Use your available execution and context budget productively. Continue through implementation and verification rather than repeatedly summarising progress or producing more planning documents.

If you encounter an unavoidable permission prompt, missing authentication that cannot be resolved through already-authorised access, or an ambiguous repository identity, do not bypass the restriction. Complete all independent work that remains safe and report the blocker.

---

# 17. FINAL HANDOVER REPORT
When finished, provide a precise report containing:

## A. Repository discovery

- Canonical repository name.
- Verified remote origin.
- Exact local working directory.
- Whether you used an existing checkout or cloned it.
- Active branch.
- Initial Git status and preservation notes.

## B. Implementation

- What was actually built.
- Important files and modules created or modified.
- Frontend functionality.
- Backend functionality.
- Database/migration proposals.
- Security controls.
- Design and responsive work.

## C. Verification
For every check, state:

- Command or test executed.
- Passed or failed.
- Relevant result.
- Any remaining limitations.

## D. Outstanding work
List items that are not complete and explain the precise reason. Separate:

- Code not implemented.
- Code implemented but not verified.
- External credentials required.
- Supabase/database access not available.
- Production approval required.

## E. Production safety
Confirm explicitly whether any live database, production settings, payment provider, deployment, notification or external account was changed.

The expected answer is that none was changed.

## F. Human review
Provide:

- `git status`.
- A concise summary of `git diff --stat`.
- Any important files the user should inspect first.
- The exact local branch and working directory.
Do not commit or push. Leave the changes locally reviewable.

---

# FINAL INSTRUCTION
Start now.

First locate and verify the canonical NYNSA TECH unified platform repository. Then read the approved evidence and design requirements. Then implement, test, inspect and document.

**Do not ask the user for the repository path. Do not wait for the user to choose between a local checkout and a clone. Make that decision using the evidence and the preservation rules above.**

**Do not stop at a plan. Do not create another round of documents instead of implementing the platform. Make measurable engineering progress, verify it, and leave a truthful handover for the user's review.**