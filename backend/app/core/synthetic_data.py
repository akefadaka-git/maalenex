"""Fail-closed validation for staging passenger and guest write payloads."""

from fastapi import HTTPException

from app.core.config import settings

SYNTHETIC_LABEL = "[SYNTHETIC]"


def _synthetic_identifier(value: str) -> bool:
    normalized = value.strip().lower()
    if "@" in normalized:
        return normalized.rsplit("@", 1)[-1].endswith(".test")
    return normalized.startswith("+999") and normalized[1:].isdigit()


def _synthetic_label(value: str) -> bool:
    return value.strip().startswith(SYNTHETIC_LABEL)


def require_synthetic_write(
    *,
    identifiers: tuple[str, ...] = (),
    names: tuple[str, ...] = (),
    text_fields: tuple[str, ...] = (),
) -> None:
    """Reject unmarked personal data at every staging write boundary.

    Staging accepts only reserved .test email identifiers, the reserved +999
    test telephone namespace, and explicitly marked synthetic names/free text.
    Development and test retain their existing fixture behavior.
    """
    if settings.app_env != "staging":
        return
    if any(not _synthetic_identifier(value) for value in identifiers):
        raise HTTPException(
            status_code=422,
            detail="Staging accepts only reserved synthetic email or telephone identifiers.",
        )
    if any(not _synthetic_label(value) for value in names):
        raise HTTPException(
            status_code=422,
            detail="Staging names must carry the [SYNTHETIC] marker.",
        )
    if any(not _synthetic_label(value) for value in text_fields):
        raise HTTPException(
            status_code=422,
            detail="Staging free text must carry the [SYNTHETIC] marker.",
        )
