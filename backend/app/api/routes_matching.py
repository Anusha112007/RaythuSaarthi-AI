"""Dynamic Registered Buyer Purchasing Profile, Recommendations & Cross-Account Proposal APIs."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    Auction,
    AuctionParticipant,
    Bid,
    Buyer,
    BuyerPreference,
    ConsentRecord,
    CropLot,
    Farmer,
    Profile,
    Proposal,
)
from app.security.auth import get_current_profile, require_roles
from app.services.auction_engine import generate_code, log_audit, notify_user
from app.services.matching_engine import (
    match_registered_buyers_detailed,
    normalize_crop_canonical,
)
from app.services.ws_manager import ws_manager
from app.utils.domain import convert_to_kg, utc_now

router = APIRouter(prefix="/api", tags=["Dynamic Matching & Proposals"])


# ---------------- Schemas ----------------
class PurchasingPreferenceItem(BaseModel):
    crop_name: str = Field(min_length=2, max_length=100)
    crop_subtype: str = Field(default="any", max_length=40)
    preferred_varieties: list[str] = Field(default_factory=list)
    preferred_districts: list[str] = Field(default_factory=list)
    required_quantity: float | None = Field(default=None, gt=0)
    quantity_unit: Literal["kg", "quintal", "tonne"] = "kg"
    min_qty_kg: float = Field(default=1, ge=0)
    max_qty_kg: float = Field(default=50000, gt=0)
    remaining_capacity_kg: float | None = Field(default=None, ge=0)
    min_price_per_kg: float | None = Field(default=None, gt=0)
    max_price_per_kg: float | None = Field(default=None, gt=0)
    quality_requirement: str = ""
    transport_preference: str = ""
    preferred_payment_hours: int = Field(default=48, ge=1, le=720)


class BuyerPurchasingProfilePayload(BaseModel):
    business_name: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=100)
    procurement_area: str | None = Field(default=None, max_length=200)
    quality_requirement: str | None = Field(default=None, max_length=200)
    transport_preference: str | None = Field(default=None, max_length=80)
    payment_preference: str | None = Field(default=None, max_length=80)
    is_available: bool = True
    call_opt_in: bool | None = None
    preferences: list[PurchasingPreferenceItem] = Field(min_length=1)


class SendProposalPayload(BaseModel):
    lot_id: str
    buyer_ids: list[str] = Field(min_length=1, max_length=20)
    message: str = Field(default="", max_length=500)
    duration_hours: int = Field(default=48, ge=1, le=168)


class DeclineProposalPayload(BaseModel):
    reason: str = Field(default="", max_length=300)


# ---------------- Helpers ----------------
def serialize_purchasing_profile(buyer: Buyer) -> dict[str, Any]:
    return {
        "buyer_id": buyer.id,
        "profile_id": buyer.profile_id,
        "buyer_name": buyer.profile.full_name if buyer.profile else buyer.business_name,
        "business_name": buyer.business_name,
        "city": buyer.city,
        "district": buyer.district,
        "state": buyer.state,
        "procurement_area": buyer.procurement_area or buyer.district,
        "quality_requirement": buyer.quality_requirement,
        "transport_preference": buyer.transport_preference,
        "payment_preference": buyer.payment_preference,
        "is_available": bool(buyer.is_available),
        "call_opt_in": bool(buyer.call_opt_in),
        "verification_status": buyer.verification_status,
        "profile_completed": bool(buyer.profile_completed and len(buyer.preferences or []) > 0),
        "preferences": [
            {
                "id": p.id,
                "crop_name": p.crop_name,
                "crop_slug": p.crop_slug,
                "crop_subtype": p.crop_subtype or "any",
                "preferred_varieties": p.preferred_varieties or [],
                "preferred_districts": p.preferred_districts or [],
                "required_qty_kg": float(p.required_qty_kg) if p.required_qty_kg is not None else None,
                "min_qty_kg": float(p.min_qty_kg or 0),
                "max_qty_kg": float(p.max_qty_kg or 0),
                "remaining_capacity_kg": float(p.remaining_capacity_kg) if p.remaining_capacity_kg is not None else None,
                "min_price_per_kg": float(p.min_price_per_kg) if p.min_price_per_kg is not None else None,
                "max_price_per_kg": float(p.max_price_per_kg) if p.max_price_per_kg is not None else None,
                "quality_requirement": p.quality_requirement or buyer.quality_requirement,
                "transport_preference": p.transport_preference or buyer.transport_preference,
                "preferred_payment_hours": int(p.preferred_payment_hours or 48),
            }
            for p in (buyer.preferences or [])
        ],
    }


def serialize_proposal(p: Proposal, db: Session | None = None) -> dict[str, Any]:
    lot = p.lot
    auc = p.auction
    bid_info = None
    fpo_name = None
    seller_type = getattr(p, "seller_type", "FARMER") or "FARMER"
    contrib_count = int(getattr(p, "contributing_farmers_count", 1) or 1)
    pool_code = None
    if db is not None:
        from app.models import CollectivePool, FPOCoordinator
        if getattr(p, "fpo_id", None):
            fpo_obj = db.get(FPOCoordinator, p.fpo_id)
            fpo_name = fpo_obj.fpo_name if fpo_obj else None
        pool_obj = db.scalar(select(CollectivePool).where(CollectivePool.bulk_lot_id == p.lot_id))
        if pool_obj:
            seller_type = "FPO"
            pool_code = pool_obj.pool_code
            contrib_count = len(pool_obj.members or []) or contrib_count
            if not fpo_name and pool_obj.coordinator:
                fpo_name = pool_obj.coordinator.fpo_name
        if p.auction_id:
            bid = db.scalar(
                select(Bid)
                .where(Bid.auction_id == p.auction_id, Bid.buyer_id == p.buyer_id)
                .order_by(desc(Bid.created_at))
            )
            if bid:
                bid_info = {
                    "bid_id": bid.id,
                    "offered_price_per_kg": float(bid.offered_price_per_kg),
                    "transport_deduction": float(bid.transport_deduction),
                    "net_amount": float(bid.net_amount),
                    "status": bid.status,
                }
    return {
        "id": p.id,
        "proposal_code": p.proposal_code,
        "lot_id": p.lot_id,
        "auction_id": p.auction_id,
        "auction_code": auc.auction_code if auc else None,
        "auction_status": auc.status if auc else None,
        "seller_type": seller_type,
        "fpo_id": getattr(p, "fpo_id", None),
        "fpo_name": fpo_name,
        "pool_code": pool_code,
        "contributing_farmers_count": contrib_count,
        "farmer_id": p.farmer_id,
        "farmer_name": fpo_name if seller_type == "FPO" and fpo_name else (p.farmer.profile.full_name if (p.farmer and p.farmer.profile) else "Farmer"),
        "farmer_location": f"{lot.village}, {lot.district}" if lot else (f"{p.farmer.village}, {p.farmer.district}" if p.farmer else ""),
        "buyer_id": p.buyer_id,
        "buyer_name": p.buyer.business_name if p.buyer else "Buyer",
        "buyer_city": p.buyer.city if p.buyer else "",
        "buyer_verification_status": p.buyer.verification_status if p.buyer else "pending",
        "crop_name": lot.crop.name_en if (lot and lot.crop) else "Produce",
        "crop_subtype": lot.crop_subtype if lot else "any",
        "variety_name": lot.variety_name if lot else "",
        "quantity_kg": float(lot.quantity_kg) if lot else 0.0,
        "expected_price_per_kg": float(lot.expected_price_per_kg) if (lot and lot.expected_price_per_kg is not None) else None,
        "declared_quality": lot.declared_quality if lot else "Standard",
        "transport_preference": lot.transport_preference if lot else "buyer_pickup",
        "status": p.status,
        "message": p.message,
        "match_score": float(p.match_score or 0),
        "match_reasons": p.match_reasons or [],
        "bid": bid_info,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "responded_at": p.responded_at.isoformat() if p.responded_at else None,
    }


def apply_buyer_purchasing_profile(
    db: Session,
    buyer: Buyer,
    payload: BuyerPurchasingProfilePayload,
    actor: Profile,
) -> Buyer:
    if payload.business_name:
        buyer.business_name = payload.business_name.strip()
    if payload.city:
        buyer.city = payload.city.strip()
    if payload.district:
        buyer.district = payload.district.strip()
    if payload.procurement_area is not None:
        buyer.procurement_area = payload.procurement_area.strip()
    if payload.quality_requirement is not None:
        buyer.quality_requirement = payload.quality_requirement.strip()
    if payload.transport_preference is not None:
        buyer.transport_preference = payload.transport_preference.strip()
    if payload.payment_preference is not None:
        buyer.payment_preference = payload.payment_preference.strip()
    buyer.is_available = payload.is_available
    if payload.call_opt_in is not None:
        buyer.call_opt_in = payload.call_opt_in
        db.add(ConsentRecord(
            profile_id=actor.id,
            consent_type="automated_voice_calls",
            granted=payload.call_opt_in,
            channel="web",
            recorded_by=actor.id,
        ))

    for old in list(buyer.preferences or []):
        db.delete(old)
    db.flush()

    for pref in payload.preferences:
        canon = normalize_crop_canonical(
            crop_name=pref.crop_name,
            subtype_hint=pref.crop_subtype if pref.crop_subtype and pref.crop_subtype != "any" else None,
        )
        req_kg: Decimal | None = None
        if pref.required_quantity is not None:
            req_kg = convert_to_kg(pref.required_quantity, pref.quantity_unit)
        max_kg = Decimal(str(pref.max_qty_kg))
        if req_kg is not None and req_kg > max_kg:
            max_kg = req_kg
        rem_kg = Decimal(str(pref.remaining_capacity_kg)) if pref.remaining_capacity_kg is not None else (req_kg or max_kg)
        dists = pref.preferred_districts or ([buyer.district] if buyer.district else [])
        db.add(BuyerPreference(
            buyer_id=buyer.id,
            crop_name=canon["name_en"],
            crop_slug=canon["slug"],
            crop_subtype=canon["subtype"],
            preferred_varieties=pref.preferred_varieties,
            preferred_districts=dists,
            required_qty_kg=req_kg or max_kg,
            min_qty_kg=Decimal(str(pref.min_qty_kg)),
            max_qty_kg=max_kg,
            remaining_capacity_kg=rem_kg,
            min_price_per_kg=Decimal(str(pref.min_price_per_kg)) if pref.min_price_per_kg is not None else None,
            max_price_per_kg=Decimal(str(pref.max_price_per_kg)) if pref.max_price_per_kg is not None else None,
            quality_requirement=pref.quality_requirement or buyer.quality_requirement,
            transport_preference=pref.transport_preference or buyer.transport_preference,
            preferred_payment_hours=pref.preferred_payment_hours,
        ))
    buyer.profile_completed = True
    log_audit(db, "buyer.purchasing_profile_updated", "buyer", buyer.id, actor, {"prefs_count": len(payload.preferences)})
    db.commit()
    db.refresh(buyer)
    return buyer


# ---------------- Buyer Purchasing Profile Routes ----------------
@router.get("/buyers/me/purchasing-profile")
def get_my_purchasing_profile(profile: Profile = Depends(require_roles("buyer"))):
    if not profile.buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    return serialize_purchasing_profile(profile.buyer)


@router.put("/buyers/me/purchasing-profile")
async def save_my_purchasing_profile(
    payload: BuyerPurchasingProfilePayload,
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    if not profile.buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    buyer = apply_buyer_purchasing_profile(db, profile.buyer, payload, profile)
    ser = serialize_purchasing_profile(buyer)
    await ws_manager.broadcast_dashboard("buyer.preferences.updated", {"buyer_id": buyer.id, "business_name": buyer.business_name})
    return ser


# ---------------- Dynamic Recommendations & Diagnostics ----------------
@router.get("/lots/{lot_id}/recommendations")
def get_lot_recommendations(
    lot_id: str,
    only_approved: bool = Query(default=False),
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    lot = db.get(CropLot, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Crop listing not found.")
    role = profile.role.name if profile.role else ""
    if role == "farmer" and profile.farmer and lot.farmer_id != profile.farmer.id:
        raise HTTPException(status_code=403, detail="You can only view recommendations for your own crop listings.")
    result = match_registered_buyers_detailed(db, lot, only_approved=only_approved)
    result.pop("_matched_with_orm", None)
    return result


@router.get("/recommendations")
def get_farmer_recommendations(
    lot_id: str | None = Query(default=None),
    only_approved: bool = Query(default=False),
    profile: Profile = Depends(require_roles("farmer", "admin", "fpo_coordinator")),
    db: Session = Depends(get_db),
):
    """Return dynamic registered buyer recommendations for the farmer's latest (or selected) lot."""
    lot: CropLot | None = None
    if lot_id:
        lot = db.get(CropLot, lot_id)
        if not lot:
            raise HTTPException(status_code=404, detail="Crop listing not found.")
    elif profile.role.name == "farmer" and profile.farmer:
        lot = db.scalar(
            select(CropLot)
            .where(CropLot.farmer_id == profile.farmer.id)
            .order_by(desc(CropLot.updated_at), desc(CropLot.created_at))
            .limit(1)
        )
    else:
        lot = db.scalar(select(CropLot).order_by(desc(CropLot.created_at)).limit(1))

    if not lot:
        real_buyer_count = len(db.scalars(select(Buyer).join(Profile, Buyer.profile_id == Profile.id).where(Profile.is_demo.is_(False))).all())
        return {
            "has_lot": False,
            "farmer_id": profile.farmer.id if profile.farmer else None,
            "lot_id": None,
            "recommended_buyers": [],
            "diagnostics": {
                "total_registered_buyers": real_buyer_count,
                "buyers_with_completed_profiles": 0,
                "eligible_buyers_count": 0,
                "recommended_buyer_ids": [],
                "excluded_buyers": [],
                "no_match_reason": "no_confirmed_crop_listing",
            },
        }
    result = match_registered_buyers_detailed(db, lot, only_approved=only_approved)
    result.pop("_matched_with_orm", None)
    return {"has_lot": True, **result}


# ---------------- Cross-Account Proposals ----------------
def deliver_proposals_to_buyers(
    db: Session,
    lot: CropLot,
    buyer_ids: list[str],
    actor: Profile | None,
    message: str = "",
    duration_hours: int = 48,
) -> tuple[Auction, list[Proposal]]:
    """Create/retrieve Auction and persist real Proposal + AuctionParticipant rows for selected buyers."""
    if lot.status == "draft":
        lot.status = "confirmed"
    auction = db.scalar(
        select(Auction).where(
            Auction.lot_id == lot.id,
            Auction.status.in_(["OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"]),
        )
    )
    # Detect if this lot belongs to an FPO Collective Pool
    from app.models import CollectivePool
    pool = db.scalar(select(CollectivePool).where(CollectivePool.bulk_lot_id == lot.id))
    seller_type = "FPO" if pool else ("FPO" if (actor and actor.role and actor.role.name == "fpo_coordinator") else "FARMER")
    fpo_id = pool.coordinator_id if pool else (lot.coordinator_id if seller_type == "FPO" else None)
    contrib_cnt = len(pool.members or []) if pool else 1

    if not auction:
        lot.status = "in_auction"
        auction = Auction(
            auction_code=generate_code("AUC"),
            lot_id=lot.id,
            farmer_id=lot.farmer_id,
            seller_type=seller_type,
            fpo_id=fpo_id,
            status="OPEN",
            max_buyers=max(3, len(buyer_ids)),
            deadline_at=utc_now() + timedelta(hours=duration_hours),
            is_demo=bool(lot.is_demo),
        )
        db.add(auction)
        db.flush()

    match_info = match_registered_buyers_detailed(db, lot, only_approved=False)
    score_map = {m["buyer_id"]: (m["match_score"], m["match_reasons"]) for m in match_info["recommended_buyers"]}

    created_or_existing: list[Proposal] = []
    for bid_id in dict.fromkeys(buyer_ids):
        buyer = db.get(Buyer, bid_id)
        if not buyer:
            continue
        score, reasons = score_map.get(buyer.id, (0.0, ["Selected directly by seller"]))
        existing_prop = db.scalar(select(Proposal).where(Proposal.lot_id == lot.id, Proposal.buyer_id == buyer.id))
        if existing_prop:
            if not existing_prop.auction_id:
                existing_prop.auction_id = auction.id
            created_or_existing.append(existing_prop)
        else:
            prop = Proposal(
                proposal_code=generate_code("PROP"),
                lot_id=lot.id,
                auction_id=auction.id,
                farmer_id=lot.farmer_id,
                buyer_id=buyer.id,
                seller_type=seller_type,
                fpo_id=fpo_id,
                contributing_farmers_count=contrib_cnt,
                status="sent",
                message=message.strip() or (
                    f"FPO collective proposal ({contrib_cnt} farmers) for {float(lot.quantity_kg):,.0f} kg of {lot.variety_name} ({lot.crop.name_en})."
                    if seller_type == "FPO"
                    else f"Farmer offered {float(lot.quantity_kg):,.0f} kg of {lot.variety_name} ({lot.crop.name_en})."
                ),
                match_score=Decimal(str(score)),
                match_reasons=reasons,
            )
            db.add(prop)
            db.flush()
            created_or_existing.append(prop)
            notify_user(
                db,
                buyer.profile_id,
                title=f"New Farmer Proposal ({prop.proposal_code}): {lot.variety_name}",
                message=f"{float(lot.quantity_kg):,.0f} kg {lot.crop.name_en} in {lot.village}, {lot.district}. Expected ₹{lot.expected_price_per_kg or 'Open'}/kg.",
                category="farmer_proposal",
                entity_type="proposal",
                entity_id=prop.id,
            )

        part = db.scalar(select(AuctionParticipant).where(AuctionParticipant.auction_id == auction.id, AuctionParticipant.buyer_id == buyer.id))
        if not part:
            db.add(AuctionParticipant(
                auction_id=auction.id,
                buyer_id=buyer.id,
                match_score=Decimal(str(score)),
                match_reasons=reasons,
                invitation_status="invited",
                call_status="pending",
            ))

    if created_or_existing and auction.status == "OPEN":
        auction.status = "COLLECTING_BIDS"
    log_audit(db, "proposal.sent", "crop_lot", lot.id, actor, {"buyer_ids": buyer_ids, "auction_id": auction.id})
    db.commit()
    db.refresh(auction)
    for p in created_or_existing:
        db.refresh(p)
    return auction, created_or_existing


@router.post("/proposals", status_code=201)
async def send_crop_proposals(
    payload: SendProposalPayload,
    profile: Profile = Depends(require_roles("farmer", "admin", "fpo_coordinator")),
    db: Session = Depends(get_db),
):
    lot = db.get(CropLot, payload.lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Crop listing not found.")
    if profile.role.name == "farmer":
        from app.api.routes_verification import ensure_farmer_verified_or_403
        ensure_farmer_verified_or_403(profile.farmer, "send crop proposals")
        if profile.farmer and lot.farmer_id != profile.farmer.id:
            raise HTTPException(status_code=403, detail="You can only send proposals for your own crop listings.")

    auction, props = deliver_proposals_to_buyers(
        db,
        lot,
        payload.buyer_ids,
        profile,
        message=payload.message,
        duration_hours=payload.duration_hours,
    )
    if not props:
        raise HTTPException(status_code=404, detail="No valid buyer accounts found for the supplied IDs.")
    serialized = [serialize_proposal(p, db) for p in props]
    for sp in serialized:
        await ws_manager.broadcast_dashboard("proposal.sent", sp)
        await ws_manager.broadcast_auction(auction.id, "proposal.received", sp)
    return {
        "auction_id": auction.id,
        "auction_code": auction.auction_code,
        "sent_count": len(serialized),
        "proposals": serialized,
    }


@router.get("/proposals")
def list_proposals(
    lot_id: str | None = Query(default=None),
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    q = select(Proposal).order_by(desc(Proposal.created_at))
    role = profile.role.name if profile.role else ""
    if role == "farmer" and profile.farmer:
        q = q.where(Proposal.farmer_id == profile.farmer.id)
    elif role == "buyer" and profile.buyer:
        q = q.where(Proposal.buyer_id == profile.buyer.id)
    if lot_id:
        q = q.where(Proposal.lot_id == lot_id)
    rows = db.scalars(q.limit(100)).all()
    return {"proposals": [serialize_proposal(p, db) for p in rows]}


@router.get("/buyers/me/proposals")
def list_my_incoming_proposals(
    seller_type: str | None = Query(default=None),
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    if not profile.buyer:
        raise HTTPException(status_code=404, detail="Buyer profile not found.")
    q = select(Proposal).where(Proposal.buyer_id == profile.buyer.id)
    if seller_type and seller_type.upper() in ("FARMER", "FPO"):
        q = q.where(Proposal.seller_type == seller_type.upper())
    rows = db.scalars(q.order_by(desc(Proposal.created_at))).all()
    return {"proposals": [serialize_proposal(p, db) for p in rows]}


@router.post("/buyers/me/proposals/{proposal_id}/decline")
async def decline_incoming_proposal(
    proposal_id: str,
    payload: DeclineProposalPayload,
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    prop = db.get(Proposal, proposal_id)
    if not prop or not profile.buyer or prop.buyer_id != profile.buyer.id:
        raise HTTPException(status_code=404, detail="Proposal not found.")
    prop.status = "declined"
    prop.responded_at = utc_now()
    if payload.reason:
        prop.message = f"{prop.message}\n[Declined: {payload.reason}]".strip()
    db.commit()
    ser = serialize_proposal(prop, db)
    await ws_manager.broadcast_dashboard("proposal.declined", ser)
    return ser
