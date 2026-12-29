"""Auth, farmers, buyers, crops, and crop-lot management routes."""

from __future__ import annotations

import secrets
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    Buyer,
    BuyerPreference,
    BuyerVerification,
    ConsentRecord,
    Crop,
    CropImage,
    CropLot,
    Farmer,
    FPOCoordinator,
    Profile,
    Role,
)
from app.schemas import (
    BuyerSettingsUpdate,
    BuyerVerificationReview,
    BuyerVerificationSubmit,
    CropLotCreate,
    CropLotUpdate,
    FarmerCreateByCoordinator,
    FarmerUpdate,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from app.security.auth import (
    create_access_token,
    get_current_profile,
    hash_password,
    require_roles,
    verify_password,
)
from app.services.auction_engine import log_audit, notify_user
from app.utils.domain import convert_to_kg, utc_now
from app.api.serializers import serialize_buyer, serialize_lot, serialize_profile

router = APIRouter(prefix="/api", tags=["Core & Identity"])

ALLOWED_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


# ---------------- Auth ----------------
@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    phone = payload.phone.strip()
    existing = db.scalar(select(Profile).where(Profile.phone == phone))
    if existing:
        raise HTTPException(status_code=409, detail="An account with this phone number already exists.")
    if payload.email:
        email_clean = payload.email.strip().lower()
        if db.scalar(select(Profile).where(Profile.email == email_clean)):
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
    else:
        email_clean = None

    role = db.scalar(select(Role).where(Role.name == payload.role))
    if not role:
        raise HTTPException(status_code=400, detail="Requested role is unavailable.")

    profile = Profile(
        role_id=role.id,
        full_name=payload.full_name.strip(),
        phone=phone,
        email=email_clean,
        password_hash=hash_password(payload.password),
        preferred_language=payload.preferred_language,
        is_active=True,
        is_demo=False,
    )
    db.add(profile)
    db.flush()

    if payload.role == "farmer":
        from app.api.routes_verification import create_or_update_farmer_verification_request
        linked_coord_id = None
        if payload.coordinator_id:
            coord = db.get(FPOCoordinator, payload.coordinator_id)
            if coord:
                linked_coord_id = coord.id
        farmer_obj = Farmer(
            profile_id=profile.id,
            coordinator_id=linked_coord_id,
            village=payload.village,
            mandal=payload.mandal,
            district=payload.district,
            state=payload.state,
            default_pickup_location=payload.farming_location or f"{payload.village}, {payload.district}",
            land_area_acres=payload.land_area_acres,
            farmer_category=payload.farmer_category or "owner_cultivator",
            crops_cultivated=[c.strip() for c in (payload.crops_cultivated or []) if c and c.strip()],
            verification_status="NOT_SUBMITTED",
            consent_status=payload.consent_granted,
        )
        db.add(farmer_obj)
        db.flush()
        # Automatically submit verification application to the selected FPO officer (or same-district FPO for independent farmers) — NEVER auto-verify!
        verification_target_fpo_id = linked_coord_id
        if not verification_target_fpo_id and payload.verification_fpo_id:
            v_coord = db.get(FPOCoordinator, payload.verification_fpo_id)
            if v_coord:
                verification_target_fpo_id = v_coord.id
        if not verification_target_fpo_id:
            all_coords = db.scalars(select(FPOCoordinator).order_by(FPOCoordinator.created_at)).all()
            target_dist = (payload.district or "").strip().lower()
            matched_coord = next(
                (c for c in all_coords if (c.district or "").strip().lower() == target_dist),
                all_coords[0] if all_coords else None,
            )
            if matched_coord:
                verification_target_fpo_id = matched_coord.id

        if verification_target_fpo_id:
            create_or_update_farmer_verification_request(
                db,
                farmer_obj,
                fpo_id=verification_target_fpo_id,
                farmer_category=farmer_obj.farmer_category,
                crops_cultivated=farmer_obj.crops_cultivated,
                cultivated_area_acres=payload.land_area_acres,
                farming_location=payload.farming_location or f"{payload.village}, {payload.mandal}, {payload.district}".strip(" ,"),
                is_demo_application=bool(payload.is_demo_application),
                actor=profile,
            )
    elif payload.role == "buyer":
        from app.services.matching_engine import normalize_crop_canonical
        from app.api.routes_verification import create_or_update_buyer_verification_request
        from app.services.gst_validator import normalize_gstin
        has_pref = bool(payload.preferred_crop and payload.preferred_crop.strip())
        clean_gst = normalize_gstin(payload.gst_number)
        # Registration NEVER automatically verifies a buyer!
        buyer = Buyer(
            profile_id=profile.id,
            business_name=payload.business_name or f"{payload.full_name.strip()} Traders",
            legal_business_name=(payload.legal_business_name or payload.business_name or f"{payload.full_name.strip()} Traders").strip(),
            business_type=payload.business_type,
            business_category=payload.business_category or "gst_registered_commercial",
            business_address=(payload.business_address or f"{payload.village}, {payload.district}, {payload.state}").strip(),
            gst_number=clean_gst or None,
            city=payload.village,
            district=payload.district,
            state=payload.state,
            procurement_area=payload.procurement_area or payload.district,
            quality_requirement=payload.quality_requirement or "Standard physical quality check",
            transport_preference=payload.transport_preference or "buyer_pickup",
            payment_preference=payload.payment_preference or "Bank Transfer / NEFT",
            verification_status="NOT_SUBMITTED",
            call_opt_in=bool(payload.call_opt_in),
            is_available=bool(payload.is_available),
            profile_completed=has_pref,
        )
        db.add(buyer)
        db.flush()
        if clean_gst:
            create_or_update_buyer_verification_request(
                db,
                buyer,
                gstin=clean_gst,
                legal_business_name=buyer.legal_business_name,
                business_address=buyer.business_address,
                business_category=buyer.business_category,
                is_demo_application=bool(payload.is_demo_application),
                actor=profile,
            )
        if has_pref:
            canon = normalize_crop_canonical(
                crop_name=payload.preferred_crop,
                subtype_hint=payload.preferred_crop_subtype,
            )
            req_kg = convert_to_kg(payload.required_quantity, payload.required_quantity_unit) if payload.required_quantity else None
            max_kg = req_kg or Decimal("50000")
            db.add(BuyerPreference(
                buyer_id=buyer.id,
                crop_name=canon["name_en"],
                crop_slug=canon["slug"],
                crop_subtype=canon["subtype"],
                preferred_varieties=payload.preferred_varieties or [],
                preferred_districts=[d.strip() for d in (payload.procurement_area or payload.district).split(",") if d.strip()],
                required_qty_kg=req_kg,
                min_qty_kg=Decimal("1"),
                max_qty_kg=max_kg,
                remaining_capacity_kg=req_kg or max_kg,
                max_price_per_kg=payload.max_price_per_kg,
                quality_requirement=payload.quality_requirement or "",
                transport_preference=payload.transport_preference or "",
            ))
    elif payload.role == "fpo_coordinator":
        from app.models import FPOOfficer
        coord = FPOCoordinator(
            profile_id=profile.id,
            fpo_name=payload.fpo_name or f"{payload.full_name.strip()} FPO",
            district=payload.district,
            state=payload.state,
            assigned_villages=[payload.village],
            verification_permission=True,
            member_mgmt_permission=True,
            inventory_permission=True,
            negotiation_permission=True,
        )
        db.add(coord)
        db.flush()
        db.add(FPOOfficer(
            fpo_id=coord.id,
            profile_id=profile.id,
            can_manage_members=True,
            can_verify_farmers=True,
            can_manage_inventory=True,
            can_negotiate=True,
            is_active=True,
        ))

    db.add(ConsentRecord(
        profile_id=profile.id,
        consent_type="platform_terms_and_privacy",
        granted=payload.consent_granted,
        channel="web",
        recorded_by=profile.id,
    ))
    log_audit(db, "auth.register", "profile", profile.id, profile, {"role": payload.role})
    db.commit()
    db.refresh(profile)

    token = create_access_token(profile.id, payload.role)
    return TokenResponse(access_token=token, user=serialize_profile(profile))


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    profile = db.scalar(select(Profile).where(or_(Profile.phone == ident, Profile.email == ident.lower())))
    if not profile or not verify_password(payload.password, profile.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid phone/email or password.")
    if not profile.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is deactivated.")

    role_name = profile.role.name if profile.role else "farmer"
    log_audit(db, "auth.login", "profile", profile.id, profile)
    db.commit()
    token = create_access_token(profile.id, role_name)
    return TokenResponse(access_token=token, user=serialize_profile(profile))


@router.get("/auth/me")
def get_me(profile: Profile = Depends(get_current_profile)):
    return serialize_profile(profile)


@router.get("/fpo-coordinators/public")
def list_public_fpo_coordinators(response: Response, db: Session = Depends(get_db)):
    """Public non-sensitive list of REAL registered FPOs only (never returns dummy/demo FPOs)."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    rows = db.scalars(
        select(FPOCoordinator)
        .join(Profile, FPOCoordinator.profile_id == Profile.id)
        .where(Profile.is_demo.is_(False))
        .order_by(FPOCoordinator.fpo_name)
    ).all()
    return [
        {
            "id": c.id,
            "fpo_name": c.fpo_name,
            "coordinator_name": c.profile.full_name if c.profile else "",
            "district": c.district,
            "state": c.state,
        }
        for c in rows
    ]


@router.post("/auth/logout")
def logout(profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    log_audit(db, "auth.logout", "profile", profile.id, profile)
    db.commit()
    return {"status": "logged_out"}


# ---------------- Farmers ----------------
@router.get("/farmers")
def list_farmers(
    search: str | None = Query(default=None),
    profile: Profile = Depends(require_roles("admin", "fpo_coordinator")),
    db: Session = Depends(get_db),
):
    q = select(Farmer).join(Profile, Farmer.profile_id == Profile.id)
    if profile.role.name == "fpo_coordinator" and profile.coordinator:
        q = q.where(Farmer.coordinator_id == profile.coordinator.id)
    if search:
        like = f"%{search.strip()}%"
        q = q.where(or_(Profile.full_name.ilike(like), Farmer.village.ilike(like), Farmer.district.ilike(like)))
    rows = db.scalars(q.order_by(Farmer.created_at.desc())).all()
    return [
        {
            "id": f.id,
            "profile_id": f.profile_id,
            "full_name": f.profile.full_name,
            "phone": f.profile.phone,
            "preferred_language": f.profile.preferred_language,
            "village": f.village,
            "mandal": f.mandal,
            "district": f.district,
            "state": f.state,
            "land_area_acres": float(f.land_area_acres) if f.land_area_acres is not None else None,
            "consent_status": f.consent_status,
            "is_demo": f.profile.is_demo,
            "created_at": f.created_at.isoformat(),
        }
        for f in rows
    ]


@router.post("/farmers", status_code=status.HTTP_201_CREATED)
def register_farmer_by_coordinator(
    payload: FarmerCreateByCoordinator,
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    if not payload.consent_granted:
        raise HTTPException(status_code=400, detail="Farmer consent is mandatory before assisted registration.")
    if db.scalar(select(Profile).where(Profile.phone == payload.phone.strip())):
        raise HTTPException(status_code=409, detail="Phone number is already registered.")
    farmer_role = db.scalar(select(Role).where(Role.name == "farmer"))
    new_prof = Profile(
        role_id=farmer_role.id,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        password_hash=hash_password(secrets.token_urlsafe(12)),
        preferred_language=payload.preferred_language,
    )
    db.add(new_prof)
    db.flush()
    farmer = Farmer(
        profile_id=new_prof.id,
        coordinator_id=profile.coordinator.id if profile.coordinator else None,
        village=payload.village,
        mandal=payload.mandal,
        district=payload.district,
        state=payload.state,
        default_pickup_location=payload.default_pickup_location or f"{payload.village}, {payload.district}",
        land_area_acres=payload.land_area_acres,
        consent_status=True,
    )
    db.add(farmer)
    db.flush()
    db.add(ConsentRecord(
        profile_id=new_prof.id,
        consent_type="fpo_assisted_registration_and_calls",
        granted=True,
        channel="field_coordinator",
        recorded_by=profile.id,
        evidence_note=payload.consent_note,
    ))
    log_audit(db, "farmer.assisted_register", "farmer", farmer.id, profile)
    db.commit()
    return {"id": farmer.id, "profile_id": new_prof.id, "full_name": new_prof.full_name, "village": farmer.village, "district": farmer.district}


@router.patch("/farmers/me")
def update_my_farmer_profile(
    payload: FarmerUpdate,
    profile: Profile = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
):
    farmer = profile.farmer
    if not farmer:
        raise HTTPException(status_code=404, detail="Farmer profile missing.")
    if payload.preferred_language:
        profile.preferred_language = payload.preferred_language
    for field in ("village", "mandal", "district", "default_pickup_location", "land_area_acres"):
        val = getattr(payload, field)
        if val is not None:
            setattr(farmer, field, val)
    db.commit()
    return serialize_profile(profile)


# ---------------- Buyers ----------------
@router.get("/buyers")
def list_buyers(
    verification_status: str | None = Query(default=None),
    profile: Profile = Depends(require_roles("admin", "fpo_coordinator", "farmer")),
    db: Session = Depends(get_db),
):
    q = select(Buyer)
    if verification_status:
        q = q.where(Buyer.verification_status == verification_status)
    elif profile.role.name != "admin" and settings.require_buyer_verification:
        q = q.where(Buyer.verification_status == "VERIFIED")
    rows = db.scalars(q.order_by(Buyer.reliability_score.desc(), Buyer.business_name)).all()
    is_admin = profile.role.name == "admin"
    return [serialize_buyer(b, include_private=is_admin) for b in rows]


@router.get("/buyers/me")
def get_my_buyer(profile: Profile = Depends(require_roles("buyer"))):
    if not profile.buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    return serialize_buyer(profile.buyer, include_private=True)


@router.patch("/buyers/me/preferences")
def update_buyer_preferences(
    payload: BuyerSettingsUpdate,
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    buyer = profile.buyer
    if not buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    if payload.call_opt_in is not None:
        buyer.call_opt_in = payload.call_opt_in
        db.add(ConsentRecord(
            profile_id=profile.id,
            consent_type="automated_voice_calls",
            granted=payload.call_opt_in,
            channel="web",
            recorded_by=profile.id,
        ))
    for field in ("is_available", "city", "district", "gst_number", "mandi_license"):
        val = getattr(payload, field)
        if val is not None:
            setattr(buyer, field, val)
    if payload.preferences is not None:
        for old in list(buyer.preferences):
            db.delete(old)
        db.flush()
        for pref in payload.preferences:
            db.add(BuyerPreference(
                buyer_id=buyer.id,
                crop_name=pref.crop_name,
                preferred_varieties=pref.preferred_varieties,
                preferred_districts=pref.preferred_districts,
                min_qty_kg=pref.min_qty_kg,
                max_qty_kg=pref.max_qty_kg,
                preferred_payment_hours=pref.preferred_payment_hours,
                max_transport_radius_km=pref.max_transport_radius_km,
            ))
    log_audit(db, "buyer.update_preferences", "buyer", buyer.id, profile)
    db.commit()
    db.refresh(buyer)
    return serialize_buyer(buyer, include_private=True)


@router.post("/buyers/me/verification", status_code=status.HTTP_201_CREATED)
def submit_buyer_verification(
    payload: BuyerVerificationSubmit,
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    buyer = profile.buyer
    if not buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    ver = BuyerVerification(
        buyer_id=buyer.id,
        document_type=payload.document_type,
        document_number=payload.document_number,
        document_url=payload.document_url,
        status="pending",
    )
    db.add(ver)
    buyer.verification_status = "pending"
    log_audit(db, "buyer.submit_verification", "buyer", buyer.id, profile, {"doc_type": payload.document_type})
    db.commit()
    return {"id": ver.id, "status": ver.status}


@router.post("/admin/buyers/{buyer_id}/verify")
def admin_verify_buyer(
    buyer_id: str,
    payload: BuyerVerificationReview,
    admin: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    buyer = db.get(Buyer, buyer_id)
    if not buyer:
        raise HTTPException(status_code=404, detail="Buyer not found.")
    buyer.verification_status = payload.status
    latest = db.scalar(
        select(BuyerVerification)
        .where(BuyerVerification.buyer_id == buyer.id)
        .order_by(BuyerVerification.created_at.desc())
        .limit(1)
    )
    if latest:
        latest.status = payload.status
        latest.reviewer_id = admin.id
        latest.review_notes = payload.review_notes
        latest.reviewed_at = utc_now()
    notify_user(
        db,
        buyer.profile_id,
        title=f"Verification {payload.status.title()}",
        message=payload.review_notes or f"Your buyer account verification status is now {payload.status}.",
        category="verification",
    )
    log_audit(db, f"admin.buyer_{payload.status}", "buyer", buyer.id, admin, {"notes": payload.review_notes})
    db.commit()
    db.refresh(buyer)
    return serialize_buyer(buyer, include_private=True)


# ---------------- Crops & Lots ----------------
@router.get("/crops")
def list_crops(db: Session = Depends(get_db)):
    crops = db.scalars(select(Crop).where(Crop.is_active.is_(True)).order_by(Crop.id)).all()
    return [
        {
            "id": c.id,
            "slug": c.slug,
            "name_en": c.name_en,
            "name_te": c.name_te,
            "category": c.category,
            "default_unit": c.default_unit,
            "description": c.description,
            "image_url": c.image_url,
            "varieties": [{"id": v.id, "name_en": v.name_en, "name_te": v.name_te} for v in (c.varieties or [])],
        }
        for c in crops
    ]


@router.get("/lots")
def list_lots(
    status_filter: str | None = Query(default=None, alias="status"),
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    role = profile.role.name
    q = select(CropLot)
    if role == "farmer" and profile.farmer:
        q = q.where(CropLot.farmer_id == profile.farmer.id)
    elif role == "fpo_coordinator" and profile.coordinator:
        q = q.where(CropLot.coordinator_id == profile.coordinator.id)
    elif role == "buyer":
        if not profile.buyer or (settings.require_buyer_verification and (profile.buyer.verification_status or "").upper() != "VERIFIED"):
            return []
        from app.models import Auction, AuctionParticipant, Proposal
        b_id = profile.buyer.id
        prop_lot_ids = select(Proposal.lot_id).where(Proposal.buyer_id == b_id)
        part_lot_ids = select(Auction.lot_id).join(AuctionParticipant, AuctionParticipant.auction_id == Auction.id).where(AuctionParticipant.buyer_id == b_id)
        q = q.where(CropLot.id.in_(prop_lot_ids) | CropLot.id.in_(part_lot_ids))
    if status_filter:
        q = q.where(CropLot.status == status_filter)
    lots = db.scalars(q.order_by(CropLot.created_at.desc())).all()
    return [serialize_lot(l, include_farmer_contact=(role == "admin")) for l in lots]


@router.post("/lots", status_code=status.HTTP_201_CREATED)
def create_lot(
    payload: CropLotCreate,
    profile: Profile = Depends(require_roles("farmer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    role = profile.role.name
    farmer: Farmer | None = None
    if role == "farmer":
        farmer = profile.farmer
    elif payload.farmer_id:
        farmer = db.get(Farmer, payload.farmer_id)
    else:
        raise HTTPException(status_code=422, detail="farmer_id is required for coordinator/admin lot creation.")
    if not farmer:
        raise HTTPException(status_code=404, detail="Farmer not found.")

    from app.services.matching_engine import normalize_crop_canonical
    canon = normalize_crop_canonical(crop_slug=payload.crop_slug, variety_name=payload.variety_name)
    crop = db.scalar(select(Crop).where(Crop.slug == canon["slug"]))
    if not crop:
        crop = Crop(
            slug=canon["slug"],
            name_en=canon["name_en"],
            name_te=canon["name_te"],
            category="Produce",
            default_unit=payload.input_unit,
            description=f"Farmer-listed {canon['name_en']}",
            is_active=True,
        )
        db.add(crop)
        db.flush()

    qty_kg = convert_to_kg(payload.input_quantity, payload.input_unit)
    lot = CropLot(
        farmer_id=farmer.id,
        coordinator_id=profile.coordinator.id if role == "fpo_coordinator" and profile.coordinator else farmer.coordinator_id,
        crop_id=crop.id,
        variety_name=payload.variety_name.strip(),
        input_quantity=payload.input_quantity,
        input_unit=payload.input_unit,
        quantity_kg=qty_kg,
        village=payload.village.strip(),
        district=payload.district.strip(),
        pickup_location=payload.pickup_location.strip(),
        harvest_date=payload.harvest_date,
        declared_quality=payload.declared_quality,
        dryness_status=payload.dryness_status,
        visible_defects=payload.visible_defects,
        storage_conditions=payload.storage_conditions,
        declared_moisture_pct=payload.declared_moisture_pct,
        quality_notes=payload.quality_notes,
        expected_price_per_kg=payload.expected_price_per_kg,
        preferred_payment_timing=payload.preferred_payment_timing,
        available_from=payload.available_from,
        available_until=payload.available_until,
        status="draft",
    )
    db.add(lot)
    db.flush()
    log_audit(db, "lot.create", "crop_lot", lot.id, profile, {"quantity_kg": str(qty_kg), "crop": crop.slug})
    db.commit()
    db.refresh(lot)
    return serialize_lot(lot, include_farmer_contact=(role in ("admin", "farmer")))


@router.get("/lots/{lot_id}")
def get_lot(lot_id: str, profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    lot = db.get(CropLot, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Crop lot not found.")
    role = profile.role.name
    if role == "farmer" and (not profile.farmer or lot.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if role == "buyer" and (not profile.buyer or (settings.require_buyer_verification and (profile.buyer.verification_status or "").upper() != "VERIFIED") or lot.status not in ("confirmed", "in_auction")):
        raise HTTPException(status_code=403, detail="Open listing access required for buyers.")
    return serialize_lot(lot, include_farmer_contact=(role == "admin"))


@router.patch("/lots/{lot_id}")
def update_lot(
    lot_id: str,
    payload: CropLotUpdate,
    profile: Profile = Depends(require_roles("farmer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    lot = db.get(CropLot, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Crop lot not found.")
    if profile.role.name == "farmer" and (not profile.farmer or lot.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Cannot edit another farmer's lot.")
    if lot.status in ("reserved", "sold"):
        raise HTTPException(status_code=409, detail=f"Cannot modify lot in status '{lot.status}'.")

    for field in (
        "variety_name", "village", "district", "pickup_location", "declared_quality",
        "dryness_status", "visible_defects", "storage_conditions", "declared_moisture_pct",
        "quality_notes", "expected_price_per_kg", "preferred_payment_timing",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(lot, field, val)
    if payload.input_quantity is not None or payload.input_unit is not None:
        new_q = payload.input_quantity if payload.input_quantity is not None else lot.input_quantity
        new_u = payload.input_unit if payload.input_unit is not None else lot.input_unit
        lot.input_quantity = new_q
        lot.input_unit = new_u
        lot.quantity_kg = convert_to_kg(new_q, new_u)
    db.commit()
    db.refresh(lot)
    return serialize_lot(lot)


@router.post("/lots/{lot_id}/confirm")
def confirm_lot(
    lot_id: str,
    profile: Profile = Depends(require_roles("farmer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    lot = db.get(CropLot, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Crop lot not found.")
    if profile.role.name == "farmer" and (not profile.farmer or lot.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Cannot confirm another farmer's lot.")
    if lot.status not in ("draft", "confirmed"):
        raise HTTPException(status_code=409, detail=f"Lot cannot be confirmed from status '{lot.status}'.")
    lot.status = "confirmed"
    log_audit(db, "lot.confirm", "crop_lot", lot.id, profile)
    db.commit()
    db.refresh(lot)
    return serialize_lot(lot)


@router.post("/lots/{lot_id}/images", status_code=status.HTTP_201_CREATED)
async def upload_lot_image(
    lot_id: str,
    file: UploadFile = File(...),
    caption: str = "",
    profile: Profile = Depends(require_roles("farmer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    lot = db.get(CropLot, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Crop lot not found.")
    if profile.role.name == "farmer" and (not profile.farmer or lot.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, and WebP images are permitted.")
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Image exceeds 5 MB maximum upload size.")

    ext = ALLOWED_IMAGE_TYPES[file.content_type]
    fname = f"{lot_id}_{secrets.token_hex(6)}{ext}"
    dest = Path(settings.upload_dir) / fname
    dest.write_bytes(raw)
    img = CropImage(
        lot_id=lot.id,
        uploaded_by=profile.id,
        file_url=f"/uploads/{fname}",
        caption=caption[:200],
        source_role=profile.role.name,
    )
    db.add(img)
    db.commit()
    return {"id": img.id, "file_url": img.file_url, "caption": img.caption, "source_role": img.source_role}
