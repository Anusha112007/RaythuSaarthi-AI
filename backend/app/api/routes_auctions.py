"""Auction engine, bidding, ranking, selection, deals, deal tokens, inspections & payments."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.integrations.telephony import get_telephony_provider
from app.models import (
    Auction,
    AuctionParticipant,
    Bid,
    BidRevision,
    CropLot,
    Deal,
    DealRevision,
    Inspection,
    PaymentRecord,
    Profile,
    Rating,
)
from app.schemas import (
    AuctionAdvance,
    AuctionCancel,
    AuctionCreate,
    BidCreate,
    BidUpdate,
    DealConfirmRequest,
    FarmerSelectBid,
    InspectionCreate,
    PaymentCreate,
    PickupScheduleRequest,
    RatingCreate,
    RenegotiationApproval,
)
from app.security.auth import get_current_profile, require_roles
from app.services.auction_engine import (
    enqueue_farmer_voice_event,
    expire_stale_bids,
    generate_code,
    invite_matched_buyers,
    log_audit,
    notify_user,
    rank_auction_bids,
    refresh_buyer_metrics,
    select_winning_bid_atomic,
)
from app.services.deal_token import build_deal_token_payload, generate_deal_token_pdf
from app.services.ws_manager import ws_manager
from app.utils.domain import (
    calculate_bid_totals,
    ensure_utc,
    utc_now,
    validate_auction_transition,
    validate_deal_transition,
)
from app.api.serializers import serialize_auction, serialize_bid, serialize_deal

router = APIRouter(prefix="/api", tags=["Auctions & Deals"])


# ---------------- Auctions ----------------
@router.get("/auctions")
def list_auctions(
    status_filter: str | None = Query(default=None, alias="status"),
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    role = profile.role.name
    q = select(Auction)
    if role == "farmer" and profile.farmer:
        q = q.where(Auction.farmer_id == profile.farmer.id)
    elif role == "buyer":
        if not profile.buyer or (settings.require_buyer_verification and (profile.buyer.verification_status or "").upper() != "VERIFIED"):
            return []
        from app.models import Proposal
        bid_id_buyer = profile.buyer.id
        part_ids = select(AuctionParticipant.auction_id).where(AuctionParticipant.buyer_id == bid_id_buyer)
        prop_ids = select(Proposal.auction_id).where(Proposal.buyer_id == bid_id_buyer, Proposal.auction_id.is_not(None))
        bid_auc_ids = select(Bid.auction_id).where(Bid.buyer_id == bid_id_buyer)
        deal_auc_ids = select(Deal.auction_id).where(Deal.buyer_id == bid_id_buyer)
        q = q.where(
            Auction.id.in_(part_ids)
            | Auction.id.in_(prop_ids)
            | Auction.id.in_(bid_auc_ids)
            | Auction.id.in_(deal_auc_ids)
        )
    elif role == "fpo_coordinator" and profile.coordinator:
        q = q.join(CropLot).where(CropLot.coordinator_id == profile.coordinator.id)
    if status_filter:
        q = q.where(Auction.status == status_filter)
    rows = db.scalars(q.order_by(Auction.created_at.desc())).all()
    return [serialize_auction(a, include_farmer_contact=(role == "admin")) for a in rows]


@router.post("/auctions", status_code=status.HTTP_201_CREATED)
async def create_auction(
    payload: AuctionCreate,
    profile: Profile = Depends(require_roles("farmer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    lot = db.get(CropLot, payload.lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Crop lot not found.")
    if profile.role.name == "farmer" and (not profile.farmer or lot.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Cannot start an auction for another farmer's lot.")
    if lot.status in ("in_auction", "reserved", "sold", "cancelled"):
        raise HTTPException(status_code=409, detail=f"Lot cannot start auction while status is '{lot.status}'.")

    existing_active = db.scalar(
        select(Auction).where(
            Auction.lot_id == lot.id,
            Auction.status.in_(["OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"]),
        )
    )
    if existing_active:
        raise HTTPException(status_code=409, detail="An active auction already exists for this lot.")

    now = utc_now()
    lot.status = "in_auction"
    auction = Auction(
        auction_code=generate_code("AUC"),
        lot_id=lot.id,
        farmer_id=lot.farmer_id,
        status="OPEN",
        auction_round=1,
        max_buyers=payload.max_buyers or settings.auction_max_buyers,
        deadline_at=now + timedelta(hours=payload.duration_hours),
    )
    db.add(auction)
    db.flush()

    invited = []
    if payload.auto_match:
        invited = invite_matched_buyers(db, auction, max_buyers=auction.max_buyers)
        if invited:
            auction.status = "COLLECTING_BIDS"
        else:
            notify_user(
                db,
                lot.farmer.profile_id,
                title="No Eligible Buyers Found Yet",
                message="No verified, opted-in buyers matched your crop criteria right now. You can retry matching or schedule another auction.",
                category="auction_update",
                entity_type="auction",
                entity_id=auction.id,
            )

    log_audit(db, "auction.create", "auction", auction.id, profile, {"matched_buyers": len(invited)})
    db.commit()
    db.refresh(auction)

    out = serialize_auction(auction, include_farmer_contact=(profile.role.name == "admin"))
    await ws_manager.broadcast_auction(auction.id, "auction_created", out)
    return out


@router.get("/auctions/{auction_id}")
def get_auction(auction_id: str, profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    role = profile.role.name
    if role == "farmer" and (not profile.farmer or auction.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if role == "buyer" and (not profile.buyer or (settings.require_buyer_verification and (profile.buyer.verification_status or "").upper() != "VERIFIED")):
        raise HTTPException(status_code=403, detail="Only verified buyers can view auction details.")

    expire_stale_bids(db, auction)
    data = serialize_auction(auction, include_farmer_contact=(role == "admin"))
    data["rankings"] = rank_auction_bids(
        db,
        auction,
        viewer_role=role,
        viewer_buyer_id=profile.buyer.id if profile.buyer else None,
    )
    if role == "buyer":
        # Hide competing buyers' identities
        data["participants"] = [p for p in data["participants"] if profile.buyer and p["buyer_id"] == profile.buyer.id]
    return data


@router.post("/auctions/{auction_id}/match")
async def match_buyers_endpoint(
    auction_id: str,
    profile: Profile = Depends(require_roles("farmer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    if profile.role.name == "farmer":
        from app.api.routes_verification import ensure_farmer_verified_or_403
        ensure_farmer_verified_or_403(profile.farmer, "match buyers and invite bids")
    if profile.role.name == "farmer" and (not profile.farmer or auction.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    invited = invite_matched_buyers(db, auction)
    if invited and auction.status == "OPEN":
        auction.status = "COLLECTING_BIDS"
    db.commit()
    db.refresh(auction)
    out = serialize_auction(auction)
    await ws_manager.broadcast_auction(auction.id, "buyers_matched", {"count": len(invited), "status": auction.status})
    return {"newly_invited": len(invited), "auction": out}


@router.post("/auctions/{auction_id}/advance")
async def advance_auction(
    auction_id: str,
    payload: AuctionAdvance,
    profile: Profile = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
):
    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    if profile.role.name == "farmer" and (not profile.farmer or auction.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    validate_auction_transition(auction.status, payload.target_status)
    old = auction.status
    auction.status = payload.target_status
    if payload.target_status == "COUNTER_BIDDING":
        auction.auction_round += 1
    if payload.target_status in ("CLOSED", "EXPIRED", "CANCELLED", "NO_VALID_BIDS"):
        auction.closed_at = utc_now()
    log_audit(db, "auction.advance", "auction", auction.id, profile, {"from": old, "to": payload.target_status, "reason": payload.reason})
    db.commit()
    db.refresh(auction)
    await ws_manager.broadcast_auction(auction.id, "auction_status_changed", {"status": auction.status, "round": auction.auction_round})
    return serialize_auction(auction)


@router.post("/auctions/{auction_id}/cancel")
async def cancel_auction(
    auction_id: str,
    payload: AuctionCancel,
    profile: Profile = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
):
    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    if profile.role.name == "farmer" and (not profile.farmer or auction.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    validate_auction_transition(auction.status, "CANCELLED")
    auction.status = "CANCELLED"
    auction.cancel_reason = payload.reason
    auction.closed_at = utc_now()
    if auction.lot.status == "in_auction":
        auction.lot.status = "confirmed"
    log_audit(db, "auction.cancel", "auction", auction.id, profile, {"reason": payload.reason})
    db.commit()
    await ws_manager.broadcast_auction(auction.id, "auction_cancelled", {"reason": payload.reason})
    return serialize_auction(auction)


# ---------------- Bidding ----------------
@router.post("/auctions/{auction_id}/bids", status_code=status.HTTP_201_CREATED)
async def submit_bid(
    auction_id: str,
    payload: BidCreate,
    x_idempotency_key: str | None = Header(default=None),
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    buyer = profile.buyer
    if not buyer or (settings.require_buyer_verification and (buyer.verification_status or "").upper() != "VERIFIED"):
        raise HTTPException(status_code=403, detail="Only verified buyers can submit bids.")

    idem_key = payload.idempotency_key or x_idempotency_key
    if idem_key:
        existing_idem = db.scalar(select(Bid).where(Bid.idempotency_key == idem_key))
        if existing_idem:
            return serialize_bid(existing_idem)

    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")

    from app.api.routes_verification import ensure_buyer_verified_or_403
    ensure_buyer_verified_or_403(buyer, "submit bids")

    now = utc_now()
    if auction.status not in ("OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"):
        raise HTTPException(status_code=409, detail=f"Auction is not accepting bids (status: {auction.status}).")
    deadline = ensure_utc(auction.deadline_at)
    if deadline and deadline < now:
        auction.status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=409, detail="Auction deadline has passed.")

    lot_qty = Decimal(str(auction.lot.quantity_kg))
    bid_qty = payload.quantity_kg if payload.quantity_kg is not None else lot_qty
    if not auction.allow_partial_lots and bid_qty != lot_qty:
        raise HTTPException(
            status_code=422,
            detail=f"Full-lot bids required for this auction ({lot_qty:,.2f} kg).",
        )

    # Prevent duplicate active bid by same buyer in same round
    dup = db.scalar(
        select(Bid).where(
            Bid.auction_id == auction.id,
            Bid.buyer_id == buyer.id,
            Bid.round_number == auction.auction_round,
            Bid.status == "active",
        )
    )
    if dup:
        raise HTTPException(
            status_code=409,
            detail="You already have an active bid in this round. Please update your existing bid instead.",
        )

    gross, net = calculate_bid_totals(
        payload.offered_price_per_kg,
        bid_qty,
        payload.transport_deduction,
        payload.other_deductions,
    )

    bid = Bid(
        auction_id=auction.id,
        buyer_id=buyer.id,
        round_number=auction.auction_round,
        offered_price_per_kg=payload.offered_price_per_kg,
        quantity_kg=bid_qty,
        transport_responsibility=payload.transport_responsibility,
        transport_deduction=payload.transport_deduction,
        other_deductions=payload.other_deductions,
        gross_amount=gross,
        net_amount=net,
        payment_method=payload.payment_method,
        payment_deadline_hours=payload.payment_deadline_hours,
        inspection_conditions=payload.inspection_conditions,
        expires_at=now + timedelta(hours=payload.offer_expiry_hours),
        status="active",
        source_channel=payload.source_channel,
        idempotency_key=idem_key,
    )
    db.add(bid)

    participant = db.scalar(
        select(AuctionParticipant).where(AuctionParticipant.auction_id == auction.id, AuctionParticipant.buyer_id == buyer.id)
    )
    if participant:
        participant.invitation_status = "bid_submitted"
    else:
        db.add(AuctionParticipant(
            auction_id=auction.id,
            buyer_id=buyer.id,
            match_score=Decimal("80.0"),
            match_reasons=["Direct verified buyer bid"],
            invitation_status="bid_submitted",
            call_status="web",
        ))

    if auction.status == "OPEN":
        auction.status = "COLLECTING_BIDS"

    # Keep cross-account Proposal status synchronized when buyer submits a bid
    from app.models import Proposal
    linked_prop = db.scalar(
        select(Proposal).where(Proposal.lot_id == auction.lot_id, Proposal.buyer_id == buyer.id)
    )
    if linked_prop:
        linked_prop.status = "bid_submitted"
        linked_prop.responded_at = now
        if not linked_prop.auction_id:
            linked_prop.auction_id = auction.id

    notify_user(
        db,
        auction.farmer.profile_id,
        title=f"New Bid Received: ₹{bid.offered_price_per_kg}/kg",
        message=f"{buyer.business_name} offered ₹{net:,.0f} net (after ₹{bid.transport_deduction + bid.other_deductions:,.0f} deductions).",
        category="bid_received",
        entity_type="auction",
        entity_id=auction.id,
    )
    active_count = sum(1 for b in auction.bids if b.status == "active")
    enqueue_farmer_voice_event(
        db,
        auction,
        "bid.received",
        {
            "bid_id": bid.id,
            "buyer_name": buyer.business_name,
            "offered_price_per_kg": float(bid.offered_price_per_kg),
            "transport_deduction": float(bid.transport_deduction),
            "net_amount": float(net),
            "payment_deadline_hours": bid.payment_deadline_hours,
            "bids_count": active_count,
        },
    )
    log_audit(db, "bid.create", "bid", bid.id, profile, {"auction_id": auction.id, "net_amount": str(net)})
    db.commit()
    db.refresh(bid)

    out = serialize_bid(bid)
    await ws_manager.broadcast_auction(
        auction.id,
        "bid_submitted",
        {
            "auction_id": auction.id,
            "auction_code": auction.auction_code,
            "farmer_id": auction.farmer_id,
            "bid_id": bid.id,
            "buyer_name": buyer.business_name,
            "offered_price_per_kg": float(bid.offered_price_per_kg),
            "transport_deduction": float(bid.transport_deduction),
            "net_amount": float(net),
            "payment_deadline_hours": bid.payment_deadline_hours,
            "bid_count": active_count,
        },
    )
    return out


@router.put("/auctions/{auction_id}/bids/{bid_id}")
async def update_bid(
    auction_id: str,
    bid_id: str,
    payload: BidUpdate,
    profile: Profile = Depends(require_roles("buyer")),
    db: Session = Depends(get_db),
):
    bid = db.get(Bid, bid_id)
    if not bid or bid.auction_id != auction_id:
        raise HTTPException(status_code=404, detail="Bid not found.")
    if not profile.buyer or bid.buyer_id != profile.buyer.id:
        raise HTTPException(status_code=403, detail="Unauthorized to modify another buyer's bid.")
    from app.api.routes_verification import ensure_buyer_verified_or_403
    ensure_buyer_verified_or_403(profile.buyer, "update bids")
    if bid.status != "active":
        raise HTTPException(status_code=409, detail=f"Only active bids can be updated (current: {bid.status}).")
    if bid.auction.status not in ("OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"):
        raise HTTPException(status_code=409, detail="Auction is no longer accepting bid updates.")

    prev_price = bid.offered_price_per_kg
    prev_net = bid.net_amount
    gross, net = calculate_bid_totals(
        payload.offered_price_per_kg,
        bid.quantity_kg,
        payload.transport_deduction,
        payload.other_deductions,
    )
    bid.offered_price_per_kg = payload.offered_price_per_kg
    bid.transport_deduction = payload.transport_deduction
    bid.other_deductions = payload.other_deductions
    bid.gross_amount = gross
    bid.net_amount = net
    if payload.payment_method:
        bid.payment_method = payload.payment_method
    if payload.payment_deadline_hours:
        bid.payment_deadline_hours = payload.payment_deadline_hours
    if payload.inspection_conditions:
        bid.inspection_conditions = payload.inspection_conditions

    db.add(BidRevision(
        bid_id=bid.id,
        previous_price_per_kg=prev_price,
        new_price_per_kg=payload.offered_price_per_kg,
        previous_net_amount=prev_net,
        new_net_amount=net,
        reason=payload.reason,
        changed_by=profile.id,
    ))
    enqueue_farmer_voice_event(
        db,
        bid.auction,
        "bid.updated",
        {
            "bid_id": bid.id,
            "buyer_name": profile.buyer.business_name,
            "offered_price_per_kg": float(bid.offered_price_per_kg),
            "net_amount": float(net),
        },
    )
    log_audit(db, "bid.revise", "bid", bid.id, profile, {"old_net": str(prev_net), "new_net": str(net)})
    db.commit()
    db.refresh(bid)
    await ws_manager.broadcast_auction(
        auction_id,
        "bid_updated",
        {
            "auction_id": auction_id,
            "auction_code": bid.auction.auction_code,
            "farmer_id": bid.auction.farmer_id,
            "bid_id": bid.id,
            "buyer_name": profile.buyer.business_name,
            "offered_price_per_kg": float(bid.offered_price_per_kg),
            "net_amount": float(net),
        },
    )
    return serialize_bid(bid)


@router.get("/buyers/me/bids")
def list_my_bids(profile: Profile = Depends(require_roles("buyer")), db: Session = Depends(get_db)):
    if not profile.buyer:
        return []
    rows = db.scalars(
        select(Bid).where(Bid.buyer_id == profile.buyer.id).order_by(Bid.updated_at.desc())
    ).all()
    return [
        {
            **serialize_bid(b),
            "auction_code": b.auction.auction_code if b.auction else "",
            "auction_status": b.auction.status if b.auction else "",
            "crop_name": b.auction.lot.crop.name_en if b.auction and b.auction.lot and b.auction.lot.crop else "",
            "variety_name": b.auction.lot.variety_name if b.auction and b.auction.lot else "",
        }
        for b in rows
    ]


@router.get("/auctions/{auction_id}/rankings")
def get_rankings(auction_id: str, profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    role = profile.role.name
    if role == "farmer" and (not profile.farmer or auction.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    return rank_auction_bids(db, auction, role, profile.buyer.id if profile.buyer else None)


@router.post("/auctions/{auction_id}/select")
async def select_bid(
    auction_id: str,
    payload: FarmerSelectBid,
    profile: Profile = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
):
    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    if profile.role.name == "farmer":
        from app.api.routes_verification import ensure_farmer_verified_or_403
        ensure_farmer_verified_or_403(profile.farmer, "select a winning bid and create a deal")
    if profile.role.name == "farmer" and (not profile.farmer or auction.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Only the owning farmer can select a winning bid.")
    deal = select_winning_bid_atomic(
        db,
        auction,
        bid_id=payload.bid_id,
        reject_all=payload.reject_all,
        actor=profile,
        reason=payload.reason,
    )
    await ws_manager.broadcast_auction(
        auction.id,
        "farmer_selection_made",
        {"status": auction.status, "deal_id": deal.id if deal else None, "deal_token_code": deal.deal_token_code if deal else None},
    )
    if deal is None:
        return {"status": "NO_VALID_BIDS", "deal": None}
    return {"status": "BUYER_SELECTED", "deal": serialize_deal(deal, include_contacts=False)}


# ---------------- Deals, Tokens, Inspection, Payment ----------------
@router.get("/deals")
def list_deals(profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    role = profile.role.name
    q = select(Deal)
    if role == "farmer" and profile.farmer:
        q = q.where(Deal.farmer_id == profile.farmer.id)
    elif role == "buyer" and profile.buyer:
        q = q.where(Deal.buyer_id == profile.buyer.id)
    elif role == "fpo_coordinator" and profile.coordinator:
        q = q.join(CropLot).where(CropLot.coordinator_id == profile.coordinator.id)
    rows = db.scalars(q.order_by(Deal.created_at.desc())).all()
    from app.models import CollectivePool
    out = []
    for d in rows:
        item = serialize_deal(d, include_contacts=(role == "admin"))
        is_fpo = bool(db.scalar(select(CollectivePool.id).where(CollectivePool.bulk_lot_id == d.lot_id)))
        item["seller_type"] = "FPO" if is_fpo else "FARMER"
        out.append(item)
    return out


@router.get("/deals/verify/{token_code}")
def verify_deal_token_public(token_code: str, db: Session = Depends(get_db)):
    """Privacy-preserving verification endpoint for QR scans (never exposes raw phone numbers)."""
    deal = db.scalar(select(Deal).where(Deal.deal_token_code == token_code.strip().upper()))
    if not deal:
        raise HTTPException(status_code=404, detail="Deal token not found.")
    return build_deal_token_payload(deal)


@router.get("/deals/{deal_id}")
def get_deal(deal_id: str, profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    role = profile.role.name
    if role == "farmer" and (not profile.farmer or deal.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if role == "buyer" and (not profile.buyer or deal.buyer_id != profile.buyer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    return serialize_deal(deal, include_contacts=(role == "admin"))


@router.post("/deals/{deal_id}/confirm")
async def confirm_deal(
    deal_id: str,
    payload: DealConfirmRequest,
    profile: Profile = Depends(require_roles("farmer", "buyer", "admin")),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    role = profile.role.name
    party = payload.party or (role if role in ("farmer", "buyer") else None)
    if role == "farmer":
        if not profile.farmer or deal.farmer_id != profile.farmer.id:
            raise HTTPException(status_code=403, detail="Access denied.")
        party = "farmer"
    elif role == "buyer":
        if not profile.buyer or deal.buyer_id != profile.buyer.id:
            raise HTTPException(status_code=403, detail="Access denied.")
        party = "buyer"
    elif not party:
        raise HTTPException(status_code=422, detail="Admin must specify party='farmer' or 'buyer'.")

    if deal.status != "AWAITING_CONFIRMATION":
        raise HTTPException(status_code=409, detail=f"Deal is already past initial confirmation ({deal.status}).")
    if not payload.acknowledged_inspection_condition:
        raise HTTPException(status_code=422, detail="You must acknowledge that the deal is conditional on physical inspection.")

    now = utc_now()
    if party == "farmer":
        deal.farmer_confirmed_at = now
    else:
        deal.buyer_confirmed_at = now

    sms_result = None
    if deal.farmer_confirmed_at and deal.buyer_confirmed_at:
        validate_deal_transition(deal.status, "CONDITIONALLY_CONFIRMED")
        deal.status = "CONDITIONALLY_CONFIRMED"
        auction = db.get(Auction, deal.auction_id)
        if auction and auction.status == "BUYER_SELECTED":
            auction.status = "CLOSED"
            auction.closed_at = now
        db.add(DealRevision(
            deal_id=deal.id,
            previous_status="AWAITING_CONFIRMATION",
            new_status="CONDITIONALLY_CONFIRMED",
            note="Both farmer and buyer independently confirmed terms. Conditional deal token issued.",
            changed_by=profile.id,
        ))
        tel = get_telephony_provider()
        sms_result = await tel.send_sms(
            deal.farmer.profile.phone,
            f"RythuSaarathi Token {deal.deal_token_code}: INR {deal.net_amount:,.0f} net confirmed subject to physical inspection.",
        )
        notify_user(db, deal.farmer.profile_id, f"Deal Token Ready: {deal.deal_token_code}", "Both parties confirmed. Download your conditional deal token.", "deal_token", "deal", deal.id)
        notify_user(db, deal.buyer.profile_id, f"Deal Token Ready: {deal.deal_token_code}", "Conditional deal confirmed. Proceed to physical quality inspection.", "deal_token", "deal", deal.id)

    log_audit(db, f"deal.confirm_{party}", "deal", deal.id, profile, {"status": deal.status})
    db.commit()
    db.refresh(deal)
    await ws_manager.broadcast_dashboard("deal_updated", {"deal_id": deal.id, "status": deal.status, "token_code": deal.deal_token_code})
    res = serialize_deal(deal)
    if sms_result:
        res["sms_notification"] = sms_result
    return res


@router.get("/deals/{deal_id}/token")
def get_deal_token(deal_id: str, profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    role = profile.role.name
    if role == "farmer" and (not profile.farmer or deal.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if role == "buyer" and (not profile.buyer or deal.buyer_id != profile.buyer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    return build_deal_token_payload(deal)


@router.get("/deals/{deal_id}/token.pdf")
def download_deal_token_pdf(deal_id: str, profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    role = profile.role.name
    if role == "farmer" and (not profile.farmer or deal.farmer_id != profile.farmer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if role == "buyer" and (not profile.buyer or deal.buyer_id != profile.buyer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    pdf_bytes = generate_deal_token_pdf(deal)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{deal.deal_token_code}.pdf"'},
    )


@router.post("/deals/{deal_id}/inspection", status_code=status.HTTP_201_CREATED)
async def record_inspection(
    deal_id: str,
    payload: InspectionCreate,
    profile: Profile = Depends(require_roles("buyer", "fpo_coordinator", "admin")),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    if profile.role.name == "buyer" and (not profile.buyer or deal.buyer_id != profile.buyer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if deal.status not in ("CONDITIONALLY_CONFIRMED", "INSPECTION_PENDING", "RENEGOTIATION_REQUIRED"):
        raise HTTPException(status_code=409, detail=f"Inspection not permitted in status '{deal.status}'.")

    prev_status = deal.status
    ins = Inspection(
        deal_id=deal.id,
        inspector_id=profile.id,
        result=payload.result,
        measured_moisture_pct=payload.measured_moisture_pct,
        dryness_rating=payload.dryness_rating,
        visible_defects=payload.visible_defects,
        storage_verified=payload.storage_verified,
        revised_quantity_kg=payload.revised_quantity_kg,
        revised_price_per_kg=payload.revised_price_per_kg,
        notes=payload.notes,
    )
    db.add(ins)

    if payload.result == "accepted":
        deal.status = "PRODUCE_ACCEPTED"
    elif payload.result == "renegotiate":
        deal.status = "RENEGOTIATION_REQUIRED"
        deal.renegotiation_farmer_approved = False
        deal.renegotiation_buyer_approved = False
        deal.proposed_revised_price = payload.revised_price_per_kg or deal.agreed_price_per_kg
        deal.proposed_revised_qty = payload.revised_quantity_kg or deal.agreed_quantity_kg
    else:
        deal.status = "DISPUTED"

    db.add(DealRevision(
        deal_id=deal.id,
        previous_status=prev_status,
        new_status=deal.status,
        note=f"Inspection recorded ({payload.result}): {payload.notes}",
        changed_by=profile.id,
    ))
    log_audit(db, "deal.inspection", "deal", deal.id, profile, {"result": payload.result})
    db.commit()
    db.refresh(deal)
    await ws_manager.broadcast_dashboard("deal_updated", {"deal_id": deal.id, "status": deal.status})
    return serialize_deal(deal)


@router.post("/deals/{deal_id}/renegotiation/approve")
def approve_renegotiation(
    deal_id: str,
    payload: RenegotiationApproval,
    profile: Profile = Depends(require_roles("farmer", "buyer", "admin")),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)
    if not deal or deal.status != "RENEGOTIATION_REQUIRED":
        raise HTTPException(status_code=409, detail="Deal is not in renegotiation state.")
    role = profile.role.name
    if not payload.approve:
        deal.status = "DISPUTED"
        db.add(DealRevision(deal_id=deal.id, previous_status="RENEGOTIATION_REQUIRED", new_status="DISPUTED", note=payload.note or "Revised terms rejected", changed_by=profile.id))
        db.commit()
        return serialize_deal(deal)

    if role == "farmer" and profile.farmer and deal.farmer_id == profile.farmer.id:
        deal.renegotiation_farmer_approved = True
    elif role == "buyer" and profile.buyer and deal.buyer_id == profile.buyer.id:
        deal.renegotiation_buyer_approved = True
    elif role != "admin":
        raise HTTPException(status_code=403, detail="Access denied.")

    if deal.renegotiation_farmer_approved and deal.renegotiation_buyer_approved:
        new_p = deal.proposed_revised_price or deal.agreed_price_per_kg
        new_q = deal.proposed_revised_qty or deal.agreed_quantity_kg
        gross, net = calculate_bid_totals(new_p, new_q, deal.transport_deduction, deal.other_deductions)
        deal.agreed_price_per_kg = new_p
        deal.agreed_quantity_kg = new_q
        deal.gross_amount = gross
        deal.net_amount = net
        deal.status = "PRODUCE_ACCEPTED"
        db.add(DealRevision(deal_id=deal.id, previous_status="RENEGOTIATION_REQUIRED", new_status="PRODUCE_ACCEPTED", note="Both parties approved revised terms", changed_by=profile.id))
    db.commit()
    db.refresh(deal)
    return serialize_deal(deal)


@router.post("/deals/{deal_id}/pickup")
def schedule_pickup(
    deal_id: str,
    payload: PickupScheduleRequest,
    profile: Profile = Depends(require_roles("buyer", "farmer", "admin")),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    validate_deal_transition(deal.status, "PICKUP_SCHEDULED")
    prev = deal.status
    deal.status = "PICKUP_SCHEDULED"
    deal.pickup_scheduled_at = payload.pickup_scheduled_at
    if payload.pickup_location:
        deal.pickup_location = payload.pickup_location
    db.add(DealRevision(deal_id=deal.id, previous_status=prev, new_status="PICKUP_SCHEDULED", note=payload.note or "Pickup scheduled", changed_by=profile.id))
    db.commit()
    db.refresh(deal)
    return serialize_deal(deal)


@router.post("/deals/{deal_id}/payments", status_code=status.HTTP_201_CREATED)
async def record_payment(
    deal_id: str,
    payload: PaymentCreate,
    profile: Profile = Depends(require_roles("buyer", "farmer", "admin")),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    if profile.role.name == "buyer" and (not profile.buyer or deal.buyer_id != profile.buyer.id):
        raise HTTPException(status_code=403, detail="Access denied.")
    if deal.status not in ("PRODUCE_ACCEPTED", "PICKUP_SCHEDULED", "PAYMENT_PENDING", "PAYMENT_CONFIRMED"):
        raise HTTPException(status_code=409, detail=f"Cannot record payment while deal status is '{deal.status}'.")

    now = utc_now()
    pay = PaymentRecord(
        deal_id=deal.id,
        recorded_by=profile.id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        reference_id=payload.reference_id,
        status=payload.status,
        evidence_note=payload.evidence_note,
        paid_at=now if payload.status == "confirmed" else None,
    )
    db.add(pay)

    prev = deal.status
    if payload.status == "confirmed":
        if not payload.reference_id:
            raise HTTPException(status_code=422, detail="Payment reference ID is required to confirm payment.")
        deal.status = "COMPLETED"
        deal.lot.status = "sold"
        deadline = ensure_utc(deal.payment_deadline_at)
        if deadline and now <= deadline:
            deal.buyer.on_time_payments_count += 1
        else:
            deal.buyer.late_payments_count += 1
        refresh_buyer_metrics(db, deal.buyer)
        db.add(DealRevision(deal_id=deal.id, previous_status=prev, new_status="COMPLETED", note=f"Payment confirmed (Ref: {payload.reference_id}). Deal completed.", changed_by=profile.id))
        notify_user(db, deal.farmer.profile_id, f"Payment Confirmed ({deal.deal_token_code})", f"₹{payload.amount:,.0f} confirmed via {payload.payment_method} (Ref: {payload.reference_id}).", "payment", "deal", deal.id)
    elif payload.status in ("pending", "delayed"):
        deal.status = "PAYMENT_PENDING"

    log_audit(db, "deal.payment", "deal", deal.id, profile, {"status": payload.status, "amount": str(payload.amount), "ref": payload.reference_id})
    db.commit()
    db.refresh(deal)
    await ws_manager.broadcast_dashboard("deal_updated", {"deal_id": deal.id, "status": deal.status})
    return serialize_deal(deal)


@router.post("/deals/{deal_id}/ratings", status_code=status.HTTP_201_CREATED)
def rate_deal(
    deal_id: str,
    payload: RatingCreate,
    profile: Profile = Depends(require_roles("farmer", "buyer")),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, deal_id)
    if not deal or deal.status != "COMPLETED":
        raise HTTPException(status_code=409, detail="Ratings can only be submitted after deal completion.")
    ratee_id = deal.buyer.profile_id if profile.role.name == "farmer" else deal.farmer.profile_id
    existing = db.scalar(select(Rating).where(Rating.deal_id == deal.id, Rating.rater_id == profile.id))
    if existing:
        raise HTTPException(status_code=409, detail="You have already rated this transaction.")
    r = Rating(deal_id=deal.id, rater_id=profile.id, ratee_id=ratee_id, score=payload.score, comment=payload.comment)
    db.add(r)
    db.commit()
    return {"id": r.id, "score": r.score, "comment": r.comment}
