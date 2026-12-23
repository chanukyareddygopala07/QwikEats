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
