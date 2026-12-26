# Migration proposals

`20261226190000_nynsa_platform_core.sql` is an additive, review-only proposal for the unified platform schema.

It includes:

- Platform profiles and administrators.
- Businesses and applications.
- Memberships, roles, permissions and overrides.
- Products, plans, entitlements and subscriptions.
- Invoices, payment attempts/events and notification outbox.
- Support access grants and audit events.
- RetailOS legacy mapping metadata.
- Basic RLS policies and least-privilege authenticated grants.

It has not been applied or live-verified. Future migration approval must still:

1. Be reviewed against a verified live catalog.
2. Add no destructive operations.
3. Preserve existing `public` RetailOS compatibility.
4. Include staging RLS/grant tests.
5. Be approved for the existing project `nhiqjhskepffduwmrggs`.
