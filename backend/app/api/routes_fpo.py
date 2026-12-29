"""FPO Coordinator Collective Selling (Bulk Lot Aggregation) API routes.

Allows an FPO Officer to combine multiple same-crop lots from their assigned farmers
into one bulk CropLot so larger registered buyers can match and bid — with exact
deterministic Decimal share percentages & per-farmer payout splits.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Auction,
    CollectivePool,
    CollectivePoolMember,
    Crop,
    CropContribution,
    CropLot,
    Deal,
    Farmer,
    FPOCoordinator,
    FPOMembership,
    Profile,
)
from app.security.auth import get_current_profile, require_roles
from app.services.auction_engine import generate_code, log_audit, notify_user, rank_auction_bids
from app.services.matching_engine import normalize_crop_canonical
from app.services.ws_manager import ws_manager
from app.utils.domain import convert_to_kg, to_decimal, utc_now

router = APIRouter(prefix="/api/fpo", tags=["FPO Collective Selling"])


class MembershipRequestPayload(BaseModel):
    fpo_id: str
    authorisation_note: str = Field(default="", max_length=400)


class MembershipRespondPayload(BaseModel):
    action: Literal["approve", "reject"]


class CreateContributionPayload(BaseModel):
    fpo_id: str | None = None
    crop_name: str = Field(min_length=2, max_length=100)
    crop_subtype: str = Field(default="any", max_length=40)
    variety_name: str = Field(default="Standard", max_length=100)
    quantity: float = Field(gt=0)
    unit: Literal["kg", "quintal", "tonne"] = "kg"
    authorised_quantity: float | None = Field(default=None, gt=0)
    min_price_per_kg: float | None = Field(default=None, gt=0)
    quality_grade: str = Field(default="Standard", max_length=60)
    harvest_date: date | None = None
    storage_location: str = Field(default="", max_length=200)
    farmer_id: str | None = None
    explicit_authorisation: bool = True


class CreatePoolPayload(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    lot_ids: list[str] = Field(default_factory=list, max_length=50)
    contribution_ids: list[str] = Field(default_factory=list, max_length=50)
    expected_price_per_kg: float | None = Field(default=None, gt=0)
    pickup_location: str | None = Field(default=None, max_length=400)


def _serialize_membership(m: FPOMembership) -> dict[str, Any]:
    return {
        "id": m.id,
        "farmer_id": m.farmer_id,
        "farmer_name": m.farmer.profile.full_name if (m.farmer and m.farmer.profile) else "Farmer",
        "farmer_village": m.farmer.village if m.farmer else "",
        "farmer_district": m.farmer.district if m.farmer else "",
        "fpo_id": m.fpo_id,
        "fpo_name": m.fpo.fpo_name if m.fpo else "",
        "status": m.status,
        "authorisation_note": m.authorisation_note,
        "requested_at": m.requested_at.isoformat() if m.requested_at else None,
        "approved_at": m.approved_at.isoformat() if m.approved_at else None,
    }


def _serialize_contribution(cc: CropContribution) -> dict[str, Any]:
    avail = max(
        Decimal("0.00"),
        Decimal(str(cc.authorised_qty_kg)) - Decimal(str(cc.reserved_qty_kg)) - Decimal(str(cc.sold_qty_kg)),
    )
    return {
        "id": cc.id,
        "contribution_code": cc.contribution_code,
        "farmer_id": cc.farmer_id,
        "farmer_name": cc.farmer.profile.full_name if (cc.farmer and cc.farmer.profile) else "Farmer",
        "farmer_village": cc.farmer.village if cc.farmer else "",
        "fpo_id": cc.fpo_id,
        "fpo_name": cc.fpo.fpo_name if cc.fpo else "",
        "lot_id": cc.lot_id,
        "crop_slug": cc.crop_slug,
        "crop_name": cc.crop_name,
        "crop_subtype": cc.crop_subtype,
        "variety_name": cc.variety_name,
        "quantity_kg": float(cc.quantity_kg),
        "authorised_qty_kg": float(cc.authorised_qty_kg),
        "reserved_qty_kg": float(cc.reserved_qty_kg),
        "sold_qty_kg": float(cc.sold_qty_kg),
        "available_qty_kg": float(avail),
        "min_price_per_kg": float(cc.min_price_per_kg) if cc.min_price_per_kg is not None else None,
        "quality_grade": cc.quality_grade,
        "harvest_date": cc.harvest_date.isoformat() if cc.harvest_date else None,
        "storage_location": cc.storage_location,
        "authorisation_status": cc.authorisation_status,
        "status": cc.status,
        "created_at": cc.created_at.isoformat() if cc.created_at else None,
    }


def compute_collective_inventory(db: Session, fpo_id: str) -> dict[str, Any]:
    """Dynamically aggregate crop-wise & variety-wise authorised inventory for an FPO."""
    contribs = db.scalars(
        select(CropContribution)
        .where(
            CropContribution.fpo_id == fpo_id,
            CropContribution.authorisation_status == "authorised",
        )
        .order_by(desc(CropContribution.created_at))
    ).all()
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    total_auth = Decimal("0.00")
    total_avail = Decimal("0.00")
    total_res = Decimal("0.00")
    total_sold = Decimal("0.00")
    farmer_ids: set[str] = set()
    for cc in contribs:
        key = (cc.crop_slug, cc.variety_name or "Standard")
        auth_q = Decimal(str(cc.authorised_qty_kg))
        res_q = Decimal(str(cc.reserved_qty_kg))
        sold_q = Decimal(str(cc.sold_qty_kg))
        avail_q = max(Decimal("0.00"), auth_q - res_q - sold_q)
        total_auth += auth_q
        total_res += res_q
        total_sold += sold_q
        total_avail += avail_q
        farmer_ids.add(cc.farmer_id)
        if key not in grouped:
            grouped[key] = {
                "crop_slug": cc.crop_slug,
                "crop_name": cc.crop_name,
                "variety_name": cc.variety_name or "Standard",
                "total_authorised_kg": 0.0,
                "available_kg": 0.0,
                "reserved_kg": 0.0,
                "sold_kg": 0.0,
                "contributing_farmers_count": 0,
                "min_acceptable_price_per_kg": None,
                "contributions": [],
            }
        g = grouped[key]
        g["total_authorised_kg"] = round(g["total_authorised_kg"] + float(auth_q), 2)
        g["available_kg"] = round(g["available_kg"] + float(avail_q), 2)
        g["reserved_kg"] = round(g["reserved_kg"] + float(res_q), 2)
        g["sold_kg"] = round(g["sold_kg"] + float(sold_q), 2)
        if cc.min_price_per_kg is not None:
            mp = float(cc.min_price_per_kg)
            if g["min_acceptable_price_per_kg"] is None or mp > g["min_acceptable_price_per_kg"]:
                g["min_acceptable_price_per_kg"] = mp
        g["contributions"].append(_serialize_contribution(cc))
    for g in grouped.values():
        g["contributing_farmers_count"] = len({x["farmer_id"] for x in g["contributions"]})
    return {
        "fpo_id": fpo_id,
        "total_contributions": len(contribs),
        "unique_contributing_farmers": len(farmer_ids),
        "total_authorised_kg": float(total_auth),
        "total_available_kg": float(total_avail),
        "total_reserved_kg": float(total_res),
        "total_sold_kg": float(total_sold),
        "by_crop_variety": list(grouped.values()),
    }


def _create_membership_impl(db: Session, farmer: Farmer, fpo: FPOCoordinator, note: str = "") -> FPOMembership:
    existing = db.scalar(
        select(FPOMembership).where(FPOMembership.farmer_id == farmer.id, FPOMembership.fpo_id == fpo.id)
    )
    if existing:
        return existing
    m = FPOMembership(
        farmer_id=farmer.id,
        fpo_id=fpo.id,
        status="pending",
        authorisation_note=note.strip(),
    )
    db.add(m)
    db.flush()
    notify_user(
        db,
        fpo.profile_id,
        title=f"New Membership Request: {farmer.profile.full_name}",
        message=f"{farmer.profile.full_name} ({farmer.village}, {farmer.district}) requested to join {fpo.fpo_name}.",
        category="fpo_membership",
        entity_type="fpo_membership",
        entity_id=m.id,
    )
    return m


# ---------------- Membership Endpoints ----------------
@router.post("/memberships", status_code=status.HTTP_201_CREATED)
async def request_fpo_membership(
    payload: MembershipRequestPayload,
    profile: Profile = Depends(require_roles("farmer")),
    db: Session = Depends(get_db),
):
    if not profile.farmer:
        raise HTTPException(status_code=404, detail="Farmer profile not found.")
    fpo = db.get(FPOCoordinator, payload.fpo_id)
    if not fpo:
        raise HTTPException(status_code=404, detail="FPO coordinator not found.")
    m = _create_membership_impl(db, profile.farmer, fpo, payload.authorisation_note)
    db.commit()
    db.refresh(m)
    ser = _serialize_membership(m)
    await ws_manager.broadcast_dashboard("fpo.membership.requested", ser)
    return ser


@router.get("/memberships")
def list_fpo_memberships(
    status_filter: str | None = Query(default=None, alias="status"),
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    q = select(FPOMembership).order_by(desc(FPOMembership.requested_at))
    role = profile.role.name if profile.role else ""
    if role == "fpo_coordinator" and profile.coordinator:
        q = q.where(FPOMembership.fpo_id == profile.coordinator.id)
    elif role == "farmer" and profile.farmer:
        q = q.where(FPOMembership.farmer_id == profile.farmer.id)
    if status_filter:
        q = q.where(FPOMembership.status == status_filter)
    return {"memberships": [_serialize_membership(m) for m in db.scalars(q).all()]}


@router.post("/memberships/{membership_id}/respond")
async def respond_fpo_membership(
    membership_id: str,
    payload: MembershipRespondPayload,
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    m = db.get(FPOMembership, membership_id)
    if not m:
        raise HTTPException(status_code=404, detail="Membership request not found.")
    if profile.role.name == "fpo_coordinator" and (not profile.coordinator or m.fpo_id != profile.coordinator.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if payload.action == "approve":
        m.status = "approved"
        m.approved_at = utc_now()
        if m.farmer:
            m.farmer.coordinator_id = m.fpo_id
        evt = "fpo.membership.approved"
    else:
        m.status = "rejected"
        evt = "fpo.membership.rejected"
    notify_user(
        db,
        m.farmer.profile_id,
        title=f"FPO Membership {m.status.title()}",
        message=f"Your request to join {m.fpo.fpo_name} was {m.status}.",
        category="fpo_membership",
        entity_type="fpo_membership",
        entity_id=m.id,
    )
    db.commit()
    db.refresh(m)
    ser = _serialize_membership(m)
    await ws_manager.broadcast_dashboard(evt, ser)
    return ser


# ---------------- Authorised Crop Contributions & Collective Inventory ----------------
def create_contribution_record(
    db: Session,
    farmer: Farmer,
    fpo: FPOCoordinator,
    payload: CreateContributionPayload,
    actor: Profile | None,
) -> CropContribution:
    canon = normalize_crop_canonical(
        crop_name=payload.crop_name,
        variety_name=payload.variety_name,
        subtype_hint=payload.crop_subtype if payload.crop_subtype != "any" else None,
    )
    crop = db.scalar(select(Crop).where(Crop.slug == canon["slug"]))
    if not crop:
        crop = Crop(
            slug=canon["slug"],
            name_en=canon["name_en"],
            name_te=canon["name_te"],
            category="Produce",
            default_unit=payload.unit,
            description=f"Farmer-contributed {canon['name_en']}",
            is_active=True,
        )
        db.add(crop)
        db.flush()

    qty_kg = convert_to_kg(payload.quantity, payload.unit)
    auth_kg = convert_to_kg(payload.authorised_quantity, payload.unit) if payload.authorised_quantity else qty_kg
    if auth_kg > qty_kg:
        raise HTTPException(status_code=422, detail="Authorised quantity cannot exceed available crop quantity.")

    # Auto-create a traceable CropLot linked to both farmer & FPO so collective pooling works directly
    lot = CropLot(
        farmer_id=farmer.id,
        coordinator_id=fpo.id,
        crop_id=crop.id,
        variety_name=payload.variety_name.strip() or canon["name_en"],
        input_quantity=auth_kg,
        input_unit="kg",
        quantity_kg=auth_kg,
        village=farmer.village,
        district=farmer.district,
        pickup_location=payload.storage_location.strip() or f"{farmer.village}, {farmer.district}",
        harvest_date=payload.harvest_date,
        declared_quality=payload.quality_grade,
        crop_subtype=canon["subtype"],
        expected_price_per_kg=to_decimal(payload.min_price_per_kg) if payload.min_price_per_kg else None,
        quality_notes=f"Authorised for FPO marketing under {fpo.fpo_name}",
        status="confirmed",
        is_demo=False,
    )
    db.add(lot)
    db.flush()

    cc = CropContribution(
        contribution_code=generate_code("CONTRIB"),
        farmer_id=farmer.id,
        fpo_id=fpo.id,
        lot_id=lot.id,
        crop_slug=canon["slug"],
        crop_name=canon["name_en"],
        crop_subtype=canon["subtype"],
        variety_name=payload.variety_name.strip() or canon["name_en"],
        quantity_kg=qty_kg,
        authorised_qty_kg=auth_kg,
        min_price_per_kg=to_decimal(payload.min_price_per_kg) if payload.min_price_per_kg else None,
        quality_grade=payload.quality_grade,
        harvest_date=payload.harvest_date,
        storage_location=payload.storage_location.strip() or f"{farmer.village}, {farmer.district}",
        authorisation_status="authorised" if payload.explicit_authorisation else "pending",
        status="available",
    )
    db.add(cc)
    db.flush()
    notify_user(
        db,
        fpo.profile_id,
        title=f"New Crop Contribution ({cc.contribution_code})",
        message=f"{farmer.profile.full_name} authorised {float(auth_kg):,.0f} kg {cc.variety_name} ({cc.crop_name}) for collective selling.",
        category="crop_contribution",
        entity_type="crop_contribution",
        entity_id=cc.id,
    )
    log_audit(db, "fpo.contribution_created", "crop_contribution", cc.id, actor, {"fpo_id": fpo.id, "authorised_kg": float(auth_kg)})
    return cc


@router.post("/contributions", status_code=status.HTTP_201_CREATED)
async def submit_crop_contribution(
    payload: CreateContributionPayload,
    profile: Profile = Depends(require_roles("farmer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    role = profile.role.name if profile.role else ""
    farmer: Farmer | None = None
    fpo: FPOCoordinator | None = None
    if role == "farmer" and profile.farmer:
        from app.api.routes_verification import ensure_farmer_verified_or_403
        ensure_farmer_verified_or_403(profile.farmer, "contribute crops to an FPO collective lot")
        farmer = profile.farmer
        target_fpo_id = payload.fpo_id or farmer.coordinator_id
        fpo = db.get(FPOCoordinator, target_fpo_id) if target_fpo_id else None
    elif role == "fpo_coordinator" and profile.coordinator:
        fpo = profile.coordinator
        if not payload.farmer_id:
            raise HTTPException(status_code=422, detail="farmer_id is required when FPO submits a contribution.")
        farmer = db.get(Farmer, payload.farmer_id)
    elif role == "admin" and payload.farmer_id and payload.fpo_id:
        farmer = db.get(Farmer, payload.farmer_id)
        fpo = db.get(FPOCoordinator, payload.fpo_id)
    if not farmer or not fpo:
        raise HTTPException(status_code=400, detail="Valid linked Farmer and FPO are required.")
    cc = create_contribution_record(db, farmer, fpo, payload, profile)
    db.commit()
    db.refresh(cc)
    ser = _serialize_contribution(cc)
    await ws_manager.broadcast_dashboard("crop_contribution.created", ser)
    await ws_manager.broadcast_dashboard("collective_inventory.updated", {"fpo_id": fpo.id})
    return ser


@router.get("/contributions")
def list_crop_contributions(
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    q = select(CropContribution).order_by(desc(CropContribution.created_at))
    role = profile.role.name if profile.role else ""
    if role == "fpo_coordinator" and profile.coordinator:
        q = q.where(CropContribution.fpo_id == profile.coordinator.id)
    elif role == "farmer" and profile.farmer:
        q = q.where(CropContribution.farmer_id == profile.farmer.id)
    return {"contributions": [_serialize_contribution(c) for c in db.scalars(q).all()]}


@router.get("/inventory")
def get_fpo_inventory(
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    fpo = profile.coordinator
    if not fpo and profile.role.name == "admin":
        fpo = db.scalar(select(FPOCoordinator).limit(1))
    if not fpo:
        raise HTTPException(status_code=400, detail="FPO coordinator profile required.")
    return compute_collective_inventory(db, fpo.id)


@router.get("/auctions")
def list_fpo_auctions_with_bids(
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    """Return FPO's collective auctions with deterministic ranked buyer bids."""
    q = select(Auction).order_by(desc(Auction.created_at))
    if profile.role.name == "fpo_coordinator" and profile.coordinator:
        q = q.join(CropLot).where(CropLot.coordinator_id == profile.coordinator.id)
    rows = db.scalars(q.limit(50)).all()
    out = []
    for a in rows:
        ranks = rank_auction_bids(db, a, viewer_role="farmer")
        out.append({
            "id": a.id,
            "auction_code": a.auction_code,
            "lot_id": a.lot_id,
            "seller_type": getattr(a, "seller_type", "FPO"),
            "status": a.status,
            "crop_name": a.lot.crop.name_en if (a.lot and a.lot.crop) else "Produce",
            "variety_name": a.lot.variety_name if a.lot else "",
            "quantity_kg": float(a.lot.quantity_kg) if a.lot else 0.0,
            "participants_count": len(a.participants or []),
            "bids_count": len(ranks),
            "rankings": ranks,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        })
    return {"auctions": out}


def _serialize_pool(pool: CollectivePool, db: Session) -> dict[str, Any]:
    total = Decimal(str(pool.total_quantity_kg))
    deal = db.scalar(select(Deal).where(Deal.lot_id == pool.bulk_lot_id))
    net_total = Decimal(str(deal.net_amount)) if deal else (
        (total * Decimal(str(pool.expected_price_per_kg))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if pool.expected_price_per_kg is not None
        else None
    )
    members_out = []
    for m in (pool.members or []):
        share = Decimal(str(m.share_pct))
        est_payout = (
            (net_total * share / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if net_total is not None
            else None
        )
        members_out.append({
            "id": m.id,
            "farmer_id": m.farmer_id,
            "farmer_name": m.farmer.profile.full_name if (m.farmer and m.farmer.profile) else "Farmer",
            "village": m.farmer.village if m.farmer else "",
            "source_lot_id": m.source_lot_id,
            "contributed_qty_kg": float(m.contributed_qty_kg),
            "share_pct": float(share),
            "estimated_payout": float(est_payout) if est_payout is not None else None,
        })
    return {
        "id": pool.id,
        "pool_code": pool.pool_code,
        "title": pool.title,
        "crop_name": pool.crop_name,
        "variety_name": pool.variety_name,
        "total_quantity_kg": float(total),
        "expected_price_per_kg": float(pool.expected_price_per_kg) if pool.expected_price_per_kg is not None else None,
        "bulk_lot_id": pool.bulk_lot_id,
        "bulk_lot_status": pool.bulk_lot.status if pool.bulk_lot else "confirmed",
        "status": deal.status if deal else pool.status,
        "deal_token_code": deal.deal_token_code if deal else None,
        "deal_net_amount": float(deal.net_amount) if deal else None,
        "members_count": len(members_out),
        "members": members_out,
        "created_at": pool.created_at.isoformat() if pool.created_at else None,
    }


@router.get("/pools")
def list_collective_pools(
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    q = select(CollectivePool).order_by(desc(CollectivePool.created_at))
    if profile.role.name == "fpo_coordinator" and profile.coordinator:
        q = q.where(CollectivePool.coordinator_id == profile.coordinator.id)
    rows = db.scalars(q).all()
    return {"pools": [_serialize_pool(p, db) for p in rows]}


@router.post("/pools", status_code=status.HTTP_201_CREATED)
async def create_collective_pool(
    payload: CreatePoolPayload,
    profile: Profile = Depends(require_roles("fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    coord = profile.coordinator
    if not coord and profile.role.name == "admin":
        coord = db.scalar(select(FPOCoordinator).limit(1))
    if not coord:
        raise HTTPException(status_code=400, detail="FPO coordinator profile required.")

    # Support pooling directly from CropContribution IDs OR CropLot IDs
    resolved_lot_ids = list(payload.lot_ids or [])
    matched_contribs: list[CropContribution] = []
    for cid in dict.fromkeys(payload.contribution_ids or []):
        cc = db.get(CropContribution, cid)
        if not cc:
            raise HTTPException(status_code=404, detail=f"Contribution {cid} not found.")
        if cc.fpo_id != coord.id and profile.role.name != "admin":
            raise HTTPException(status_code=403, detail="Contribution does not belong to your FPO.")
        if cc.authorisation_status != "authorised":
            raise HTTPException(status_code=409, detail=f"Contribution {cc.contribution_code} is not explicitly authorised by the farmer.")
        if cc.lot_id:
            resolved_lot_ids.append(cc.lot_id)
        matched_contribs.append(cc)

    unique_ids = list(dict.fromkeys(resolved_lot_ids))
    if len(unique_ids) < 2:
        raise HTTPException(status_code=422, detail="Select at least 2 distinct farmer crop lots or authorised contributions to create a collective pool.")

    lots = [db.get(CropLot, lid) for lid in unique_ids]
    if any(l is None for l in lots):
        raise HTTPException(status_code=404, detail="One or more selected crop lots were not found.")

    valid_lots: list[CropLot] = [l for l in lots if l is not None]
    for l in valid_lots:
        if profile.role.name == "fpo_coordinator" and l.coordinator_id != coord.id and (l.farmer and l.farmer.coordinator_id != coord.id):
            raise HTTPException(status_code=403, detail=f"Lot {l.id} does not belong to your FPO's assigned farmers.")
        if l.status in ("sold", "reserved", "pooled"):
            raise HTTPException(status_code=409, detail=f"Lot ({l.variety_name}, {l.quantity_kg} kg) is already {l.status}.")

    crop_ids = {l.crop_id for l in valid_lots}
    if len(crop_ids) != 1:
        raise HTTPException(status_code=422, detail="All selected lots in a collective pool must be the same crop.")

    # Mark linked contributions as pooled & reserved against double-selling
    if matched_contribs:
        for cc in matched_contribs:
            cc.status = "pooled"
            cc.reserved_qty_kg = cc.authorised_qty_kg
    else:
        linked_contribs = db.scalars(
            select(CropContribution).where(CropContribution.lot_id.in_([l.id for l in valid_lots]))
        ).all()
        for cc in linked_contribs:
            if cc.authorisation_status == "authorised" and cc.status == "available":
                cc.status = "pooled"
                cc.reserved_qty_kg = cc.authorised_qty_kg

    first = valid_lots[0]
    total_qty = sum((Decimal(str(l.quantity_kg)) for l in valid_lots), Decimal("0.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if total_qty <= 0:
        raise HTTPException(status_code=422, detail="Total pooled quantity must be positive.")

    # Weighted average expected price if not explicitly supplied
    exp_price: Decimal | None
    if payload.expected_price_per_kg is not None:
        exp_price = to_decimal(payload.expected_price_per_kg)
    else:
        priced = [l for l in valid_lots if l.expected_price_per_kg is not None]
        if priced:
            w_sum = sum((Decimal(str(l.expected_price_per_kg)) * Decimal(str(l.quantity_kg)) for l in priced), Decimal("0"))
            q_sum = sum((Decimal(str(l.quantity_kg)) for l in priced), Decimal("0"))
            exp_price = (w_sum / q_sum).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if q_sum > 0 else None
        else:
            exp_price = None

    # Create real confirmed bulk CropLot so dynamic matching & proposals work unchanged!
    varieties = sorted({l.variety_name for l in valid_lots if l.variety_name})
    variety_label = varieties[0] if len(varieties) == 1 else f"Mixed ({', '.join(varieties[:3])})"
    bulk_lot = CropLot(
        farmer_id=first.farmer_id,
        coordinator_id=coord.id,
        crop_id=first.crop_id,
        variety_name=variety_label,
        input_quantity=total_qty,
        input_unit="kg",
        quantity_kg=total_qty,
        village=first.village,
        district=coord.district or first.district,
        pickup_location=(payload.pickup_location or f"{coord.fpo_name} Collection Center, {coord.district}").strip(),
        declared_quality=first.declared_quality,
        dryness_status=first.dryness_status,
        expected_price_per_kg=exp_price,
        quality_notes=f"FPO Collective Bulk Lot ({coord.fpo_name}) combining {len(valid_lots)} farmer lots.",
        status="confirmed",
        is_demo=False,
    )
    db.add(bulk_lot)
    db.flush()

    pool = CollectivePool(
        pool_code=generate_code("POOL"),
        coordinator_id=coord.id,
        title=payload.title.strip(),
        crop_name=first.crop.name_en if first.crop else "Produce",
        variety_name=variety_label,
        total_quantity_kg=total_qty,
        bulk_lot_id=bulk_lot.id,
        expected_price_per_kg=exp_price,
        status="active",
    )
    db.add(pool)
    db.flush()

    running_pct = Decimal("0.00")
    for idx, src_lot in enumerate(valid_lots):
        qty = Decimal(str(src_lot.quantity_kg))
        if idx == len(valid_lots) - 1:
            share = (Decimal("100.00") - running_pct).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            share = ((qty / total_qty) * Decimal("100.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            running_pct += share
        db.add(CollectivePoolMember(
            pool_id=pool.id,
            farmer_id=src_lot.farmer_id,
            source_lot_id=src_lot.id,
            contributed_qty_kg=qty,
            share_pct=share,
        ))
        src_lot.status = "pooled"
        src_lot.coordinator_id = coord.id
        if src_lot.farmer:
            notify_user(
                db,
                src_lot.farmer.profile_id,
                title=f"Added to FPO Pool {pool.pool_code}",
                message=f"Your {float(qty):,.0f} kg {src_lot.variety_name} is now pooled ({float(share):.1f}% share) in {coord.fpo_name}'s {float(total_qty):,.0f} kg bulk lot.",
                category="fpo_pool",
                entity_type="collective_pool",
                entity_id=pool.id,
            )

    log_audit(db, "fpo.pool_created", "collective_pool", pool.id, profile, {"total_kg": float(total_qty), "members": len(valid_lots)})
    db.commit()
    db.refresh(pool)
    ser = _serialize_pool(pool, db)
    await ws_manager.broadcast_dashboard("fpo.pool_created", ser)
    return ser
