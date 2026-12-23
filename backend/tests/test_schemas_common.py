"""Tests for the shared response-envelope and pagination contract models."""

import pytest
from pydantic import ValidationError

from app.schemas.common import (
    ApiSuccess,
    ErrorDetail,
    ErrorResponse,
    Pagination,
    success_payload,
)


def test_success_payload_without_pagination() -> None:
    assert success_payload({"id": "1"}) == {"success": True, "data": {"id": "1"}}


def test_success_payload_with_pagination() -> None:
    pagination = Pagination.build(total=42, page=1, per_page=20)
    payload = success_payload([{"id": "1"}], pagination)
    assert payload["success"] is True
    assert payload["data"] == [{"id": "1"}]
    assert payload["pagination"] == {"total": 42, "page": 1, "per_page": 20, "last_page": 3}


@pytest.mark.parametrize(
    ("total", "expected_last_page"),
    [(0, 1), (1, 1), (20, 1), (21, 2), (40, 2), (42, 3)],
)
def test_pagination_build_derives_last_page(total: int, expected_last_page: int) -> None:
    page = Pagination.build(total=total, page=1, per_page=20)
    assert page.last_page == expected_last_page
    assert page.total == total


def test_pagination_rejects_invalid_values() -> None:
    with pytest.raises(ValidationError):
        Pagination.build(total=0, page=0, per_page=20)
    with pytest.raises(ValidationError):
        Pagination.build(total=0, page=1, per_page=0)
    with pytest.raises(ValidationError):
        Pagination.build(total=-1, page=1, per_page=20)


def test_error_response_shape() -> None:
    response = ErrorResponse(error=ErrorDetail(code="ITEM_UNAVAILABLE", message="gone"))
    assert response.model_dump() == {
        "success": False,
        "error": {"code": "ITEM_UNAVAILABLE", "message": "gone"},
    }


def test_error_response_rejects_success_true() -> None:
    with pytest.raises(ValidationError):
        ErrorResponse(success=True, error=ErrorDetail(code="X", message="x"))


def test_api_success_envelope() -> None:
    envelope = ApiSuccess(data={"ok": True})
    dumped = envelope.model_dump()
    assert dumped["success"] is True
    assert dumped["data"] == {"ok": True}
    assert dumped["pagination"] is None


def test_api_success_with_pagination_block() -> None:
    envelope = ApiSuccess(
        data=[{"id": "1"}],
        pagination=Pagination.build(total=1, page=1, per_page=20),
    )
    assert envelope.pagination is not None
    assert envelope.pagination.last_page == 1
