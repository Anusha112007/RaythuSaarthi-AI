"""Indian GSTIN validation, canonical verification statuses, and secure document validation."""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

# Canonical persistent verification status lifecycle
VERIFICATION_STATUSES = {
    "NOT_SUBMITTED",
    "PENDING_VERIFICATION",
    "UNDER_REVIEW",
    "ADDITIONAL_INFORMATION_REQUIRED",
    "VERIFIED",
    "REJECTED",
    "SUSPENDED",
}

ALLOWED_DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
ALLOWED_DOC_MIMES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
MAX_DOC_BYTES = 5 * 1024 * 1024  # 5 MB

# Valid Indian GST state/UT codes (01-38, plus 97 Other Territory & 99 Centre Jurisdiction)
VALID_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def normalize_gstin(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", "", raw).upper()


def compute_gstin_checksum(first_14: str) -> str:
    """Official GSTIN Mod-36 weighted checksum character calculation."""
    factor = 1
    total = 0
    mod = len(_GSTIN_CHARS)
    for ch in first_14:
        code_point = _GSTIN_CHARS.index(ch)
        digit = factor * code_point
        factor = 2 if factor == 1 else 1
        digit = (digit // mod) + (digit % mod)
        total += digit
    rem = total % mod
    check_code = (mod - rem) % mod
    return _GSTIN_CHARS[check_code]


def validate_gstin(raw: str | None, db: Session | None = None, exclude_buyer_id: str | None = None) -> dict[str, Any]:
    """Validate GSTIN syntax, state code, Mod-36 checksum, and duplicate business records.

    IMPORTANT: Format/checksum validation NEVER proves genuine or active official GST registration.
    """
    gstin = normalize_gstin(raw)
    if not gstin:
        return {
            "gstin": "",
            "format_valid": False,
            "state_code_valid": False,
            "checksum_valid": False,
            "duplicate_found": False,
            "duplicate_business_name": None,
            "official_verified": False,
            "errors": ["GSTIN is required for GST-registered commercial buyers."],
            "disclaimer": "Format & checksum validation does NOT confirm active official GST registration.",
        }

    errors: list[str] = []
    if len(gstin) != 15:
        errors.append("GSTIN must be exactly 15 alphanumeric characters.")
    format_valid = bool(GSTIN_REGEX.match(gstin))
    if not format_valid:
        errors.append("GSTIN format is invalid (expected e.g., 37ABCDE1234F1Z5).")

    state_code_valid = gstin[:2] in VALID_STATE_CODES if len(gstin) >= 2 else False
    if len(gstin) >= 2 and not state_code_valid:
        errors.append(f"State code '{gstin[:2]}' is not a recognized Indian GST state/UT code.")

    checksum_valid = False
    if format_valid:
        try:
            expected_check = compute_gstin_checksum(gstin[:14])
            checksum_valid = gstin[14] == expected_check
            if not checksum_valid:
                errors.append(
                    f"GSTIN checksum digit '{gstin[14]}' is invalid (expected '{expected_check}'). "
                    "Double-check the 15 characters on your GST certificate."
                )
        except ValueError:
            checksum_valid = False

    duplicate_found = False
    duplicate_business_name: str | None = None
    if db is not None and format_valid:
        from app.models import Buyer
        existing = db.scalar(select(Buyer).where(Buyer.gst_number == gstin))
        if existing and existing.id != exclude_buyer_id:
            duplicate_found = True
            duplicate_business_name = existing.business_name
            errors.append(
                f"Another buyer account ({existing.business_name}) is already registered with this GSTIN. "
                "Contact an administrator if you are an authorized representative of the same business."
            )

    return {
        "gstin": gstin,
        "format_valid": format_valid,
        "state_code_valid": state_code_valid,
        "checksum_valid": checksum_valid,
        "duplicate_found": duplicate_found,
        "duplicate_business_name": duplicate_business_name,
        "official_verified": False,  # Strictly false until official GST API / admin portal check!
        "errors": errors,
        "disclaimer": "Format & checksum validation does NOT confirm active official GST registration.",
    }


def validate_and_detect_doc_bytes(filename: str, content_bytes: bytes) -> tuple[str, str]:
    """Validate uploaded PDF/JPG/PNG using both extension and magic-byte signatures."""
    if not content_bytes:
        raise HTTPException(status_code=422, detail="Uploaded document is empty.")
    if len(content_bytes) > MAX_DOC_BYTES:
        raise HTTPException(status_code=413, detail="Document exceeds maximum allowed size of 5 MB.")

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_DOC_EXTENSIONS:
        raise HTTPException(status_code=422, detail="Only PDF, JPG, and PNG documents are allowed.")

    head = content_bytes[:12]
    is_pdf = head.startswith(b"%PDF-")
    is_jpg = head.startswith(b"\xff\xd8\xff")
    is_png = head.startswith(b"\x89PNG\r\n\x1a\n")

    if ext == ".pdf" and not is_pdf:
        raise HTTPException(status_code=422, detail="Invalid PDF file content signature.")
    if ext in (".jpg", ".jpeg") and not is_jpg:
        raise HTTPException(status_code=422, detail="Invalid JPEG image content signature.")
    if ext == ".png" and not is_png:
        raise HTTPException(status_code=422, detail="Invalid PNG image content signature.")

    return ext, ALLOWED_DOC_MIMES[ext]


def store_private_document(base_dir: Path, request_type: str, request_id: str, ext: str, content_bytes: bytes) -> str:
    """Persist file outside public /uploads using randomized UUID key (path-traversal safe)."""
    safe_type = "farmer" if request_type == "farmer" else "buyer"
    safe_req_id = re.sub(r"[^a-zA-Z0-9\-]", "", request_id)[:40]
    target_dir = base_dir / safe_type / safe_req_id
    target_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{uuid.uuid4().hex}{ext}"
    target_path = (target_dir / fname).resolve()
    if not str(target_path).startswith(str(base_dir.resolve())):
        raise HTTPException(status_code=400, detail="Invalid storage path.")
    target_path.write_bytes(content_bytes)
    return f"{safe_type}/{safe_req_id}/{fname}"
