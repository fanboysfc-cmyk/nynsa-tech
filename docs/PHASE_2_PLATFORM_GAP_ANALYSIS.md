# PHASE 2 — Unified Platform Gap Analysis

**Baseline:** live `nhiqjhskepffduwmrggs` catalog plus existing RetailOS source reviewed read-only.

## 1. Existing capabilities

| Domain | Existing capability | Evidence |
| --- | --- | --- |
| Identity | Supabase Auth, profiles linked to auth users | Live `auth.users`, `public.profiles` |
| Business tenancy | Business registry and membership/branch records | `public.businesses`, `public.memberships`, `public.branches` |
| Roles | Owner, manager, cashier | Migration enum and membership policies |
| RLS | Enabled on all 23 public application tables | Live catalog |
| Catalogue | Products, variants, categories | Live public tables |
| Inventory | Balances and movement ledger | Live public tables and transaction functions |
| Purchasing | Purchase orders, supplier receipts | Live public tables |
| Sales | Sales, sale items, receipts, payments | Live public tables |
| Financial operations | Expenses, refunds, idempotency | Live tables and refund/transaction routines |
| Audit | Audit log table and routine writes | Live `public.audit_logs` |
| Storage | Private `product-images` bucket | Live Storage catalog |

## 2. Missing platform capabilities

| Target capability | Gap |
| --- | --- |
| Platform identity/administration | No founder/admin registry or platform governance layer |
| Business approvals | No application/approval state or idempotent approved provisioning |
| Canonical membership | No platform membership separate from RetailOS cashier-oriented role model |
| Permission catalogue | No machine-readable permission matrix for 5 target roles |
| Product catalogue/entitlements | No platform product registry or business entitlements |
| Subscription lifecycle | No plans, subscriptions, invoices, renewal, cancellation, or grace-period model |
| Billing | No separate NYNSA billing ledger or verified provider-event table |
| Notifications | No database-backed notification or delivery model |
| Support | No support request, access approval, expiring break-glass, or support audit model |
| Platform audit | Audit exists only as a RetailOS business audit table, not a separate platform security/audit domain |
| AI foundation | No provider abstraction configuration or usage/audit records |
| Product entitlements | No entitlement-to-business or entitlement-to-RetailOS capability mapping |

## 3. Duplicate or conflicting structures

- `public.businesses` is both a RetailOS tenant and could become the canonical platform business, but no explicit platform ownership or approval state exists.
- `public.memberships` mixes RetailOS role choices with tenant membership and would need platform-role translation.
- `public.audit_logs` is business-provenance audit, while unified platform security and administrative audit require separate controlled semantics.
- `public.payments` and `public.receipts` are RetailOS customer revenue. They must remain separate from NYNSA subscription `billing`.
- `public.products` and `product_variants` are tenant catalogue records. A separate platform product catalogue may exist for service offerings, entitlements, or feature definitions.
- Existing `public` names will conflict with eventual domain schemas only if APIs and migrations are moved without compatibility views.

## 4. Required architectural changes

Proposed domains:

| Schema | Responsibility |
| --- | --- |
| `platform` | Canonical businesses, identities/references, memberships, roles, permissions, platform admins, applications, products, entitlements |
| `billing` | NYNSA subscriptions, plans, invoices, provider references, verified webhooks, refunds, billing audit |
| `retail` | Retail tenants: branches, locations, catalogue, suppliers, customers, purchasing, inventory, sales, receipts, expenses |
| `ai` | Provider configuration, tool approval, usage metadata, conversation references |
| `support` | Support requests, scoped access approvals, expiring sessions |
| `audit` | Append-only platform/security/admin events |
| `api` | Explicit views and RPCs only |

Use additive schemas and explicit grants. Keep private tables out of PostgREST exposure by default.

## 5. Compatibility and migration risks

- Existing public API paths and function names depend on `public`.
- Branch/location, membership, and business IDs must remain stable where possible.
- `cashier` must have a deliberate mapping to `receptionist`; this must not be a silent enum replacement.
- Sales, payment, inventory, and receipt data have referential and financial dependencies.
- The existing security-definer routines may have callers in the backend and frontend.
- Broad anon grants and public function EXECUTE may be temporary compatibility assumptions, not intended APIs.
- Moving storage object paths or bucket policies can break existing objects.

## 6. Data migration considerations

1. Obtain a verified backup and restore in isolated staging.
2. Reconcile exact table counts and foreign keys.
3. Reconcile stock balances against movement ledgers.
4. Reconcile sale totals, items, payments, and receipts.
5. Reconcile purchase received quantities and goods receipts.
6. Preserve all stable UUIDs and idempotency keys.
7. Split RetailOS financial records from NYNSA subscription billing.
8. Preserve audit provenance and actor references.
9. Test Storage object paths and signed access.

## 7. Recommended implementation sequence

1. **Baseline:** verified backup/restore, staging environment, and exact reconciliation.
2. **Security:** narrow anon grants and review security-definer ACLs.
3. **Tenant foundation:** platform business and membership model, canonical role/permission catalogue.
4. **Retail integration:** copy or move the existing model into `retail` behind tested compatibility views/RPCs.
5. **Billing:** plans, subscriptions, webhook events, invoice and reconciliation model separate from RetailOS sales.
6. **Support and AI:** support-scoped access and server-only provider/tool control.
7. **Retention and audit:** platform audit, retention, observability, and backup tests.
8. **Cutover:** staged compatibility, end-to-end role/RLS tests, reconcile, rollback, then production approval.

