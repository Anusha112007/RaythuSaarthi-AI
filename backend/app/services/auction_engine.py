"""Core business services: Buyer Matching, Auction Engine, Rankings, Audit, Notifications."""

from __future__ import annotations

import secrets
from datetime import timedelta
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import (
    Auction,
    AuctionParticipant,
    AuditLog,
    Bid,
    Buyer,
    CropLot,
    Deal,
    DealRevision,
    Notification,
    Profile,
)
from app.utils.domain import (
    compute_buyer_reliability,
    ensure_utc,
    to_decimal,
    utc_now,
    validate_auction_transition,
)


def log_audit(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: str | None,
    actor: Profile | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role.name if (actor and actor.role) else "system",
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)


def notify_user(
    db: Session,
    profile_id: str,
    title: str,
    message: str,
    category: str = "general",
    entity_type: str | None = None,
    entity_id: str | None = None,
    channel: str = "in_app",
) -> Notification:
    n = Notification(
        profile_id=profile_id,
        title=title,
        message=message,
        category=category,
        related_entity_type=entity_type,
        related_entity_id=entity_id,
        channel=channel,
    )
    db.add(n)
    return n


def generate_code(prefix: str) -> str:
    year = utc_now().year
    token = secrets.token_hex(3).upper()
    return f"{prefix}-{year}-{token}"


def match_buyers_for_lot(
    db: Session,
    lot: CropLot,
    max_buyers: int = 3,
    require_opt_in: bool = True,
) -> list[dict[str, Any]]:
    """Deterministic multi-factor buyer matching algorithm.
    Evaluates: verification_status, call_opt_in, availability, crop/variety preference,
    district/state region, quantity range, and historical reliability score.
    """
    from app.config import settings
    query = select(Buyer).join(Profile, Buyer.profile_id == Profile.id).where(
        Buyer.is_available.is_(True),
    )
    if not settings.include_demo_buyers_in_matching:
        query = query.where(Profile.is_demo.is_(False))
    if settings.require_buyer_verification:
        query = query.where(Buyer.verification_status == "approved")
    if require_opt_in:
        query = query.where(Buyer.call_opt_in.is_(True))

    buyers = db.scalars(query).all()
    crop_name = (lot.crop.name_en if lot.crop else "").strip().lower()
    crop_slug = (lot.crop.slug if lot.crop else "").strip().lower()
    variety = (lot.variety_name or "").strip().lower()
    district = (lot.district or "").strip().lower()
    qty_kg = Decimal(str(lot.quantity_kg))

    candidates: list[dict[str, Any]] = []
    for buyer in buyers:
        # Match against preferences
        best_pref = None
        best_crop_score = 0
        reasons: list[str] = ["Verified & opted-in"]

        for pref in buyer.preferences:
            p_crop = pref.crop_name.strip().lower()
            if p_crop in (crop_name, crop_slug) or crop_slug in p_crop or p_crop in crop_name:
                if Decimal(str(pref.min_qty_kg)) <= qty_kg <= Decimal(str(pref.max_qty_kg)):
                    best_pref = pref
                    best_crop_score = 30
                    reasons.append(f"Buys {pref.crop_name} ({pref.min_qty_kg}–{pref.max_qty_kg} kg)")
                    break
                elif best_pref is None:
                    best_pref = pref
                    best_crop_score = 18

        if best_pref is None:
            continue

        score = float(best_crop_score)

        # Variety bonus
        pref_vars = [v.strip().lower() for v in (best_pref.preferred_varieties or [])]
        if not pref_vars or variety in pref_vars or any(variety in pv or pv in variety for pv in pref_vars):
            score += 10.0
            reasons.append(f"Variety match: {lot.variety_name}")

        # Region match
        pref_dists = [d.strip().lower() for d in (best_pref.preferred_districts or [])]
        if district in pref_dists or buyer.district.strip().lower() == district:
            score += 25.0
            reasons.append(f"Active in {lot.district}")
        elif buyer.state.strip().lower() == (lot.farmer.state.strip().lower() if lot.farmer else "andhra pradesh"):
            score += 12.0
            reasons.append(f"Same state ({buyer.state})")

        # Quantity compatibility
        if Decimal(str(best_pref.min_qty_kg)) <= qty_kg <= Decimal(str(best_pref.max_qty_kg)):
            score += 15.0
            reasons.append("Exact quantity fit")

        # Reliability contribution (up to 20 pts)
        rel = float(buyer.reliability_score or 80)
        score += round((rel / 100.0) * 20.0, 2)
        reasons.append(f"Reliability {rel:.0f}/100")

        candidates.append({
            "buyer": buyer,
            "buyer_id": buyer.id,
            "score": round(min(100.0, score), 2),
            "reasons": reasons,
        })

    # Sort deterministically: highest score, then highest reliability, then business name
    candidates.sort(key=lambda c: (-c["score"], -float(c["buyer"].reliability_score), c["buyer"].business_name))

    # For newly spoken crops (e.g. Mango, Tomato, Onion) where few buyers explicitly pre-configured
    # preferences, top up from remaining verified & opted-in buyers so auctions aren't stranded.
    if len(candidates) < max_buyers:
        picked = {c["buyer_id"] for c in candidates}
        fallback_buyers = [b for b in buyers if b.id not in picked]
        fallback_buyers.sort(key=lambda b: (-float(b.reliability_score), b.business_name))
        for b in fallback_buyers:
            if len(candidates) >= max_buyers:
                break
            candidates.append({
                "buyer": b,
                "buyer_id": b.id,
                "score": round(min(70.0, 40.0 + float(b.reliability_score) * 0.25), 2),
                "reasons": ["Verified & opted-in", f"General produce fallback ({lot.crop.name_en if lot.crop else 'Produce'})"],
            })

    return candidates[:max_buyers]


def invite_matched_buyers(
    db: Session,
    auction: Auction,
    max_buyers: int | None = None,
) -> list[AuctionParticipant]:
    limit = max_buyers or auction.max_buyers
    matches = match_buyers_for_lot(db, auction.lot, max_buyers=limit)
    existing_ids = {p.buyer_id for p in auction.participants}
    created: list[AuctionParticipant] = []

    for m in matches:
        buyer: Buyer = m["buyer"]
        if buyer.id in existing_ids:
            continue
        participant = AuctionParticipant(
            auction_id=auction.id,
            buyer_id=buyer.id,
            match_score=Decimal(str(m["score"])),
            match_reasons=m["reasons"],
            invitation_status="invited",
            call_status="queued",
        )
        db.add(participant)
        created.append(participant)
        notify_user(
            db,
            buyer.profile_id,
            title=f"New Auction Invitation: {auction.lot.variety_name}",
            message=f"{auction.lot.quantity_kg} kg {auction.lot.crop.name_en} in {auction.lot.district}. Auction {auction.auction_code} is open for bids.",
            category="auction_invite",
            entity_type="auction",
            entity_id=auction.id,
        )
    db.flush()
    return created


def expire_stale_bids(db: Session, auction: Auction) -> int:
    now = utc_now()
    count = 0
    for bid in auction.bids:
        exp = ensure_utc(bid.expires_at)
        if bid.status == "active" and exp and exp < now:
            bid.status = "expired"
            count += 1
    if count:
        db.flush()
    return count


def rank_auction_bids(db: Session, auction: Auction, viewer_role: str, viewer_buyer_id: str | None = None) -> list[dict[str, Any]]:
    """Rank genuine active/selected bids strictly by net amount (descending),
    breaking ties by faster payment deadline and higher buyer reliability.
    Enforces strict confidential isolation for competing buyers.
    """
    expire_stale_bids(db, auction)
    eligible = [b for b in auction.bids if b.status in ("active", "selected")]
    eligible.sort(
        key=lambda b: (
            -Decimal(str(b.net_amount)),
            int(b.payment_deadline_hours),
            -Decimal(str(b.buyer.reliability_score if b.buyer else 0)),
            b.created_at,
        )
    )

    ranked: list[dict[str, Any]] = []
    for idx, b in enumerate(eligible, start=1):
        is_own = viewer_buyer_id is not None and b.buyer_id == viewer_buyer_id
        # Confidential isolation: a competing buyer only sees their own full bid details
        if viewer_role == "buyer" and not is_own:
            continue
        buyer = b.buyer
        ranked.append({
            "rank": idx,
            "bid_id": b.id,
            "auction_id": b.auction_id,
            "buyer_id": b.buyer_id,
            "buyer_name": buyer.business_name if buyer else "Verified Buyer",
            "buyer_city": buyer.city if buyer else "",
            "buyer_reliability_score": float(buyer.reliability_score) if buyer else 80.0,
            "buyer_completed_deals": buyer.completed_deals_count if buyer else 0,
            "round_number": b.round_number,
            "offered_price_per_kg": float(to_decimal(b.offered_price_per_kg)),
            "quantity_kg": float(to_decimal(b.quantity_kg)),
            "transport_responsibility": b.transport_responsibility,
            "transport_deduction": float(to_decimal(b.transport_deduction)),
            "other_deductions": float(to_decimal(b.other_deductions)),
            "gross_amount": float(to_decimal(b.gross_amount)),
            "net_amount": float(to_decimal(b.net_amount)),
            "payment_method": b.payment_method,
            "payment_deadline_hours": b.payment_deadline_hours,
            "inspection_conditions": b.inspection_conditions,
            "expires_at": b.expires_at.isoformat(),
            "status": b.status,
            "source_channel": b.source_channel,
            "created_at": b.created_at.isoformat(),
        })
    return ranked


def select_winning_bid_atomic(
    db: Session,
    auction: Auction,
    bid_id: str | None,
    reject_all: bool,
    actor: Profile | None,
    reason: str = "",
) -> Deal | None:
    """Concurrency-safe farmer bid selection using optimistic version check."""
    now = utc_now()
    if auction.status in ("BUYER_SELECTED", "CLOSED", "CANCELLED", "EXPIRED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Auction is already finalized with status {auction.status}.",
        )
    if reject_all:
        validate_auction_transition(auction.status, "NO_VALID_BIDS")
        res = db.execute(
            update(Auction)
            .where(Auction.id == auction.id, Auction.version == auction.version)
            .values(status="NO_VALID_BIDS", closed_at=now, cancel_reason=reason or "Farmer rejected all offers", version=auction.version + 1)
        )
        if res.rowcount != 1:
            raise HTTPException(status_code=409, detail="Concurrent auction update detected. Please retry.")
        for b in auction.bids:
            if b.status == "active":
                b.status = "rejected"
        auction.lot.status = "confirmed"
        log_audit(db, "auction.reject_all", "auction", auction.id, actor, {"reason": reason})
        db.commit()
        db.refresh(auction)
        return None

    if not bid_id:
        raise HTTPException(status_code=422, detail="Either bid_id or reject_all=true is required.")

    expire_stale_bids(db, auction)
    selected_bid = db.scalar(select(Bid).where(Bid.id == bid_id, Bid.auction_id == auction.id))
    if not selected_bid:
        raise HTTPException(status_code=404, detail="Selected bid not found in this auction.")
    if selected_bid.status != "active":
        raise HTTPException(status_code=409, detail=f"Cannot select bid with status '{selected_bid.status}'.")

    # Ensure valid state transition path
    if auction.status in ("OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING"):
        auction.status = "AWAITING_FARMER_SELECTION"
        db.flush()
    validate_auction_transition(auction.status, "BUYER_SELECTED")

    # Atomic optimistic locking update — prevents double selection under concurrent requests
    res = db.execute(
        update(Auction)
        .where(
            Auction.id == auction.id,
            Auction.version == auction.version,
            Auction.selected_bid_id.is_(None),
        )
        .values(
            status="BUYER_SELECTED",
            selected_bid_id=selected_bid.id,
            version=auction.version + 1,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another selection was already processed for this auction.",
        )

    # Mark bids & reserve crop lot to prevent overselling
    for b in auction.bids:
        if b.id == selected_bid.id:
            b.status = "selected"
        elif b.status == "active":
            b.status = "rejected"

    auction.lot.status = "reserved"

    deal = Deal(
        deal_token_code=generate_code("RS"),
        auction_id=auction.id,
        lot_id=auction.lot_id,
        bid_id=selected_bid.id,
        farmer_id=auction.farmer_id,
        buyer_id=selected_bid.buyer_id,
        status="AWAITING_CONFIRMATION",
        agreed_quantity_kg=selected_bid.quantity_kg,
        agreed_price_per_kg=selected_bid.offered_price_per_kg,
        gross_amount=selected_bid.gross_amount,
        transport_deduction=selected_bid.transport_deduction,
        other_deductions=selected_bid.other_deductions,
        net_amount=selected_bid.net_amount,
        payment_method=selected_bid.payment_method,
        payment_deadline_at=now + timedelta(hours=int(selected_bid.payment_deadline_hours)),
        pickup_location=auction.lot.pickup_location,
        inspection_conditions=selected_bid.inspection_conditions,
    )
    db.add(deal)
    db.flush()

    db.add(
        DealRevision(
            deal_id=deal.id,
            previous_status=None,
            new_status="AWAITING_CONFIRMATION",
            previous_terms={},
            new_terms={
                "price_per_kg": float(selected_bid.offered_price_per_kg),
                "quantity_kg": float(selected_bid.quantity_kg),
                "net_amount": float(selected_bid.net_amount),
                "transport_deduction": float(selected_bid.transport_deduction),
            },
            note=reason or "Farmer selected winning bid; awaiting dual confirmation.",
            changed_by=actor.id if actor else None,
        )
    )

    notify_user(
        db,
        selected_bid.buyer.profile_id,
        title=f"Offer Selected — Confirm Terms ({deal.deal_token_code})",
        message=f"Your bid of ₹{selected_bid.offered_price_per_kg}/kg for {auction.lot.quantity_kg} kg {auction.lot.variety_name} was selected. Please confirm final terms.",
        category="deal_update",
        entity_type="deal",
        entity_id=deal.id,
    )
    notify_user(
        db,
        auction.farmer.profile_id,
        title=f"Buyer Selected — Deal {deal.deal_token_code}",
        message=f"Please complete final confirmation with {selected_bid.buyer.business_name} to generate the conditional deal token.",
        category="deal_update",
        entity_type="deal",
        entity_id=deal.id,
    )

    log_audit(
        db,
        "auction.select_bid",
        "auction",
        auction.id,
        actor,
        {"bid_id": selected_bid.id, "deal_id": deal.id, "net_amount": str(selected_bid.net_amount)},
    )
    db.commit()
    db.refresh(deal)
    return deal


def enqueue_farmer_voice_event(
    db: Session,
    auction: Auction,
    event_type: str,
    summary_data: dict[str, Any],
) -> int:
    """Persist an unread real-time event onto the owning farmer's active VoiceSession(s)
    so closing the voice interface never drops buyer bids or auction updates.
    """
    from app.models import VoiceSession
    sessions = db.scalars(
        select(VoiceSession).where(
            VoiceSession.agent_role == "farmer",
            (VoiceSession.active_auction_id == auction.id)
            | (VoiceSession.farmer_id == auction.farmer_id),
        )
    ).all()
    count = 0
    evt_obj = {
        "event_type": event_type,
        "auction_id": auction.id,
        "auction_code": auction.auction_code,
        "ts": utc_now().isoformat(),
        **summary_data,
    }
    for s in sessions:
        cur_payload = dict(s.extracted_payload or {})
        # Strictly isolate to sessions linked to this farmer or this auction
        if s.active_auction_id and s.active_auction_id != auction.id:
            continue
        if not s.active_auction_id:
            s.active_auction_id = auction.id
            cur_payload["auction_id"] = auction.id
            cur_payload["auction_code"] = auction.auction_code
            s.extracted_payload = cur_payload
        events = list(s.unread_events or [])
        events.append(evt_obj)
        s.unread_events = events[-25:]
        s.last_activity_at = utc_now()
        if event_type in ("bid.received", "bid.submitted", "bid.updated"):
            s.workflow_stage = "BIDS_AVAILABLE"
        count += 1
    if count:
        db.flush()
    return count


def refresh_buyer_metrics(db: Session, buyer: Buyer) -> None:
    completed = db.scalar(
        select(func.count(Deal.id)).where(Deal.buyer_id == buyer.id, Deal.status == "COMPLETED")
    ) or 0
    cancelled = db.scalar(
        select(func.count(Deal.id)).where(Deal.buyer_id == buyer.id, Deal.status == "CANCELLED")
    ) or 0
    buyer.completed_deals_count = int(completed)
    buyer.cancelled_deals_count = int(cancelled)
    buyer.reliability_score = compute_buyer_reliability(
        buyer.completed_deals_count,
        buyer.cancelled_deals_count,
        buyer.on_time_payments_count,
        buyer.late_payments_count,
    )
    db.flush()
