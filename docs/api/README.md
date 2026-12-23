# QwikEats API contract (v0)

**Owner:** Member 1 (Backend Lead & Integration Engineer) · **Published:** 2026-12-23 with
M0.5 Phase 1a on branch `qwikeats/m0.5-phase1a-api-foundation` (PR #31) · **Authoritative decisions:**
`docs/M0.5_BACKEND_IMPLEMENTATION_PLAN.md` §15 (**D-1–D-14 all approved 2026-12-23**)

This directory is the frontend-facing contract for Members 3–5 (student app, staff app,
admin dashboard) and QA. It is published **before** most endpoints exist so client work can
start against mocks; switch to the live backend (`http://127.0.0.1:8000`) as phases land.

## Contents

| File | Purpose |
|---|---|
| `openapi.json` | Generated OpenAPI 3.1 snapshot (currently: health endpoints + conventions; grows with each phase) |
| `examples/*.json` | Request/response payloads from M0.5 plan §5 — mock against these today |

### Regenerating the snapshot

```bash
cd backend && uv run python scripts/export_openapi.py
```

Commit the regenerated file in the same PR as the route/schema change it reflects.

## Frozen decisions (2026-12-23)

| # | Decision | Effect on the contract |
|---|---|---|
| D-1 | Brief menu paths | `GET /api/v1/categories`, `GET /api/v1/menu`, `GET /api/v1/menu/{item_id}`, `GET /api/v1/menu/{item_id}/customizations`, `GET /api/v1/menu/canteens`; writes under `POST /api/v1/menu`, `POST/PATCH/DELETE /api/v1/menu/categories[/{id}]`, `PATCH/DELETE /api/v1/menu/{item_id}` |
| D-2 | Initial order status `PLACED` | OrderStatus = `PLACED, ACCEPTED, PREPARING, READY, COLLECTED, CANCELLED`. **Order status and payment status are separate enums** — PaymentStatus = `UNPAID \| PAID \| FAILED \| REFUND_PENDING \| PARTIALLY_REFUNDED \| REFUNDED`. Refund workflow: a cancelled/rejected order stays `CANCELLED`; a refund request sets `payment_status=REFUND_PENDING`; a successful partial refund → `PARTIALLY_REFUNDED`; a successful full refund → `REFUNDED`; **refund processing never changes OrderStatus** |
| D-3 | Direct Supabase Auth | Clients call Supabase Auth directly (OTP send/verify, login, refresh, sign-out). The backend exposes only `GET /api/v1/auth/me` and verifies JWTs; roles come exclusively from the verified `app_metadata.role` claim |
| D-4 | Stateless cart | `POST /api/v1/cart/validate` — the server validates availability/customizations and computes all prices. No cart tables; the client keeps cart state locally |

### Approved decisions D-5–D-12 (2026-12-23)

| # | Decision | Effect on the contract |
|---|---|---|
| D-5 | Dedicated `order_status_history` (S2 approved) | Status-history data available to `GET /api/v1/orders/{order_id}` detail |
| D-6 | `postgres_changes` + RLS for MVP Realtime | **No service-role credentials in clients**; student channels limited to their own orders, staff channels to their canteen; no DELETE subscriptions on orders; minimal payloads — authoritative data always via the API |
| D-7 | Razorpay online only | No cash/payment-on-collection flows in the contract |
| D-8 | In-memory rate limiter behind an interface | 429 `RATE_LIMITED` responses expected; Redis-swappable later (multi-worker/multi-instance limitation documented) |
| D-9 | Configurable pickup prefix (`CE` provisional) | `pickup_number` shape `{PREFIX}{NNNN}` (e.g. `CE1025`); atomic, unique, collision-safe |
| D-10 | Tax 0, discounts disabled | `tax_paise` stays in the contract (always 0 for now); all amounts server-calculated; no discount fields |
| D-11 | Keep `GET /menu/canteens` | Public canteen info only |
| D-12 | **Single `GET /api/v1/orders`** | Visibility from the verified JWT role + server-side membership: students see only their own orders, staff only their canteen's orders. **No client-supplied `scope` parameter is an authorization mechanism** |
| D-13 | **`PARTIALLY_REFUNDED` in PaymentAttemptStatus** | Canonical attempt values: `PENDING, PAID, FAILED, REFUND_PENDING, PARTIALLY_REFUNDED, REFUNDED`. PaymentAttemptStatus is **per-attempt** (a failed attempt stays `FAILED`; e.g. attempt 1 `FAILED`, attempt 2 `PAID`, order `PAID` ⇒ attempt 1 stays `FAILED`). Only the successful captured attempt being refunded follows the refund lifecycle; partial success → `PARTIALLY_REFUNDED` on that attempt and `orders.payment_status`; full success → `REFUNDED` on both; confirmed rejection restores `PAID`/`PARTIALLY_REFUNDED` (rejected reservation released); unknown outcome stays `REFUND_PENDING` with the amount reserved until reconciliation. OrderStatus stays independent; at most one captured attempt per order (partial unique index + duplicate-capture reconciliation) |
| D-14 | **Repeated partial refunds** | Multiple refund records per order (S6: `payment_attempt_id` FK + composite FK `(order_id, payment_attempt_id)`, `order_id` index, `razorpay_refund_id` UNIQUE, optional `failure_reason`, reservation cap `SUM(PENDING + PROCESSED)` per attempt ≤ captured (`REJECTED` releases; order-level cap too; atomic under attempt lock), append-only audit rows); transitions `PARTIALLY_REFUNDED → REFUND_PENDING` and `PARTIALLY_REFUNDED → REFUNDED`; provider outcome rules (confirmed success → PROCESSED, confirmed rejection → REJECTED, unknown → PENDING until reconciliation); **no refund event changes OrderStatus** |

## Conventions

- **Success:** `{"success": true, "data": ...}`; lists add a sibling `pagination`
  block `{total, page, per_page, last_page}` (`page` 1-based, `per_page` 1–100).
- **Failure:** `{"success": false, "error": {"code", "message}}` — `code` is stable and
  machine-readable (e.g. `VALIDATION_ERROR`, `INVALID_ORDER_TRANSITION`,
  `ITEM_UNAVAILABLE`, `COLLEGE_MEMBERSHIP_REQUIRED`; full registry in plan §9).
  `HTTP_<status>` codes cover generic framework errors.
- **Correlation:** every response carries `X-Correlation-ID` (a valid inbound value is
  echoed; anything else is replaced with a UUID). Send one when tracing across services.
- **Money:** integer **paise** everywhere (`price_paise`, `total_paise`, …); floats are
  rejected (422 `VALIDATION_ERROR`).
- **Auth:** `Authorization: Bearer <supabase_jwt>` (`HTTPBearer` scheme in the spec).
- **Idempotency:** `Idempotency-Key: <uuid>` on `POST /api/v1/orders` and payment/refund
  creation — replay returns the stored response; same key + different body → 409
  `IDEMPOTENCY_CONFLICT`.
- **Not owned here:** `/health*` endpoints intentionally return bare ops payloads
  (no envelope).

## Example index

| Example | Endpoint (planned) | Status |
|---|---|---|
| `envelope-success.json` / `envelope-error.json` / `error-business.json` | any | conventions live now |
| `menu-list-response.json` | `GET /api/v1/menu` | Phase 2 |
| `menu-detail-response.json` | `GET /api/v1/menu/{item_id}` | Phase 2 |
| `cart-validate-request.json` / `cart-validate-response.json` | `POST /api/v1/cart/validate` | Phase 3 |
| `order-create-request.json` / `order-create-response.json` | `POST /api/v1/orders` | Phase 4 |
| `order-status-response.json` | `GET /api/v1/orders/{order_id}/status` | Phase 4 |
| `payment-order-response.json` | `POST /api/v1/payments/razorpay/order` | Phase 5 |

Full endpoint inventory with roles and DB dependencies: M0.5 plan §4.
