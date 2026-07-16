"""Unit tier: pure file validation rules, no infrastructure."""
from __future__ import annotations

import pytest
from app.core.errors import AppError
from app.core.storage import ObjectMeta
from app.modules.files.service import check_uploaded_object, validate_upload_request

ALLOWED = ("image/png", "application/pdf")
MAX = 1_000


def test_validate_ok() -> None:
    validate_upload_request(
        mime_type="image/png", size_bytes=500, allowed_mime_types=ALLOWED, max_size_bytes=MAX
    )


def test_validate_rejects_too_large() -> None:
    with pytest.raises(AppError) as exc:
        validate_upload_request(
            mime_type="image/png", size_bytes=2000, allowed_mime_types=ALLOWED, max_size_bytes=MAX
        )
    assert exc.value.status_code == 413
    assert exc.value.code == "file_too_large"


def test_validate_rejects_unsupported_type() -> None:
    with pytest.raises(AppError) as exc:
        validate_upload_request(
            mime_type="text/plain", size_bytes=10, allowed_mime_types=ALLOWED, max_size_bytes=MAX
        )
    assert exc.value.status_code == 415
    assert exc.value.code == "unsupported_media_type"


def test_check_missing_object_is_conflict() -> None:
    with pytest.raises(AppError) as exc:
        check_uploaded_object(None, expected_size=10, expected_mime="image/png")
    assert exc.value.status_code == 409
    assert exc.value.code == "upload_not_found"


def test_check_size_mismatch_fails() -> None:
    with pytest.raises(AppError) as exc:
        check_uploaded_object(
            ObjectMeta(size_bytes=5, content_type="image/png"),
            expected_size=10,
            expected_mime="image/png",
        )
    assert exc.value.code == "file_validation_failed"


def test_check_mime_mismatch_fails() -> None:
    with pytest.raises(AppError) as exc:
        check_uploaded_object(
            ObjectMeta(size_bytes=10, content_type="text/plain"),
            expected_size=10,
            expected_mime="image/png",
        )
    assert exc.value.code == "file_validation_failed"


def test_check_matching_object_ok() -> None:
    check_uploaded_object(
        ObjectMeta(size_bytes=10, content_type="image/png"),
        expected_size=10,
        expected_mime="image/png",
    )
