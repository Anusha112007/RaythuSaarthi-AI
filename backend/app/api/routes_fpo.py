"""FPO Coordinator Collective Selling (Bulk Lot Aggregation) API routes.

Allows an FPO Officer to combine multiple same-crop lots from their assigned farmers
into one bulk CropLot so larger registered buyers can match and bid — with exact
deterministic Decimal share percentages & per-farmer payout splits.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    CollectivePool,
    CollectivePoolMember,
    CropLot,
    Deal,
    FPOCoordinator,
    Profile,
)
from app.security.auth import require_roles
from app.services.auction_engine import generate_code, log_audit, notify_user
from app.services.ws_manager import ws_manager
from app.utils.domain import to_decimal

router = APIRouter(prefix="/api/fpo", tags=["FPO Collective Selling"])


class CreatePoolPayload(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    lot_ids: list[str] = Field(min_length=2, max_length=50)
    expected_price_per_kg: float | None = Field(default=None, gt=0)
    pickup_location: str | None = Field(default=None, max_length=400)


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

    unique_ids = list(dict.fromkeys(payload.lot_ids))
    if len(unique_ids) < 2:
        raise HTTPException(status_code=422, detail="Select at least 2 distinct farmer crop lots to create a collective pool.")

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
