# PHASE 2 — Remediation Roadmap

This roadmap is proposed only. It changes no production resources.

## Phase 0 — Baseline and approval

**Purpose:** establish recoverable and reproducible evidence before remediation.

- Dependencies: approved staging environment, verified backup/restore, exact data reconciliation.
- Work: freeze production migration changes; inventory live grants/policies/functions; run data totals.
- Risk: none to production if staging only.
- Approval: infrastructure/security approval for staging and backup restore.

## Phase 1 — Security risks

**Purpose:** reduce unauthenticated exposure and SECURITY DEFINER attack surface.

- Revoke broad `anon` table DML/truncate/references and direct destructive privileges.
- Revoke `PUBLIC` and `anon` EXECUTE from routines unless a documented API contract requires it.
- Review `service_role` use and enforce server-only possession.
- Add a controlled migration for all ACL changes.

Dependencies: live policy/grant inventory and staging tests.

Risk: authenticated or RPC calls can fail if they rely on direct grants or omitted function grants.

Approval: database owner and application-owner approval.

## Phase 2 — Tenant isolation

**Purpose:** prove and enforce business/branch isolation.

- Test every public table under anon, owner, manager, cashier, and cross-business identities.
- Verify child-table checks and helper-function behavior.
- Test direct DML against RLS and grants.
- Treat Storage and all RPC results as tenant-isolation surfaces.

Dependencies: staging identities and sanitized data.

Risk: overly broad policies may expose or block tenant operations.

Approval: security approval plus product-owner acceptance.

## Phase 3 — Authentication and authorisation

**Purpose:** establish the unified identity and role model.

- Define canonical roles and permissions.
- Implement platform memberships and business applications/approvals.
- Replace direct membership updates with audited owner-only RPC behavior.
- Prevent self-role changes and last-owner removal.
- Explicitly map existing cashier records to receptionist only after approval.
- Inspect MFA/session settings and invitation design.

Dependencies: tenant model and migration compatibility plan.

Risk: role migration can lock out administrators or grant unintended access.

Approval: platform security, business, and data-owner approval.

## Phase 4 — Data integrity

**Purpose:** protect sales, inventory, financial records, and reversals.

- Add provider-verified payment state or restrict the database to cash-only until verification exists.
- Make provider events, refund reversals, and sale replay idempotent.
- Verify receive-purchase/partial receipt and stock movement transaction behavior.
- Define append-only audit controls.
- Add concurrent sale, duplicate replay, oversell, refund, and partial-failure tests.

Dependencies: payment provider decision, staging transaction tests, and accounting reconciliation.

Risk: changing function behavior may temporarily block POS or refunds.

Approval: financial owner, security, and product-owner approval.

## Phase 5 — Platform foundation

**Purpose:** add unified business, entitlement, billing, audit, support, AI, and notification foundations.

- Create `platform`, `billing`, `ai`, `support`, `audit`, and `api` ownership boundaries.
- Keep RetailOS data operational in `public` or add `retail` behind compatibility views.
- Add plans, subscriptions, invoices, verified provider events, entitlements, notifications, support access, and provider usage metadata.
- Keep RetailOS customer revenue separate from NYNSA subscription revenue.

Dependencies: identity/role model, staged backup, and schema ownership conventions.

Risk: wide API exposure or duplicate source-of-truth data.

Approval: architecture/security review and production migration approval.

## Phase 6 — RetailOS integration

**Purpose:** transition RetailOS without losing operational continuity.

- Preserve stable IDs and foreign keys.
- Map business, branches, memberships, catalogue, inventory, purchasing, sales, payments, receipts, and audit structures.
- Add compatibility views/RPCs before moving clients.
- Reconcile counts, stock, sales, payments, purchases, and receipts before cutover.
- Retire old paths only after staging and production verification.

Dependencies: all prior phases and a rollback plan.

Risk: API breakage or financial/inventory mismatch.

Approval: final platform/product, security, finance, and database-owner approval.
