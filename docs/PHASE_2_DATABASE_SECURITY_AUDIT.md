# PHASE 2 — Database Security Audit

**Audit date:** 2026-12-26
**Project:** Clothing Retail OS (`nhiqjhskepffduwmrggs`)
**Region:** `eu-west-1`
**Database:** PostgreSQL 17.12.0.012
**Environment:** Production catalog evidence
**Mode:** Read-only

## 1. Executive summary

The live production catalog was inspected through an official read-only Supabase Management API path. The project has 23 `public` application tables, RLS enabled on every application table, and 38 permissive policies in the live policy catalog (37 in `public` and one in `storage.objects`). The existing model provides basic business/tenant scoping, owner/manager/cashier membership roles, sales, inventory, purchasing, payments, receipts, audit logs, and idempotency records.

The most important verified risks are:

- **Broad `anon` table privileges:** `anon` has all eight table privileges on all 23 application tables. RLS currently excludes anonymous row access in the observed policy set, so this is unnecessary exposure, not a demonstrated anonymous data breach.
- **Broad public executable routines:** all 10 `public` routines were cataloged as `SECURITY DEFINER`; all 10 have `anon` EXECUTE, and three also have `PUBLIC` EXECUTE. Source review did identify caller and role checks in operational routines, but exploitability of every routine was not demonstrated because sensitive routines were not invoked.
- **Payment confirmation gap:** source review and live migration history show that `complete_sale` marks submitted payments `confirmed` and no verified database trigger was present in the production migration history. A local-only migration now rejects non-cash methods, but it was not applied and therefore does not protect production.
- **Membership privilege-control gap:** live history contained the owner/manager policy model but not the later local-only audited membership update RPC; direct member updates must be evaluated against live policy behavior before a release.
- **No unified platform foundation:** no `platform`, `billing`, `retail`, `ai`, `support`, or `audit` domain schema was found. RetailOS remains embedded in `public`.

No exploit was demonstrated, and no application-row values or secrets were retrieved.

## 2. Investigation methodology

Evidence came from:

1. Confirming the linked project reference as `nhiqjhskepffduwmrggs` and project name “Clothing Retail OS”.
2. Constant-only `SELECT 1` and read-only catalog queries executed with `--remote=nhiqjhskepffduwmrggs --read-only`.
3. Catalog inspection of schemas, relations, columns, constraints, indexes, functions, triggers, RLS policies, ACLs, Storage metadata, and migration history.
4. Approximate row-estimate statistics only; no `COUNT(*)` or application-row query was used.
5. Source review of the old RetailOS migration files and the non-deployed local-only safety migrations.

No routine was invoked. No secret value, password, access token, private customer record, or authentication credential was queried or printed.

### Connectivity and tooling limitations

- Direct PostgreSQL TCP/5432 was unreachable from the audit environment.
- The shared pooler was reachable, but native `pg_dump`/`psql` authentication was unavailable.
- The local Postgres-only stack did not become healthy within the configured and retry timeout windows.
- Therefore, exact row counts, backup restoration, live routine source beyond catalog metadata, and local execution tests could not be completed.

## 3. Verified database inventory

| Schema | Tables | Views | Use |
| --- | ---: | ---: | --- |
| `auth` | 27 | 0 | Supabase Auth |
| `public` | 23 | 0 | RetailOS application model |
| `realtime` | 3 | 0 | Realtime-managed |
| `storage` | 10 | 0 | Supabase Storage |
| `supabase_migrations` | 1 | 0 | Migration history |
| `vault` | 1 | 1 | Vault-managed; values not inspected |
| `extensions` | 0 | 2 | Extension/system views |
| `graphql`, `graphql_public`, `pgbouncer` | 0 | 0/1 | Supabase-managed |

The 23 `public` application tables are:

`audit_logs`, `branches`, `businesses`, `categories`, `customers`, `expenses`, `goods_receipt_items`, `goods_receipts`, `inventory_balances`, `inventory_movements`, `memberships`, `payments`, `product_variants`, `products`, `profiles`, `purchase_order_items`, `purchase_orders`, `receipts`, `sale_items`, `sales`, `stock_locations`, `suppliers`, and `transaction_idempotency`.

Primary foreign-key domains include:

- `profiles.id -> auth.users.id`, with cascade delete.
- `memberships.business_id -> businesses.id`, `memberships.user_id -> profiles.id`, and optional `memberships.branch_id -> branches.id`.
- Operational tables reference `businesses` and, where relevant, `branches`, `stock_locations`, `profiles`, partners, products, variants, sales, purchase orders, or goods receipts.
- Most business links use restrictive deletes; profile deletion cascades as recorded by live catalog evidence.

Live catalog inventory also showed primary-key, unique, and check constraints, but a complete constraint-definition appendix was not retrieved in this phase. Representative live/migration constraints include business-scoped idempotency, receipt numbering, stock IDs, and non-negative quantities/amount rules.

No application table had a trigger in the live 13-trigger inventory. The live public trigger set was therefore not the local payment trigger.

## 4. Migration history

Six applied remote migration versions were observed:

| Version | Name |
| --- | --- |
| `20261225193000` | `retailos_foundation` |
| `20261225194000` | `transaction_engine` |
| `20261225211500` | `business_bootstrap_and_operations` |
| `20261225213000` | `refund_engine` |
| `20261225213500` | `harden_auth_and_rls` |
| `20261225215000` | `restore_manager_writes` |

The migrations `20261226142000_require_verified_non_cash_payments.sql` and `20261226144000_secure_membership_updates.sql` were present locally and absent from remote history. They were not applied.

## 5. Row-Level Security analysis

RLS is enabled on all 23 `public` application tables. `FORCE ROW LEVEL SECURITY` is false on all 23. `anon` and `authenticated` do not have `BYPASSRLS`; `service_role` bypasses RLS.

The live catalog contains permissive tenant/member policies for reads and owner/manager policies for writes on selected operational tables. The policy model uses `auth.uid()` and membership checks through `user_business_ids()`, `is_owner_for()`, and `is_manager_for()`.

### Tenant isolation assessment

Confirmed characteristics:

- Membership-based business access is used for read scoping.
- Owner/manager helper functions verify active membership and role.
- Child relations use parent existence checks for purchase items and sale items.
- Storage policy metadata is scoped to the `product-images` bucket and the authenticated user's business path.

Not demonstrated:

- Whether every join/policy combination rejects cross-business access under adversarial `INSERT`, `UPDATE`, and `DELETE` cases.
- Whether all 38 policy definitions, without migration-source assumptions, cover business/branch consistency for every table.
- Whether the `service_role` server call path can accidentally be exposed to clients.

No cross-business exploit was demonstrated.

## 6. Privilege analysis

### `anon`

Live ACL expansion showed `anon` has `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `REFERENCES`, `TRIGGER`, and `MAINTAIN` on all 23 `public` tables. No `anon` policy was cataloged on these tables, and RLS is enabled. This is a broad privilege configuration and should be removed to least privilege; however, it was not confirmed as a direct unauthenticated row-access breach.

### `authenticated`

The catalog reported:

- `SELECT` on 21 of 23 tables.
- `INSERT`, `UPDATE`, and `DELETE` on 12 tables.
- `TRUNCATE`, `REFERENCES`, `TRIGGER`, and `MAINTAIN` on 14 tables.

The intended operational model appears to rely on table policies and RPC functions. Separate policy and grant review is required to ensure selected DML is neither broader than role policy nor blocked by an unnecessary grant.

### `service_role`

`service_role` has all eight privileges on all 23 tables and bypasses RLS. This is consistent with a privileged backend role, but the role must remain server-only and never be sent to a browser or third-party runtime.

### `PUBLIC`

All 10 public routines have `anon` EXECUTE. `handle_new_user`, `has_role`, and `user_business_ids` additionally have `PUBLIC` EXECUTE. The impact depends on each routine's implementation and ACL, and broad function EXECUTE was not treated as proof of privilege escalation.

## 7. SECURITY DEFINER function analysis

The 10 live `public` routines are:

`adjust_inventory`, `bootstrap_business`, `complete_sale`, `handle_new_user`, `has_role`, `is_manager_for`, `is_owner_for`, `receive_purchase`, `refund_sale`, and `user_business_ids`.

Catalog evidence confirmed all are `SECURITY DEFINER` and use `set search_path = public`. Source review further showed fixed `public` search paths and caller checks in important operations.

| Function | Authorisation observed | Tenant/integrity evidence | Assessment |
| --- | --- | --- | --- |
| `bootstrap_business` | Source review required | Creates business/member state | Privileged provisioning path; exact live source was not exhaustively verified |
| `complete_sale` | Requires authenticated `auth.uid()` and active owner/manager/cashier membership | Validates location business/branch and stock; idempotency replay; stock locking | Confirms sales and marks submitted payments confirmed |
| `receive_purchase` | Membership/role checks expected | Purchasing and goods-receipt boundary | Exact live source and adversarial testing incomplete |
| `refund_sale` | Requires active owner/manager | Restores stock, reverses payment status, writes audit | Confirmation of live source required |
| `adjust_inventory` | Exact live source not verified | Tenant and movement boundary | No exploit demonstrated |
| `is_owner_for` | Uses `auth.uid()` and active owner membership | Tenant helper | Appropriate narrow `SECURITY DEFINER` use requires fixed safe search path |
| `is_manager_for` | Uses `auth.uid()` and active owner/manager membership | Tenant helper | Appropriate narrow `SECURITY DEFINER` use requires fixed safe search path |
| `has_role` | Membership lookup | Role helper | Exact live source not exhaustively verified |
| `user_business_ids` | Returns membership business IDs for `auth.uid()` | Tenant helper | Must not return IDs for a null or forged identity |
| `handle_new_user` | Auth trigger context | Profile creation | Exact live source not exhausted; trigger catalog confirmed |

All 10 deserve source/ACL review before public exposure is considered hardened. No routine was executed.

## 8. Authentication and authorisation

Confirmed structures:

- Supabase Auth manages `auth.users` and identities.
- `public.profiles` is linked to `auth.users` with cascade delete.
- `public.memberships` links users to businesses, supports branch scope, active status, and `membership_role`.
- Live roles include `owner`, `manager`, and `cashier`.

The target unified architecture's five-role model (`nynsa_tech_admin`, `owner`, `accountant`, `receptionist`, and `employee`) was not found in the live baseline. The local migration used by the later membership RPC contains owner-only prevention of self-edit and last-owner removal, but this migration is unapplied.

No evidence was obtained for:

- Auth MFA status.
- Invitation provider flows.
- Password policy.
- Session duration.
- Rate limiting.
- Break-glass or support access.

## 9. Data-integrity findings

Positive controls observed:

- Sale idempotency key is scoped to business and used as a replay key.
- Sale completion validates stock location, active membership, item quantities, variant tenancy, and payment total.
- Stock adjustments use inventory locks and movement records.
- Refund checks completed status and prevents repeated refund.
- Duplicate protection and referential constraints exist in the migration model.

Verified risk:

- `complete_sale` marks every supplied payment as `confirmed` regardless of a payment-provider verification event. The deployed UI also offers multiple methods, but no live database trigger requiring cash or provider verification was present in the applied migration history.
- A local-only trigger migration would restrict inserts/updates to `cash` until provider verification is implemented; it is not production control.

Not verified:

- Exact live row reconciliation.
- Partial receiving behavior in `receive_purchase`.
- Reversal posting in refund scenarios beyond source review.
- Audit append-only enforcement.
- Trigger/external payment verification in staging or production.

## 10. Limitations

- No exact application-row counts or records were queried.
- No backup/restore drill was completed.
- No direct database SQL session was available.
- No live routine source beyond catalog source review was used for every function.
- No Supabase Auth configuration was inspected (MFA, policies, session settings).
- No local PostgREST/Database stack was started successfully.
- No RLS adversarial test matrix was executed.
- No exploit was attempted.

## 11. Evidence summary

The following are verified live facts:

- Project name/reference/region and PostgreSQL version.
- 23 public tables and their basic inventory.
- RLS enabled on all 23 public application tables.
- 38 live permissive policies.
- Broad anon/authenticated/service-role table ACL patterns.
- All 10 public routines are SECURITY DEFINER with fixed public search paths.
- Ten public routines' anon EXECUTE ACL.
- Six applied remote migrations.
- The two safety migrations are absent from remote migration history.
- Production no-verified-payment trigger absence.

