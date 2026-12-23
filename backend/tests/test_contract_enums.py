"""Contract tests: OrderStatus and PaymentStatus must stay independent.

The canonical enums (status-separation correction, 2026-12-23):

* OrderStatus    = PLACED, ACCEPTED, PREPARING, READY, COLLECTED, CANCELLED
* PaymentStatus  = UNPAID, PAID, FAILED, REFUND_PENDING, PARTIALLY_REFUNDED,
                   REFUNDED

Refund states are payment-side only — refund processing must never change
OrderStatus (a cancelled order stays CANCELLED). These tests parse the shared
TypeScript contract and the canonical docs so any drift fails CI.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SHARED_TS = REPO_ROOT / "packages" / "shared" / "src" / "index.ts"
M02_API_DESIGN = REPO_ROOT / "docs" / "M0.2_API_AND_DATABASE_DESIGN.md"
M02_ARCH_DECISIONS = REPO_ROOT / "docs" / "M0.2_ARCHITECTURE_DECISIONS.md"
M05_PLAN = REPO_ROOT / "docs" / "M0.5_BACKEND_IMPLEMENTATION_PLAN.md"
M05_SCHEMA_REQUESTS = REPO_ROOT / "docs" / "M0.5_SCHEMA_CHANGE_REQUESTS_FOR_MEMBER_2.md"
API_README = REPO_ROOT / "docs" / "api" / "README.md"

CANONICAL_ORDER = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "READY",
    "COLLECTED",
    "CANCELLED",
]
CANONICAL_PAYMENT = [
    "UNPAID",
    "PAID",
    "FAILED",
    "REFUND_PENDING",
    "PARTIALLY_REFUNDED",
    "REFUNDED",
]
# D-13: PaymentAttemptStatus = PENDING, PAID, FAILED, REFUND_PENDING,
# PARTIALLY_REFUNDED, REFUNDED (per-attempt lifecycle).
CANONICAL_ATTEMPT = [
    "PENDING",
    "PAID",
    "FAILED",
    "REFUND_PENDING",
    "PARTIALLY_REFUNDED",
    "REFUNDED",
]
# RefundStatus = lifecycle of an individual refund transaction row.
CANONICAL_REFUND = ["PENDING", "PROCESSED", "REJECTED"]
REFUND_STATES = ["REFUND_PENDING", "PARTIALLY_REFUNDED", "REFUNDED"]


def _shared_source() -> str:
    return SHARED_TS.read_text(encoding="utf-8")


def _ts_union(name: str) -> list[str]:
    """Extract the string-literal members of ``export type <name> = ...``."""
    match = re.search(rf"export type {name} =([^;]+);", _shared_source())
    assert match, f"export type {name} not found in {SHARED_TS}"
    return re.findall(r'"([A-Z_]+)"', match.group(1))


def _ts_array(name: str) -> list[str]:
    """Extract the members of ``export const <name> = [...]``."""
    match = re.search(rf"export const {name}[^=]*=\s*\[(.*?)\]", _shared_source(), re.S)
    assert match, f"export const {name} not found in {SHARED_TS}"
    return re.findall(r'"([A-Z_]+)"', match.group(1))


def test_shared_order_status_is_canonical() -> None:
    assert _ts_union("OrderStatus") == CANONICAL_ORDER


def test_shared_payment_status_is_canonical() -> None:
    assert _ts_union("PaymentStatus") == CANONICAL_PAYMENT


def test_shared_constant_arrays_match_type_unions() -> None:
    assert _ts_array("ORDER_STATUSES") == CANONICAL_ORDER
    assert _ts_array("PAYMENT_STATUSES") == CANONICAL_PAYMENT


def test_order_and_payment_enums_are_disjoint() -> None:
    """No value may appear in both enums; refund states are payment-side only."""
    order = set(_ts_union("OrderStatus"))
    payment = set(_ts_union("PaymentStatus"))
    assert order.isdisjoint(payment)
    for state in REFUND_STATES:
        assert state not in order, f"{state} must not be an OrderStatus"
        assert state in payment, f"{state} must be a PaymentStatus"


def test_shared_compile_time_disjoint_guard_exists() -> None:
    """The type-level guard must stay in the contract (fails typecheck on overlap)."""
    source = _shared_source()
    assert "OrderPaymentStatusDisjoint" in source
    assert "Extract<OrderStatus, PaymentStatus>" in source


def _fenced_block_after(marker: str, text: str) -> str:
    """Return the first ``` fenced block following ``marker``."""
    start = text.index(marker)
    fence = text.index("```", start)
    end = text.index("```", fence + 3)
    return text[fence + 3 : end]


def test_m02_status_enum_summary_agrees() -> None:
    """M0.2 §4.2 summary blocks must list exactly the canonical enums."""
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    order_block = _fenced_block_after("OrderStatus (orders.status)", text)
    payment_block = _fenced_block_after("PaymentStatus (orders.payment_status)", text)
    assert [v.strip() for v in order_block.strip().split(",")] == CANONICAL_ORDER
    assert [v.strip() for v in payment_block.strip().split(",")] == CANONICAL_PAYMENT


def test_m02_order_status_class_has_no_refund_states() -> None:
    """The §2.2.7 OrderStatus definition must not contain refund states."""
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    match = re.search(r"```python\nclass OrderStatus\(str, Enum\):.*?```", text, re.S)
    assert match, "OrderStatus class block not found in M0.2 API design"
    for state in REFUND_STATES:
        assert state not in match.group(0), f"{state} leaked into the OrderStatus class"


def test_m02_arch_decisions_payment_enum_agrees() -> None:
    text = M02_ARCH_DECISIONS.read_text(encoding="utf-8")
    match = re.search(r"`payment_status` ENUM: ([A-Z_, ]+)", text)
    assert match, "payment_status ENUM line not found in M0.2 architecture decisions"
    values = [v.strip() for v in match.group(1).split(",")]
    assert values == CANONICAL_PAYMENT


def test_plan_agrees_on_both_enums() -> None:
    """The plan's lifecycle and payment column must match the canonical enums."""
    text = re.sub(r"\s+", " ", M05_PLAN.read_text(encoding="utf-8"))
    payment_column = "UNPAID | PAID | FAILED | REFUND_PENDING | PARTIALLY_REFUNDED | REFUNDED"
    assert payment_column in text, "plan payment-status column drifted"
    # The order lifecycle sentence must not list refund states (the payment
    # column that follows legitimately does).
    lifecycle = text.split("Lifecycle (per brief §4 Phase 4):")[1].split("Payment status stays")[0]
    for state in REFUND_STATES:
        assert state not in lifecycle, f"{state} leaked into the plan order lifecycle"


def test_api_readme_d2_row_agrees() -> None:
    """The contract README's D-2 row must state both canonical enums."""
    text = API_README.read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| D-2 |"))
    order_part = row.split("OrderStatus = `")[1].split("`")[0]
    payment_part = row.split("PaymentStatus = `")[1].split("`")[0]
    assert [v.strip() for v in order_part.split(",")] == CANONICAL_ORDER
    payment_values = [v.strip() for v in payment_part.split(r"\|")]
    assert payment_values == CANONICAL_PAYMENT
    assert "never changes OrderStatus" in row


# ---------------------------------------------------------------------------
# D-13 / D-14 — refund contract (PaymentAttemptStatus, repeated partial refunds)
# ---------------------------------------------------------------------------


def _section(text: str, start: str, end: str) -> str:
    """Return the slice of ``text`` between ``start`` and the next ``end``."""
    s = text.index(start)
    e = text.index(end, s)
    return text[s:e]


def _flat(text: str) -> str:
    """Collapse whitespace so assertions do not depend on line wrapping."""
    return re.sub(r"\s+", " ", text)


def _m02_payment_transitions() -> str:
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    return _fenced_block_after("Payment status transitions", text)


def test_payment_attempt_status_includes_partially_refunded() -> None:
    """D-13: PaymentAttemptStatus = PENDING, PAID, FAILED, REFUND_PENDING,
    PARTIALLY_REFUNDED, REFUNDED (per-attempt lifecycle)."""
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    block = _fenced_block_after("PaymentAttemptStatus (D-13: `PARTIALLY_REFUNDED` added)", text)
    assert [v.strip() for v in block.strip().split(",")] == CANONICAL_ATTEMPT
    assert "PARTIALLY_REFUNDED" in CANONICAL_ATTEMPT


def test_three_payment_status_systems_distinct_from_order_status() -> None:
    """PaymentStatus, PaymentAttemptStatus and RefundStatus must each be
    disjoint from OrderStatus (food preparation/collection only)."""
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    blocks = {
        "PaymentStatus": _fenced_block_after("PaymentStatus (orders.payment_status)", text),
        "PaymentAttemptStatus": _fenced_block_after(
            "PaymentAttemptStatus (D-13: `PARTIALLY_REFUNDED` added)", text
        ),
        # Leading \n pins the §4.2 heading (the §2.2.10 table cell contains the
        # same phrase inline).
        "RefundStatus": _fenced_block_after(
            "\nRefundStatus (individual refund transaction):", text
        ),
    }
    order = set(CANONICAL_ORDER)
    for name, block in blocks.items():
        values = {v.strip() for v in block.strip().split(",")}
        overlap = values & order
        assert not overlap, f"{name} overlaps OrderStatus: {overlap}"
    assert [v.strip() for v in blocks["RefundStatus"].strip().split(",")] == CANONICAL_REFUND


def test_partial_refund_success_never_sets_attempt_to_refunded() -> None:
    """A partial refund success must target PARTIALLY_REFUNDED, never REFUNDED."""
    block = _m02_payment_transitions()
    partial_lines = [line for line in block.splitlines() if "partial refund succeeded" in line]
    assert partial_lines, "partial refund success transition missing"
    for line in partial_lines:
        target = line.split("->")[1].split("(")[0].strip()
        assert target == "PARTIALLY_REFUNDED", (
            f"partial refund success must not set REFUNDED: {line!r}"
        )
    for line in block.splitlines():
        if "->" not in line:
            continue
        target = line.split("->")[1].split("(")[0].strip()
        if target == "REFUNDED":
            assert "partial refund" not in line.lower(), (
                f"a partial refund must never produce REFUNDED: {line!r}"
            )


def test_failure_restores_payment_status_documented() -> None:
    """Failed initial refund restores PAID; failed later refund after an
    earlier partial restores PARTIALLY_REFUNDED and retains the amount."""
    flat = _flat(M02_API_DESIGN.read_text(encoding="utf-8"))
    assert "restores `PAID`" in flat
    assert "restores `PARTIALLY_REFUNDED`" in flat
    assert "never marked fully `REFUNDED`" in flat
    assert "retains the previously refunded amount" in flat


def test_subsequent_partial_refund_transitions_documented() -> None:
    """D-14: PARTIALLY_REFUNDED -> REFUND_PENDING and -> REFUNDED exist."""
    block = _m02_payment_transitions()
    assert "PARTIALLY_REFUNDED -> REFUND_PENDING" in block
    assert "PARTIALLY_REFUNDED -> REFUNDED" in block
    # No refund transition may touch OrderStatus (order class stays clean).
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    match = re.search(r"```python\nclass OrderStatus\(str, Enum\):.*?```", text, re.S)
    assert match, "OrderStatus class block not found in M0.2 API design"
    order_block = match.group(0)
    for state in REFUND_STATES:
        assert state not in order_block


def test_refunds_schema_supports_multiple_refunds() -> None:
    """M0.2 §2.2.10 must document multiple refund records per order (D-14)."""
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    section = _section(text, "#### 2.2.10 `refunds`", "#### 2.2.11")
    assert "Unique: one refund per order" not in section, (
        "old one-refund-per-order rule still present"
    )
    assert "NOT unique" in section
    assert "many rows per order allowed" in section
    assert "`payment_attempt_id`" in section
    assert "FK → `payment_attempts`" in section
    assert "`razorpay_refund_id` | TEXT | UNIQUE" in section
    assert "indexed" in section
    flat = _flat(section)
    assert "never exceed" in flat and "captured amount" in flat
    assert "transaction-safe under concurrent requests" in flat
    assert "append-only" in flat
    assert "independent" in flat


def test_member2_s6_refunds_request_documented() -> None:
    """The Member 2 request must carry the S6 refunds corrections (D-13/D-14)."""
    doc = M05_SCHEMA_REQUESTS.read_text(encoding="utf-8")
    s6 = _section(doc, "### S6 — `refunds` corrections", "## Coordination notes")
    flat = _flat(s6)
    assert "multiple refund records per order" in flat
    assert "`payment_attempt_id`" in s6
    assert "`razorpay_refund_id`" in s6
    assert "**UNIQUE**" in s6
    assert "indexed" in s6
    assert "never exceed" in flat and "captured amount" in flat
    assert "transaction-safe" in flat.lower()
    assert "Append-only audit records" in flat
    assert "Idempotency-Key" in s6
    assert "never change `orders.status`" in flat
    assert "never mark a partially refunded payment fully `REFUNDED`" in flat


def test_aggregate_refund_cap_documented_everywhere() -> None:
    """Cumulative processed refunds ≤ captured amount must appear in M0.2,
    the plan §8.3 and the Member 2 S6 request."""
    m02 = M02_API_DESIGN.read_text(encoding="utf-8")
    m02_section = _flat(_section(m02, "#### 2.2.10 `refunds`", "#### 2.2.11"))
    plan = M05_PLAN.read_text(encoding="utf-8")
    plan_section = _flat(_section(plan, "### 8.3 Refunds", "### 8.4"))
    s6 = M05_SCHEMA_REQUESTS.read_text(encoding="utf-8")
    s6_section = _flat(_section(s6, "### S6 — `refunds` corrections", "## Coordination notes"))
    for name, blob in (
        ("M0.2 §2.2.10", m02_section),
        ("plan §8.3", plan_section),
        ("Member 2 S6", s6_section),
    ):
        assert "never exceed" in blob and "captured amount" in blob, name


def test_plan_refund_flow_uses_attempt_status_without_order_unique() -> None:
    """Plan §8.3 must mirror attempt status (D-13), drop order_id UNIQUE and
    record the failure restores."""
    plan = M05_PLAN.read_text(encoding="utf-8")
    section = _section(plan, "### 8.3 Refunds", "### 8.4")
    flat = _flat(section)
    assert "`refunds.order_id UNIQUE` is removed" in flat
    assert "`payment_attempts.status`" in section
    assert "captured attempt following the same refund lifecycle" in flat
    assert "restore the payment attempt to `PAID`" in flat
    assert "`PARTIALLY_REFUNDED` (after earlier partial refunds)" in flat
    assert "never marked fully `REFUNDED`" in flat
    assert "never exceed" in flat and "captured amount" in flat
    assert "transaction-safe" in flat


def test_m02_header_records_all_decisions_approved() -> None:
    """The M0.2 amendment header must not claim any decision is open (D-1–D-14)."""
    text = M02_API_DESIGN.read_text(encoding="utf-8")
    header = text.split("\n---\n", 1)[0]
    assert "D-1–D-14" in header
    assert "D-13" in header and "D-14" in header
    assert "remain open" not in header
    assert "pending review" not in header


def test_decision_log_covers_d13_d14() -> None:
    """Plan §15 must carry approved D-13 and D-14 rows; README must list them."""
    plan = M05_PLAN.read_text(encoding="utf-8")
    d13 = next(line for line in plan.splitlines() if line.startswith("| **D-13** |"))
    d14 = next(line for line in plan.splitlines() if line.startswith("| **D-14** |"))
    assert "APPROVED 2026-12-23" in d13 and "APPROVED 2026-12-23" in d14
    assert "PARTIALLY_REFUNDED" in d13
    assert "Multiple refund records per order" in d14 or "multiple refund records per order" in d14
    readme = API_README.read_text(encoding="utf-8")
    assert "| D-13 |" in readme and "| D-14 |" in readme
    # No doc may still claim decisions beyond D-4 are open.
    for doc in (plan, readme):
        assert "D-5–D-11 remain open" not in doc
        assert "D-5–D-12 are NOT approved" not in doc


# ---------------------------------------------------------------------------
# Refined A–D (2026-12-24): per-attempt semantics, one captured attempt,
# reservation cap (PENDING+PROCESSED), provider outcome handling,
# refund→attempt order consistency and append-only lifecycle.
# ---------------------------------------------------------------------------


def _m02_refunds_section() -> str:
    return _section(
        M02_API_DESIGN.read_text(encoding="utf-8"),
        "#### 2.2.10 `refunds`",
        "#### 2.2.11",
    )


def _plan_refunds_section() -> str:
    return _section(
        M05_PLAN.read_text(encoding="utf-8"),
        "### 8.3 Refunds",
        "### 8.4",
    )


def _s6_section() -> str:
    return _section(
        M05_SCHEMA_REQUESTS.read_text(encoding="utf-8"),
        "### S6 — `refunds` corrections",
        "## Coordination notes",
    )


def test_attempt_status_is_per_attempt_not_unconditional_mirror() -> None:
    """D-13 refined: PaymentAttemptStatus is per-attempt; it must not be
    described as unconditionally mirroring the order-level state."""
    m02_flat = _flat(M02_API_DESIGN.read_text(encoding="utf-8"))
    assert "does **not unconditionally mirror**" in m02_flat
    assert "attempt 1 remains `FAILED`" in m02_flat
    assert "effective payment state of the order" in m02_flat
    # The old (wrong) claim must be gone.
    assert "mirrors the order-level payment status" not in m02_flat
    assert "mirrors order-level payment status" not in API_README.read_text(encoding="utf-8")


def test_one_captured_payment_attempt_per_order_policy() -> None:
    """At most one captured (PAID+) attempt per order; duplicate captures
    are detected/alerted."""
    m02_section = _section(
        M02_API_DESIGN.read_text(encoding="utf-8"),
        "#### 2.2.9 `payment_attempts`",
        "#### 2.2.10",
    )
    assert "partial unique index" in _flat(m02_section)
    assert "UNIQUE (order_id) WHERE status IN" in _flat(m02_section)
    assert "duplicate captures" in _flat(m02_section)
    plan = M05_PLAN.read_text(encoding="utf-8")
    assert "first capture only" in plan
    assert "alerted as a duplicate" in plan
    assert "one-captured-attempt-per-order" in plan
    # Reconciliation must mention duplicate captures / unknown outcomes.
    section84 = _section(plan, "### 8.4 Reconciliation", "### 8.5 Environment and mode")
    assert "duplicate captures" in section84


def test_refund_reservation_cap_pending_plus_processed() -> None:
    """SUM(PENDING + PROCESSED) per payment attempt must never exceed that
    attempt's captured amount."""
    blobs = [
        _flat(_m02_refunds_section()),
        _flat(_plan_refunds_section()),
        _flat(_s6_section()),
    ]
    for blob in blobs:
        assert "never exceed that attempt's captured amount" in blob
        assert ("SUM(PENDING + PROCESSED)" in blob) or (
            "SUM(amount_paise WHERE status IN ('PENDING','PROCESSED'))" in blob
        )


def test_rejected_refund_releases_reservation() -> None:
    s6_flat = _flat(_s6_section())
    assert "REJECTED" in s6_flat
    assert "release" in s6_flat
    assert "excluded" in s6_flat
    m02_flat = _flat(_m02_refunds_section())
    assert "REJECTED" in m02_flat
    assert "release" in m02_flat
    assert "excluded" in m02_flat


def test_unknown_outcome_stays_pending_until_reconciliation() -> None:
    blobs = [
        _flat(_m02_refunds_section()),
        _flat(_plan_refunds_section()),
        _flat(_s6_section()),
    ]
    for blob in blobs:
        assert "unknown outcome" in blob
        assert "until reconciliation" in blob
        assert "never blindly retry" in blob or "do not blindly retry" in blob
        assert "REFUND_PENDING" in blob


def test_refund_belongs_to_referenced_attempt_order() -> None:
    blobs = [_flat(_m02_refunds_section()), _flat(_s6_section())]
    for blob in blobs:
        assert "(order_id, payment_attempt_id)" in blob
        assert "must equal the order of `payment_attempt_id`" in blob


def test_refund_status_lifecycle_and_append_only_identity() -> None:
    blobs = [_flat(_m02_refunds_section()), _flat(_s6_section())]
    for blob in blobs:
        assert "PENDING → PROCESSED" in blob
        assert "PENDING → REJECTED" in blob
        assert "immutable" in blob
        assert "no refund row is deleted or reused" in blob
        assert "never overwrites" in blob
    # failure_reason is an optional S6 column.
    assert "`failure_reason`" in _s6_section()
