"""Farmer Verification (by Authorised FPO Officers) & GST-Based Buyer Verification (by Admins).

Strictly enforces:
- Registration NEVER auto-verifies any Farmer or Buyer.
- Private documents are stored outside public /uploads and served ONLY via authenticated RBAC endpoints.
- Cross-FPO access and self-approval are strictly blocked.
- GSTIN format/checksum validation is clearly distinguished from official GST portal/API verification.
- Demo documents/approvals are visibly flagged and NEVER claim official government verification.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    Buyer,
    BuyerVerification,
    BuyerVerificationRequest,
    Farmer,
    FarmerVerificationRequest,
    FPOCoordinator,
    FPOOfficer,
    Profile,
    Role,
    VerificationDocument,
    VerificationReview,
)
from app.security.auth import get_current_profile, require_roles
from app.services.auction_engine import generate_code, log_audit, notify_user
from app.services.gst_validator import (
    normalize_gstin,
    store_private_document,
    validate_and_detect_doc_bytes,
    validate_gstin,
)
from app.services.ws_manager import ws_manager
from app.utils.domain import utc_now

router = APIRouter(prefix="/api", tags=["Trust & Verification"])


# ---------------- Shared Verification Helpers ----------------
def is_farmer_verified(farmer: Farmer | None) -> bool:
    if not farmer:
        return False
    return (getattr(farmer, "verification_status", "NOT_SUBMITTED") or "NOT_SUBMITTED").upper() == "VERIFIED"


def is_buyer_verified(buyer: Buyer | None) -> bool:
    if not buyer:
        return False
    st = (getattr(buyer, "verification_status", "NOT_SUBMITTED") or "NOT_SUBMITTED").upper()
    return st == "VERIFIED"


def ensure_farmer_verified_or_403(farmer: Farmer | None, action_label: str = "perform this marketplace action") -> None:
    if not settings.require_farmer_verification:
        return
    if not farmer:
        raise HTTPException(status_code=403, detail="Farmer profile not found.")
    st = (getattr(farmer, "verification_status", "NOT_SUBMITTED") or "NOT_SUBMITTED").upper()
    if st != "VERIFIED":
        raise HTTPException(
            status_code=403,
            detail=f"Farmer verification required (current status: {st}) before you can {action_label}. "
                   "Your selected FPO officer must approve your farmer verification application first.",
        )


def ensure_buyer_verified_or_403(buyer: Buyer | None, action_label: str = "perform this marketplace action") -> None:
    if not settings.require_buyer_verification:
        return
    if not buyer:
        raise HTTPException(status_code=403, detail="Buyer profile not found.")
    st = (getattr(buyer, "verification_status", "NOT_SUBMITTED") or "NOT_SUBMITTED").upper()
    if st != "VERIFIED":
        raise HTTPException(
            status_code=403,
            detail=f"Buyer verification required (current status: {st}) before you can {action_label}. "
                   "An administrator must review your GST registration details and approve your buyer account first.",
        )


def _get_fpo_officer_permission(db: Session, profile: Profile, perm: str = "can_verify_farmers") -> str:
    """Return authorised fpo_id if profile holds explicit permission for that FPO, else 403."""
    if profile.role and profile.role.name == "admin":
        first = db.scalar(select(FPOCoordinator).limit(1))
        if not first:
            raise HTTPException(status_code=404, detail="No FPO exists.")
        return first.id
    officer = db.scalar(
        select(FPOOfficer).where(FPOOfficer.profile_id == profile.id, FPOOfficer.is_active.is_(True))
    )
    if officer:
        if not getattr(officer, perm, False):
            raise HTTPException(status_code=403, detail=f"Officer lacks '{perm}' permission.")
        return officer.fpo_id
    # Existing FPO coordinator account maps to explicit coordinator permission columns
    if profile.role and profile.role.name == "fpo_coordinator" and profile.coordinator:
        coord = profile.coordinator
        flag_map = {
            "can_verify_farmers": getattr(coord, "verification_permission", True),
            "can_manage_members": getattr(coord, "member_mgmt_permission", True),
            "can_manage_inventory": getattr(coord, "inventory_permission", True),
            "can_negotiate": getattr(coord, "negotiation_permission", True),
        }
        if not flag_map.get(perm, False):
            raise HTTPException(status_code=403, detail=f"FPO representative lacks '{perm}' permission.")
        return coord.id
    raise HTTPException(status_code=403, detail="Authorised FPO Officer permission required.")


def _notify_admins(db: Session, title: str, message: str, entity_type: str, entity_id: str) -> None:
    admin_role = db.scalar(select(Role).where(Role.name == "admin"))
    if not admin_role:
        return
    admins = db.scalars(select(Profile).where(Profile.role_id == admin_role.id, Profile.is_active.is_(True))).all()
    for adm in admins:
        notify_user(db, adm.id, title=title, message=message, category="verification", entity_type=entity_type, entity_id=entity_id)


def _serialize_doc(doc: VerificationDocument) -> dict[str, Any]:
    return {
        "id": doc.id,
        "request_type": doc.request_type,
        "verification_request_id": doc.verification_request_id,
        "document_type": doc.document_type,
        "original_filename": doc.original_filename,
        "content_type": doc.content_type,
        "file_size_bytes": doc.file_size_bytes,
        "download_url": f"/api/verification/documents/{doc.id}",  # authenticated RBAC endpoint only!
        "is_demo_document": doc.is_demo_document,
        "review_status": doc.review_status,
        "review_note": doc.review_note,
        "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
    }


def _serialize_review(rv: VerificationReview, db: Session) -> dict[str, Any]:
    reviewer_name = "System"
    if rv.reviewer_profile_id:
        p = db.get(Profile, rv.reviewer_profile_id)
        reviewer_name = p.full_name if p else "Reviewer"
    return {
        "id": rv.id,
        "previous_status": rv.previous_status,
        "new_status": rv.new_status,
        "action": rv.action,
        "reason": rv.reason,
        "notes": rv.notes,
        "verification_method": rv.verification_method,
        "reviewer_name": reviewer_name,
        "created_at": rv.created_at.isoformat() if rv.created_at else None,
    }


def _serialize_farmer_request(req: FarmerVerificationRequest, db: Session, include_contact: bool = False) -> dict[str, Any]:
    docs = db.scalars(
        select(VerificationDocument)
        .where(VerificationDocument.request_type == "farmer", VerificationDocument.verification_request_id == req.id)
        .order_by(desc(VerificationDocument.uploaded_at))
    ).all()
    reviews = db.scalars(
        select(VerificationReview)
        .where(VerificationReview.request_type == "farmer", VerificationReview.verification_request_id == req.id)
        .order_by(desc(VerificationReview.created_at))
    ).all()
    farmer = req.farmer
    profile = farmer.profile if farmer else None
    return {
        "id": req.id,
        "request_code": req.request_code,
        "farmer_id": req.farmer_id,
        "farmer_name": profile.full_name if profile else "Farmer",
        "farmer_phone": profile.phone if (include_contact and profile) else None,
        "village": farmer.village if farmer else "",
        "mandal": farmer.mandal if farmer else "",
        "district": farmer.district if farmer else "",
        "state": farmer.state if farmer else "",
        "assigned_fpo_id": req.assigned_fpo_id,
        "assigned_fpo_name": req.assigned_fpo.fpo_name if req.assigned_fpo else None,
        "status": req.status,
        "farmer_category": req.farmer_category,
        "crops_cultivated": req.crops_cultivated or [],
        "cultivated_area_acres": float(req.cultivated_area_acres) if req.cultivated_area_acres is not None else None,
        "farming_location": req.farming_location,
        "documents_reviewed": bool(req.documents_reviewed),
        "farming_activity_confirmed": bool(req.farming_activity_confirmed),
        "fpo_membership_confirmed": bool(req.fpo_membership_confirmed),
        "local_verification_findings": req.local_verification_findings,
        "field_verification_performed": bool(req.field_verification_performed),
        "field_verification_findings": req.field_verification_findings,
        "decision_reason": req.decision_reason,
        "review_notes": req.review_notes,
        "verification_method": req.verification_method,
        "is_demo_application": bool(req.is_demo_application),
        "documents": [_serialize_doc(d) for d in docs],
        "reviews": [_serialize_review(r, db) for r in reviews],
        "submitted_at": req.submitted_at.isoformat() if req.submitted_at else None,
        "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
    }


def _serialize_buyer_request(req: BuyerVerificationRequest, db: Session) -> dict[str, Any]:
    docs = db.scalars(
        select(VerificationDocument)
        .where(VerificationDocument.request_type == "buyer", VerificationDocument.verification_request_id == req.id)
        .order_by(desc(VerificationDocument.uploaded_at))
    ).all()
    reviews = db.scalars(
        select(VerificationReview)
        .where(VerificationReview.request_type == "buyer", VerificationReview.verification_request_id == req.id)
        .order_by(desc(VerificationReview.created_at))
    ).all()
    buyer = req.buyer
    profile = buyer.profile if buyer else None
    return {
        "id": req.id,
        "request_code": req.request_code,
        "buyer_id": req.buyer_id,
        "buyer_name": profile.full_name if profile else "Buyer",
        "business_name": buyer.business_name if buyer else "",
        "legal_business_name": req.legal_business_name or (buyer.legal_business_name if buyer else ""),
        "business_category": req.business_category,
        "business_address": req.business_address,
        "city": buyer.city if buyer else "",
        "district": buyer.district if buyer else "",
        "state": buyer.state if buyer else "",
        "phone": profile.phone if profile else None,
        "email": profile.email if profile else None,
        "gstin": req.gstin,
        "gstin_format_valid": bool(req.gstin_format_valid),
        "gstin_checksum_valid": bool(req.gstin_checksum_valid),
        "duplicate_gstin_flag": bool(req.duplicate_gstin_flag),
        "certificate_reviewed": bool(req.certificate_reviewed),
        "official_gst_checked": bool(req.official_gst_checked),
        "official_gst_status": req.official_gst_status,
        "official_gst_legal_name": req.official_gst_legal_name,
        "official_gst_method": req.official_gst_method,
        "official_gst_checked_at": req.official_gst_checked_at.isoformat() if req.official_gst_checked_at else None,
        "business_name_match": bool(req.business_name_match),
        "status": req.status,
        "decision_reason": req.decision_reason,
        "review_notes": req.review_notes,
        "verification_method": req.verification_method,
        "is_demo_application": bool(req.is_demo_application),
        "purchasing_preferences": [
            {
                "crop_name": p.crop_name,
                "preferred_varieties": p.preferred_varieties,
                "max_qty_kg": float(p.max_qty_kg),
                "max_price_per_kg": float(p.max_price_per_kg) if p.max_price_per_kg is not None else None,
            }
            for p in (buyer.preferences or [])
        ] if buyer else [],
        "documents": [_serialize_doc(d) for d in docs],
        "reviews": [_serialize_review(r, db) for r in reviews],
        "submitted_at": req.submitted_at.isoformat() if req.submitted_at else None,
        "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
    }


def create_or_update_farmer_verification_request(
    db: Session,
    farmer: Farmer,
    *,
    fpo_id: str,
    farmer_category: str = "owner_cultivator",
    crops_cultivated: list[str] | None = None,
    cultivated_area_acres: Decimal | float | None = None,
    farming_location: str = "",
    is_demo_application: bool = False,
    actor: Profile | None = None,
) -> FarmerVerificationRequest:
    fpo = db.get(FPOCoordinator, fpo_id)
    if not fpo:
        raise HTTPException(status_code=404, detail="Selected FPO coordinator was not found.")
    existing = db.scalar(
        select(FarmerVerificationRequest)
        .where(FarmerVerificationRequest.farmer_id == farmer.id)
        .order_by(desc(FarmerVerificationRequest.created_at))
    )
    prev_status = farmer.verification_status or "NOT_SUBMITTED"
    area_dec = Decimal(str(cultivated_area_acres)) if cultivated_area_acres is not None else farmer.land_area_acres
    loc = (farming_location or f"{farmer.village}, {farmer.mandal}, {farmer.district}").strip(" ,")
    crops_list = [c.strip() for c in (crops_cultivated or farmer.crops_cultivated or []) if c and c.strip()]

    farmer.coordinator_id = fpo.id
    farmer.farmer_category = farmer_category or farmer.farmer_category
    farmer.crops_cultivated = crops_list
    if area_dec is not None:
        farmer.land_area_acres = area_dec
    farmer.verification_status = "PENDING_VERIFICATION"

    if existing and existing.status in ("NOT_SUBMITTED", "PENDING_VERIFICATION", "ADDITIONAL_INFORMATION_REQUIRED", "REJECTED"):
        existing.assigned_fpo_id = fpo.id
        existing.farmer_category = farmer.farmer_category
        existing.crops_cultivated = crops_list
        existing.cultivated_area_acres = area_dec
        existing.farming_location = loc
        existing.status = "PENDING_VERIFICATION"
        existing.is_demo_application = bool(is_demo_application)
        existing.submitted_at = utc_now()
        req = existing
    else:
        req = FarmerVerificationRequest(
            request_code=generate_code("FVR"),
            farmer_id=farmer.id,
            applicant_profile_id=farmer.profile_id,
            assigned_fpo_id=fpo.id,
            status="PENDING_VERIFICATION",
            farmer_category=farmer.farmer_category,
            crops_cultivated=crops_list,
            cultivated_area_acres=area_dec,
            farming_location=loc,
            is_demo_application=bool(is_demo_application),
        )
        db.add(req)
        db.flush()

    db.add(VerificationReview(
        request_type="farmer",
        verification_request_id=req.id,
        reviewer_profile_id=actor.id if actor else farmer.profile_id,
        previous_status=prev_status,
        new_status="PENDING_VERIFICATION",
        action="submitted" if prev_status == "NOT_SUBMITTED" else "resubmitted",
        reason="Submitted to selected FPO officer for farmer verification.",
        verification_method="demo_submission" if is_demo_application else "farmer_submission",
    ))
    notify_user(
        db,
        fpo.profile_id,
        title=f"Farmer Verification Request ({req.request_code})",
        message=f"{farmer.profile.full_name} ({farmer.village}, {farmer.district}) submitted a farmer verification application to {fpo.fpo_name}.",
        category="farmer.verification.submitted",
        entity_type="farmer_verification",
        entity_id=req.id,
    )
    log_audit(db, "farmer.verification.submitted", "farmer_verification", req.id, actor or farmer.profile, {"fpo_id": fpo.id, "is_demo": is_demo_application})
    return req


def create_or_update_buyer_verification_request(
    db: Session,
    buyer: Buyer,
    *,
    gstin: str,
    legal_business_name: str = "",
    business_address: str = "",
    business_category: str = "gst_registered_commercial",
    is_demo_application: bool = False,
    actor: Profile | None = None,
) -> tuple[BuyerVerificationRequest, dict[str, Any]]:
    check = validate_gstin(gstin, db=db, exclude_buyer_id=buyer.id)
    if not check["format_valid"]:
        raise HTTPException(status_code=422, detail="; ".join(check["errors"]) or "Invalid GSTIN format.")
    if check["duplicate_found"]:
        raise HTTPException(status_code=409, detail="; ".join(check["errors"]))
    # For non-demo production applications, strictly reject invalid checksum!
    if not is_demo_application and not check["checksum_valid"]:
        raise HTTPException(status_code=422, detail="; ".join(check["errors"]) or "Invalid GSTIN checksum.")

    prev_status = buyer.verification_status or "NOT_SUBMITTED"
    buyer.gst_number = check["gstin"]
    buyer.legal_business_name = (legal_business_name or buyer.business_name).strip()
    buyer.business_address = (business_address or f"{buyer.city}, {buyer.district}, {buyer.state}").strip()
    buyer.business_category = business_category
    buyer.verification_status = "PENDING_VERIFICATION"

    existing = db.scalar(
        select(BuyerVerificationRequest)
        .where(BuyerVerificationRequest.buyer_id == buyer.id)
        .order_by(desc(BuyerVerificationRequest.created_at))
    )
    if existing and existing.status in ("NOT_SUBMITTED", "PENDING_VERIFICATION", "ADDITIONAL_INFORMATION_REQUIRED", "REJECTED"):
        existing.gstin = check["gstin"]
        existing.legal_business_name = buyer.legal_business_name
        existing.business_address = buyer.business_address
        existing.business_category = business_category
        existing.gstin_format_valid = check["format_valid"]
        existing.gstin_checksum_valid = check["checksum_valid"]
        existing.duplicate_gstin_flag = check["duplicate_found"]
        existing.official_gst_checked = False
        existing.official_gst_status = "NOT_CHECKED"
        existing.status = "PENDING_VERIFICATION"
        existing.is_demo_application = bool(is_demo_application)
        existing.submitted_at = utc_now()
        req = existing
    else:
        req = BuyerVerificationRequest(
            request_code=generate_code("BVR"),
            buyer_id=buyer.id,
            applicant_profile_id=buyer.profile_id,
            status="PENDING_VERIFICATION",
            business_category=business_category,
            legal_business_name=buyer.legal_business_name,
            business_address=buyer.business_address,
            gstin=check["gstin"],
            gstin_format_valid=check["format_valid"],
            gstin_checksum_valid=check["checksum_valid"],
            duplicate_gstin_flag=check["duplicate_found"],
            is_demo_application=bool(is_demo_application),
        )
        db.add(req)
        db.flush()

    db.add(BuyerVerification(
        buyer_id=buyer.id,
        document_type="GST_CERTIFICATE",
        document_number=check["gstin"],
        status="pending",
        review_notes="Demo GST application — NOT officially checked." if is_demo_application else "Awaiting admin review of GST certificate and registration status.",
    ))
    db.add(VerificationReview(
        request_type="buyer",
        verification_request_id=req.id,
        reviewer_profile_id=actor.id if actor else buyer.profile_id,
        previous_status=prev_status,
        new_status="PENDING_VERIFICATION",
        action="submitted" if prev_status == "NOT_SUBMITTED" else "resubmitted",
        reason="GSTIN format validated & queued for admin verification. NOT automatically verified.",
        verification_method="demo_submission" if is_demo_application else "buyer_gst_submission",
    ))
    _notify_admins(
        db,
        title=f"Buyer GST Verification ({req.request_code})",
        message=f"{buyer.business_name} submitted GSTIN {check['gstin']} for verification review.",
        entity_type="buyer_verification",
        entity_id=req.id,
    )
    log_audit(db, "buyer.verification.submitted", "buyer_verification", req.id, actor or buyer.profile, {"gstin": check["gstin"], "checksum_valid": check["checksum_valid"], "is_demo": is_demo_application})
    return req, check


# ---------------- Schemas ----------------
class FarmerVerifySubmitPayload(BaseModel):
    fpo_id: str
    farmer_category: Literal["owner_cultivator", "tenant_farmer", "sharecropper", "other"] = "owner_cultivator"
    crops_cultivated: list[str] = Field(default_factory=list)
    cultivated_area_acres: float | None = Field(default=None, gt=0)
    farming_location: str = Field(default="", max_length=300)
    is_demo_application: bool = False


class FarmerVerifyReviewPayload(BaseModel):
    action: Literal["under_review", "request_info", "approve", "reject"]
    documents_reviewed: bool = False
    farming_activity_confirmed: bool = False
    fpo_membership_confirmed: bool = False
    local_verification_findings: str = Field(default="", max_length=1000)
    field_verification_performed: bool = False
    field_verification_findings: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=600)
    notes: str = Field(default="", max_length=1000)


class ValidateGstinPayload(BaseModel):
    gstin: str


class BuyerVerifySubmitPayload(BaseModel):
    gstin: str = Field(min_length=5, max_length=24)
    legal_business_name: str = Field(default="", max_length=200)
    business_address: str = Field(default="", max_length=500)
    business_category: Literal["gst_registered_commercial", "processor", "exporter", "other"] = "gst_registered_commercial"
    is_demo_application: bool = False


class OfficialGstCheckPayload(BaseModel):
    method: Literal["manual_gst_portal", "official_api", "demo_not_official"] = "manual_gst_portal"
    observed_status: str = Field(default="ACTIVE", max_length=60)
    observed_legal_name: str = Field(default="", max_length=200)
    business_name_match: bool = True
    notes: str = Field(default="", max_length=1000)


class BuyerVerifyReviewPayload(BaseModel):
    action: Literal["under_review", "request_info", "approve", "reject", "suspend"]
    certificate_reviewed: bool = False
    business_name_match: bool = False
    reason: str = Field(default="", max_length=600)
    notes: str = Field(default="", max_length=1000)


# ---------------- Farmer Verification Endpoints ----------------
@router.post("/verification/farmer/submit", status_code=201)
async def submit_farmer_verification(
    payload: FarmerVerifySubmitPayload,
    profile: Profile = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
):
    if not profile.farmer:
        raise HTTPException(status_code=404, detail="Farmer profile not found.")
    req = create_or_update_farmer_verification_request(
        db,
        profile.farmer,
        fpo_id=payload.fpo_id,
        farmer_category=payload.farmer_category,
        crops_cultivated=payload.crops_cultivated,
        cultivated_area_acres=payload.cultivated_area_acres,
        farming_location=payload.farming_location,
        is_demo_application=payload.is_demo_application,
        actor=profile,
    )
    db.commit()
    db.refresh(req)
    ser = _serialize_farmer_request(req, db, include_contact=True)
    await ws_manager.broadcast_dashboard("farmer.verification.submitted", ser)
    return ser


@router.get("/verification/farmer/me")
def get_my_farmer_verification(
    profile: Profile = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
):
    farmer = profile.farmer
    if not farmer:
        raise HTTPException(status_code=404, detail="Farmer profile not found.")
    req = db.scalar(
        select(FarmerVerificationRequest)
        .where(FarmerVerificationRequest.farmer_id == farmer.id)
        .order_by(desc(FarmerVerificationRequest.created_at))
    )
    return {
        "verification_status": farmer.verification_status or "NOT_SUBMITTED",
        "is_verified": is_farmer_verified(farmer),
        "farmer_id": farmer.id,
        "assigned_fpo_id": farmer.coordinator_id,
        "verified_at": farmer.verified_at.isoformat() if farmer.verified_at else None,
        "verification_notes": farmer.verification_notes,
        "required_documents": [
            "Pattadar passbook / land record (for owner cultivators)",
            "Tenancy / lease document OR officer-assisted local farming evidence (for tenant farmers — land ownership is NOT required)",
            "Cultivation record or FPO membership document",
            "Note: Aadhaar upload is NOT mandatory.",
        ],
        "application": _serialize_farmer_request(req, db, include_contact=True) if req else None,
    }


@router.post("/verification/farmer/documents", status_code=201)
async def upload_farmer_verification_document(
    document_type: str = Form(...),
    is_demo_document: bool = Form(default=False),
    file: UploadFile = File(...),
    profile: Profile = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
):
    if not profile.farmer:
        raise HTTPException(status_code=404, detail="Farmer profile not found.")
    req = db.scalar(
        select(FarmerVerificationRequest)
        .where(FarmerVerificationRequest.farmer_id == profile.farmer.id)
        .order_by(desc(FarmerVerificationRequest.created_at))
    )
    if not req:
        raise HTTPException(status_code=400, detail="Submit your farmer verification application (selecting an FPO) before uploading documents.")
    data = await file.read()
    ext, mime = validate_and_detect_doc_bytes(file.filename or "doc.pdf", data)
    key = store_private_document(settings.private_docs_dir, "farmer", req.id, ext, data)
    doc = VerificationDocument(
        request_type="farmer",
        verification_request_id=req.id,
        owner_profile_id=profile.id,
        document_type=document_type.strip()[:60],
        original_filename=Path(file.filename or "document").name[:200],
        content_type=mime,
        file_size_bytes=len(data),
        storage_key=key,
        is_demo_document=bool(is_demo_document),
        review_status="pending",
    )
    db.add(doc)
    log_audit(db, "farmer.verification.doc_uploaded", "verification_document", doc.id, profile, {"type": doc.document_type, "is_demo": is_demo_document})
    db.commit()
    db.refresh(doc)
    return _serialize_doc(doc)


@router.get("/fpo/verifications")
def list_fpo_farmer_verifications(
    status_filter: str | None = Query(default=None, alias="status"),
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    fpo_id = _get_fpo_officer_permission(db, profile, "can_verify_farmers")
    q = select(FarmerVerificationRequest).where(FarmerVerificationRequest.assigned_fpo_id == fpo_id)
    if status_filter:
        q = q.where(FarmerVerificationRequest.status == status_filter)
    all_rows = db.scalars(
        select(FarmerVerificationRequest).where(FarmerVerificationRequest.assigned_fpo_id == fpo_id)
    ).all()
    filtered = db.scalars(q.order_by(desc(FarmerVerificationRequest.submitted_at))).all()
    counts = {
        "total": len(all_rows),
        "pending": sum(1 for r in all_rows if r.status == "PENDING_VERIFICATION"),
        "under_review": sum(1 for r in all_rows if r.status == "UNDER_REVIEW"),
        "additional_info": sum(1 for r in all_rows if r.status == "ADDITIONAL_INFORMATION_REQUIRED"),
        "verified": sum(1 for r in all_rows if r.status == "VERIFIED"),
        "rejected": sum(1 for r in all_rows if r.status == "REJECTED"),
    }
    return {
        "fpo_id": fpo_id,
        "counts": counts,
        "applications": [_serialize_farmer_request(r, db, include_contact=True) for r in filtered],
    }


@router.post("/fpo/verifications/{request_id}/review")
async def review_farmer_verification(
    request_id: str,
    payload: FarmerVerifyReviewPayload,
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    fpo_id = _get_fpo_officer_permission(db, profile, "can_verify_farmers")
    req = db.get(FarmerVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Farmer verification request not found.")
    if profile.role.name != "admin" and req.assigned_fpo_id != fpo_id:
        raise HTTPException(status_code=403, detail="You can only review farmer applications assigned to your own FPO.")
    if req.applicant_profile_id == profile.id:
        raise HTTPException(status_code=403, detail="Self-approval is strictly prohibited.")

    if payload.action in ("reject", "request_info") and not (payload.reason or "").strip():
        raise HTTPException(status_code=422, detail="A clear reason is required when rejecting or requesting additional information.")

    status_map = {
        "under_review": "UNDER_REVIEW",
        "request_info": "ADDITIONAL_INFORMATION_REQUIRED",
        "approve": "VERIFIED",
        "reject": "REJECTED",
    }
    prev_status = req.status
    new_status = status_map[payload.action]
    now = utc_now()

    req.status = new_status
    req.assigned_reviewer_id = profile.id
    req.documents_reviewed = payload.documents_reviewed or req.documents_reviewed
    req.farming_activity_confirmed = payload.farming_activity_confirmed or req.farming_activity_confirmed
    req.fpo_membership_confirmed = payload.fpo_membership_confirmed or req.fpo_membership_confirmed
    if payload.local_verification_findings:
        req.local_verification_findings = payload.local_verification_findings.strip()
    if payload.field_verification_performed:
        req.field_verification_performed = True
        req.field_verification_findings = payload.field_verification_findings.strip()
    if payload.reason:
        req.decision_reason = payload.reason.strip()
    if payload.notes:
        req.review_notes = payload.notes.strip()
    req.verification_method = "demo_fpo_review" if req.is_demo_application else "fpo_officer_manual"
    req.reviewed_at = now

    farmer = db.get(Farmer, req.farmer_id)
    if farmer:
        farmer.verification_status = new_status
        farmer.verification_notes = payload.reason.strip() or payload.notes.strip() or farmer.verification_notes
        if new_status == "VERIFIED":
            farmer.verified_by_id = profile.id
            farmer.verified_at = now

    # Update document statuses on review
    if payload.action == "approve":
        docs = db.scalars(
            select(VerificationDocument).where(VerificationDocument.request_type == "farmer", VerificationDocument.verification_request_id == req.id)
        ).all()
        for d in docs:
            d.review_status = "reviewed"

    db.add(VerificationReview(
        request_type="farmer",
        verification_request_id=req.id,
        reviewer_profile_id=profile.id,
        previous_status=prev_status,
        new_status=new_status,
        action=payload.action,
        reason=payload.reason.strip(),
        notes=payload.notes.strip(),
        verification_method=req.verification_method,
    ))
    event_map = {
        "VERIFIED": "farmer.verification.approved",
        "REJECTED": "farmer.verification.rejected",
        "ADDITIONAL_INFORMATION_REQUIRED": "farmer.verification.additional_info_required",
        "UNDER_REVIEW": "farmer.verification.under_review",
    }
    if farmer:
        notify_user(
            db,
            farmer.profile_id,
            title=f"Farmer Verification Update: {new_status.replace('_', ' ')}",
            message=(
                "Your farmer account is now verified by your authorised FPO officer. Marketplace selling is enabled!"
                if new_status == "VERIFIED"
                else f"Status: {new_status.replace('_', ' ')}. {payload.reason or payload.notes}".strip()
            ),
            category=event_map.get(new_status, "verification"),
            entity_type="farmer_verification",
            entity_id=req.id,
        )
    log_audit(db, event_map.get(new_status, "farmer.verification.reviewed"), "farmer_verification", req.id, profile, {"action": payload.action, "new_status": new_status})
    db.commit()
    db.refresh(req)
    ser = _serialize_farmer_request(req, db, include_contact=True)
    await ws_manager.broadcast_dashboard(event_map.get(new_status, "farmer.verification.updated"), ser)
    return ser


# ---------------- Buyer GST Verification Endpoints ----------------
@router.post("/verification/buyer/validate-gstin")
def check_gstin_endpoint(payload: ValidateGstinPayload, db: Session = Depends(get_db)):
    return validate_gstin(payload.gstin, db=db)


@router.post("/verification/buyer/submit", status_code=201)
async def submit_buyer_verification(
    payload: BuyerVerifySubmitPayload,
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    if not profile.buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    req, check = create_or_update_buyer_verification_request(
        db,
        profile.buyer,
        gstin=payload.gstin,
        legal_business_name=payload.legal_business_name,
        business_address=payload.business_address,
        business_category=payload.business_category,
        is_demo_application=payload.is_demo_application,
        actor=profile,
    )
    db.commit()
    db.refresh(req)
    ser = _serialize_buyer_request(req, db)
    await ws_manager.broadcast_dashboard("buyer.verification.submitted", ser)
    return {"application": ser, "gstin_validation": check}


@router.get("/verification/buyer/me")
def get_my_buyer_verification(
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    buyer = profile.buyer
    if not buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    req = db.scalar(
        select(BuyerVerificationRequest)
        .where(BuyerVerificationRequest.buyer_id == buyer.id)
        .order_by(desc(BuyerVerificationRequest.created_at))
    )
    return {
        "verification_status": buyer.verification_status or "NOT_SUBMITTED",
        "is_verified": is_buyer_verified(buyer),
        "buyer_id": buyer.id,
        "gst_number": buyer.gst_number,
        "verified_at": buyer.verified_at.isoformat() if buyer.verified_at else None,
        "verification_notes": buyer.verification_notes,
        "required_documents": [
            "GST Registration Certificate (PDF, JPG, or PNG — max 5 MB)",
            "Valid 15-character GSTIN matching your legal business name",
            "Note: GST verification is this marketplace's onboarding policy for the GST-registered commercial buyer category.",
        ],
        "application": _serialize_buyer_request(req, db) if req else None,
    }


@router.post("/verification/buyer/documents", status_code=201)
async def upload_buyer_gst_certificate(
    document_type: str = Form(default="GST_CERTIFICATE"),
    is_demo_document: bool = Form(default=False),
    file: UploadFile = File(...),
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    if not profile.buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    req = db.scalar(
        select(BuyerVerificationRequest)
        .where(BuyerVerificationRequest.buyer_id == profile.buyer.id)
        .order_by(desc(BuyerVerificationRequest.created_at))
    )
    if not req:
        raise HTTPException(status_code=400, detail="Submit your GSTIN and business details before uploading your GST certificate.")
    data = await file.read()
    ext, mime = validate_and_detect_doc_bytes(file.filename or "gst.pdf", data)
    key = store_private_document(settings.private_docs_dir, "buyer", req.id, ext, data)
    doc = VerificationDocument(
        request_type="buyer",
        verification_request_id=req.id,
        owner_profile_id=profile.id,
        document_type=document_type.strip()[:60],
        original_filename=Path(file.filename or "gst_certificate").name[:200],
        content_type=mime,
        file_size_bytes=len(data),
        storage_key=key,
        is_demo_document=bool(is_demo_document),
        review_status="pending",
    )
    db.add(doc)
    # Uploading a document NEVER auto-approves the buyer!
    log_audit(db, "buyer.verification.doc_uploaded", "verification_document", doc.id, profile, {"type": doc.document_type, "is_demo": is_demo_document})
    db.commit()
    db.refresh(doc)
    return _serialize_doc(doc)


@router.get("/admin/verifications/buyers")
def list_admin_buyer_verifications(
    status_filter: str | None = Query(default=None, alias="status"),
    profile: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    all_rows = db.scalars(select(BuyerVerificationRequest)).all()
    q = select(BuyerVerificationRequest)
    if status_filter:
        q = q.where(BuyerVerificationRequest.status == status_filter)
    filtered = db.scalars(q.order_by(desc(BuyerVerificationRequest.submitted_at))).all()
    counts = {
        "total": len(all_rows),
        "pending": sum(1 for r in all_rows if r.status == "PENDING_VERIFICATION"),
        "under_review": sum(1 for r in all_rows if r.status == "UNDER_REVIEW"),
        "additional_info": sum(1 for r in all_rows if r.status == "ADDITIONAL_INFORMATION_REQUIRED"),
        "verified": sum(1 for r in all_rows if r.status == "VERIFIED"),
        "rejected": sum(1 for r in all_rows if r.status == "REJECTED"),
        "suspended": sum(1 for r in all_rows if r.status == "SUSPENDED"),
    }
    return {
        "counts": counts,
        "official_gst_api_configured": bool(settings.gst_api_url and settings.gst_api_key),
        "applications": [_serialize_buyer_request(r, db) for r in filtered],
    }


@router.post("/admin/verifications/buyers/{request_id}/gst-check")
async def record_official_gst_check(
    request_id: str,
    payload: OfficialGstCheckPayload,
    profile: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    req = db.get(BuyerVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Buyer verification request not found.")
    now = utc_now()

    if payload.method == "official_api":
        if not (settings.gst_api_url and settings.gst_api_key):
            raise HTTPException(
                status_code=400,
                detail="No official GST verification API is configured (GST_API_URL / GST_API_KEY missing). Use manual GST portal check instead.",
            )
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(
                    settings.gst_api_url,
                    params={"gstin": req.gstin},
                    headers={"Authorization": f"Bearer {settings.gst_api_key}"},
                )
                r.raise_for_status()
                body = r.json()
                req.official_gst_status = str(body.get("status") or body.get("sts") or "CHECKED")
                req.official_gst_legal_name = str(body.get("legal_name") or body.get("lgnm") or "")
                req.official_gst_checked = True
                req.official_gst_method = "official_api"
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Official GST API lookup failed: {exc}")
    elif payload.method == "demo_not_official":
        # Strictly honest: NEVER mark official_gst_checked=True for demo checks!
        req.official_gst_checked = False
        req.official_gst_status = "DEMO_NOT_OFFICIALLY_CHECKED"
        req.official_gst_legal_name = payload.observed_legal_name.strip()
        req.official_gst_method = "demo_not_official"
        req.business_name_match = payload.business_name_match
    else:
        req.official_gst_checked = True
        req.official_gst_status = payload.observed_status.strip().upper()
        req.official_gst_legal_name = payload.observed_legal_name.strip()
        req.official_gst_method = "manual_gst_portal"
        req.business_name_match = payload.business_name_match

    req.official_gst_checked_at = now
    if payload.notes:
        req.review_notes = payload.notes.strip()
    log_audit(db, "buyer.verification.gst_checked", "buyer_verification", req.id, profile, {"method": req.official_gst_method, "status": req.official_gst_status})
    db.commit()
    db.refresh(req)
    return _serialize_buyer_request(req, db)


@router.post("/admin/verifications/buyers/{request_id}/review")
async def review_buyer_verification(
    request_id: str,
    payload: BuyerVerifyReviewPayload,
    profile: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    req = db.get(BuyerVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Buyer verification request not found.")
    if payload.action in ("reject", "request_info", "suspend") and not (payload.reason or "").strip():
        raise HTTPException(status_code=422, detail="A clear reason is required when rejecting, suspending, or requesting additional info.")

    status_map = {
        "under_review": "UNDER_REVIEW",
        "request_info": "ADDITIONAL_INFORMATION_REQUIRED",
        "approve": "VERIFIED",
        "reject": "REJECTED",
        "suspend": "SUSPENDED",
    }
    prev_status = req.status
    new_status = status_map[payload.action]
    now = utc_now()

    req.status = new_status
    req.assigned_reviewer_id = profile.id
    req.certificate_reviewed = payload.certificate_reviewed or req.certificate_reviewed
    req.business_name_match = payload.business_name_match or req.business_name_match
    if payload.reason:
        req.decision_reason = payload.reason.strip()
    if payload.notes:
        req.review_notes = payload.notes.strip()
    req.verification_method = "demo_admin_review" if req.is_demo_application else "admin_manual_gst_review"
    req.reviewed_at = now

    buyer = db.get(Buyer, req.buyer_id)
    if buyer:
        buyer.verification_status = new_status
        buyer.verification_notes = payload.reason.strip() or payload.notes.strip() or buyer.verification_notes
        if new_status == "VERIFIED":
            buyer.verified_by_id = profile.id
            buyer.verified_at = now

    # Keep legacy BuyerVerification table in sync too
    legacy = db.scalar(select(BuyerVerification).where(BuyerVerification.buyer_id == req.buyer_id).order_by(desc(BuyerVerification.created_at)))
    if legacy:
        legacy.status = "approved" if new_status == "VERIFIED" else new_status.lower()
        legacy.reviewer_id = profile.id
        legacy.review_notes = payload.reason.strip() or payload.notes.strip() or legacy.review_notes
        legacy.reviewed_at = now

    if payload.action == "approve":
        docs = db.scalars(
            select(VerificationDocument).where(VerificationDocument.request_type == "buyer", VerificationDocument.verification_request_id == req.id)
        ).all()
        for d in docs:
            d.review_status = "reviewed"

    db.add(VerificationReview(
        request_type="buyer",
        verification_request_id=req.id,
        reviewer_profile_id=profile.id,
        previous_status=prev_status,
        new_status=new_status,
        action=payload.action,
        reason=payload.reason.strip(),
        notes=payload.notes.strip(),
        verification_method=req.verification_method,
    ))
    event_map = {
        "VERIFIED": "buyer.verification.approved",
        "REJECTED": "buyer.verification.rejected",
        "SUSPENDED": "account.verification.suspended",
        "ADDITIONAL_INFORMATION_REQUIRED": "buyer.verification.additional_info_required",
        "UNDER_REVIEW": "buyer.verification.under_review",
    }
    if buyer:
        notify_user(
            db,
            buyer.profile_id,
            title=f"Buyer Verification Update: {new_status.replace('_', ' ')}",
            message=(
                "Your business registration has been reviewed and approved. You can now receive recommendations and submit bids."
                if new_status == "VERIFIED"
                else f"Status: {new_status.replace('_', ' ')}. {payload.reason or payload.notes}".strip()
            ),
            category=event_map.get(new_status, "verification"),
            entity_type="buyer_verification",
            entity_id=req.id,
        )
    log_audit(db, event_map.get(new_status, "buyer.verification.reviewed"), "buyer_verification", req.id, profile, {"action": payload.action, "new_status": new_status})
    db.commit()
    db.refresh(req)
    ser = _serialize_buyer_request(req, db)
    await ws_manager.broadcast_dashboard(event_map.get(new_status, "buyer.verification.updated"), ser)
    return ser


# ---------------- Secure Authenticated Document Access ----------------
@router.get("/verification/documents/{doc_id}")
def download_private_verification_document(
    doc_id: str,
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    doc = db.get(VerificationDocument, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    role = profile.role.name if profile.role else ""
    authorized = False
    if role == "admin":
        authorized = True
    elif doc.owner_profile_id == profile.id:
        authorized = True
    elif doc.request_type == "farmer" and role == "fpo_coordinator":
        req = db.get(FarmerVerificationRequest, doc.verification_request_id)
        try:
            fpo_id = _get_fpo_officer_permission(db, profile, "can_verify_farmers")
            if req and req.assigned_fpo_id == fpo_id:
                authorized = True
        except HTTPException:
            authorized = False

    if not authorized:
        raise HTTPException(status_code=403, detail="You are not authorized to access this private verification document.")

    file_path = (settings.private_docs_dir / doc.storage_key).resolve()
    if not str(file_path).startswith(str(settings.private_docs_dir.resolve())) or not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored document file not found.")

    log_audit(db, "verification.doc_accessed", "verification_document", doc.id, profile, {"request_type": doc.request_type})
    db.commit()
    return FileResponse(
        path=str(file_path),
        media_type=doc.content_type,
        filename=doc.original_filename or "verification_document",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/verification/documents/{doc_id}")
def delete_private_verification_document(
    doc_id: str,
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    doc = db.get(VerificationDocument, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    role = profile.role.name if profile.role else ""
    if role != "admin" and doc.owner_profile_id != profile.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this document.")
    if role != "admin" and doc.review_status == "reviewed":
        raise HTTPException(status_code=409, detail="Already-reviewed documents cannot be deleted by applicant.")
    file_path = (settings.private_docs_dir / doc.storage_key).resolve()
    if str(file_path).startswith(str(settings.private_docs_dir.resolve())) and file_path.exists():
        file_path.unlink()
    db.delete(doc)
    log_audit(db, "verification.doc_deleted", "verification_document", doc_id, profile)
    db.commit()
    return {"deleted": True, "id": doc_id}
