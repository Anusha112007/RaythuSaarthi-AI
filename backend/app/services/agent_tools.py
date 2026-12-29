"""All 16 RythuBid AI Structured Agent Tools executing real backend DB & auction logic."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    Auction,
    AuctionParticipant,
    Bid,
    Buyer,
    Crop,
    CropLot,
    Deal,
    DealRevision,
    Farmer,
    Inspection,
    Profile,
    Role,
    VoiceSession,
)
from app.security.auth import hash_password
from app.services.auction_engine import (
    enqueue_farmer_voice_event,
    generate_code,
    invite_matched_buyers,
    log_audit,
    match_buyers_for_lot,
    notify_user,
    rank_auction_bids,
    select_winning_bid_atomic,
)
from app.services.deal_token import build_deal_token_payload
from app.utils.domain import (
    calculate_bid_totals,
    convert_to_kg,
    utc_now,
    validate_auction_transition,
)


GEMINI_FUNCTION_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "create_farmer_session",
        "description": "Initialize or update farmer identity details (name, phone, language) for the current voice session.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "farmer_name": {"type": "STRING"},
                "phone": {"type": "STRING"},
                "language": {"type": "STRING"},
            },
        },
    },
    {
        "name": "update_crop_details",
        "description": "Store or correct extracted farmer crop details in session memory whenever the farmer mentions or corrects crop, variety, quantity, unit, location, quality, harvest date, expected price, or pickup preference.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "farmer_name": {"type": "STRING"},
                "crop_name": {"type": "STRING", "description": "e.g., Red Chilli, Turmeric, Cotton, Paddy, Maize, Black Gram"},
                "crop_slug": {"type": "STRING", "description": "chilli, turmeric, cotton, paddy, maize, or black-gram"},
                "variety_name": {"type": "STRING", "description": "e.g., Teja (S17), Guntur Sannam (334), Byadgi"},
                "quantity": {"type": "NUMBER"},
                "quantity_unit": {"type": "STRING", "description": "kg, quintal, or tonne"},
                "location": {"type": "STRING", "description": "Village or city"},
                "district": {"type": "STRING"},
                "harvest_date": {"type": "STRING"},
                "quality_description": {"type": "STRING"},
                "drying_condition": {"type": "STRING"},
                "visible_defects": {"type": "STRING"},
                "storage_conditions": {"type": "STRING"},
                "expected_price_per_kg": {"type": "NUMBER"},
                "price_unit": {"type": "STRING", "description": "per_kg or per_quintal"},
                "pickup_preference": {"type": "STRING"},
            },
        },
    },
    {
        "name": "confirm_crop_listing",
        "description": "Persist the confirmed CropLot in the database ONLY after the farmer explicitly confirms the read-back details (crop, quantity in kg, location, expected price).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "farmer_confirmed": {"type": "BOOLEAN"},
            },
            "required": ["farmer_confirmed"],
        },
    },
    {
        "name": "find_matching_buyers",
        "description": "Search the database of verified, opted-in buyers matching the confirmed crop lot and return up to 3 suitable buyers.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "lot_id": {"type": "STRING"},
                "max_buyers": {"type": "INTEGER"},
            },
        },
    },
    {
        "name": "initiate_bidding",
        "description": "Create an auction for the confirmed crop lot and invite the matched buyers to submit genuine bids.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "lot_id": {"type": "STRING"},
                "duration_hours": {"type": "INTEGER"},
                "max_buyers": {"type": "INTEGER"},
            },
        },
    },
    {
        "name": "submit_buyer_bid",
        "description": "Record a genuine buyer-confirmed bid for an active auction after confirming price/kg, transport deduction, other deductions, and payment deadline.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "auction_id": {"type": "STRING"},
                "buyer_id": {"type": "STRING"},
                "offered_price_per_kg": {"type": "NUMBER"},
                "transport_deduction": {"type": "NUMBER"},
                "other_deductions": {"type": "NUMBER"},
                "transport_responsibility": {"type": "STRING", "description": "buyer, farmer, or shared"},
                "payment_method": {"type": "STRING"},
                "payment_deadline_hours": {"type": "INTEGER"},
                "inspection_conditions": {"type": "STRING"},
            },
            "required": ["offered_price_per_kg"],
        },
    },
    {
        "name": "calculate_net_earnings",
        "description": "Use deterministic Python Decimal arithmetic to compute Gross and Net farmer earnings. Never calculate money in LLM prose.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "price_per_kg": {"type": "NUMBER"},
                "quantity_kg": {"type": "NUMBER"},
                "transport_deduction": {"type": "NUMBER"},
                "other_deductions": {"type": "NUMBER"},
            },
            "required": ["price_per_kg", "quantity_kg"],
        },
    },
    {
        "name": "rank_bids",
        "description": "Retrieve all genuine active bids for the auction ranked strictly by net earnings after deductions, including payment timing and buyer reliability.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"auction_id": {"type": "STRING"}},
        },
    },
    {
        "name": "request_counter_offer",
        "description": "Open a negotiation / counter-bidding round inviting matched buyers to improve their offers.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "auction_id": {"type": "STRING"},
                "message_to_buyers": {"type": "STRING"},
            },
        },
    },
    {
        "name": "get_auction_status",
        "description": "Fetch live database status of the current auction including matched buyers, bids count, round, and deal state.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"auction_id": {"type": "STRING"}},
        },
    },
    {
        "name": "confirm_farmer_selection",
        "description": "Record the farmer's explicit acceptance of a specific ranked bid (or reject all offers). Never call without explicit farmer consent.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "auction_id": {"type": "STRING"},
                "bid_id": {"type": "STRING"},
                "rank_number": {"type": "INTEGER", "description": "1, 2, or 3 from rank_bids if bid_id not specified"},
                "reject_all": {"type": "BOOLEAN"},
                "reason": {"type": "STRING"},
            },
        },
    },
    {
        "name": "initiate_conference",
        "description": "Create or return the real shared LiveKit 3-way conference audio room for Farmer, Selected Buyer, and AI Broker.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"deal_id": {"type": "STRING"}},
        },
    },
    {
        "name": "confirm_buyer_agreement",
        "description": "Record explicit independent confirmation of deal terms (conditional on physical quality inspection) by farmer or buyer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "deal_id": {"type": "STRING"},
                "party": {"type": "STRING", "description": "farmer or buyer"},
                "acknowledged_inspection_condition": {"type": "BOOLEAN"},
            },
            "required": ["party", "acknowledged_inspection_condition"],
        },
    },
    {
        "name": "generate_deal_token",
        "description": "Retrieve the unique Conditional Deal Token JSON and verification URL once both parties have confirmed terms.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"deal_id": {"type": "STRING"}},
        },
    },
    {
        "name": "update_inspection_status",
        "description": "Record physical quality inspection result (accepted, renegotiate, or rejected) for a deal.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "deal_id": {"type": "STRING"},
                "result": {"type": "STRING", "description": "accepted, renegotiate, or rejected"},
                "measured_moisture_pct": {"type": "NUMBER"},
                "notes": {"type": "STRING"},
                "revised_price_per_kg": {"type": "NUMBER"},
                "revised_quantity_kg": {"type": "NUMBER"},
            },
            "required": ["result"],
        },
    },
    {
        "name": "cancel_deal",
        "description": "Cancel an open auction or uncompleted deal with a documented reason.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "deal_id": {"type": "STRING"},
                "auction_id": {"type": "STRING"},
                "reason": {"type": "STRING"},
            },
            "required": ["reason"],
        },
    },
]


def _normalize_crop_slug(crop_name: str | None, crop_slug: str | None) -> tuple[str, str]:
    import re
    raw = (crop_slug or crop_name or "").strip().lower()
    if any(k in raw for k in ("chilli", "chili", "mirchi", "మిర్చి")):
        return "chilli", "Red Chilli"
    if any(k in raw for k in ("turmeric", "pasupu", "పసుపు")):
        return "turmeric", "Turmeric"
    if any(k in raw for k in ("cotton", "patti", "పత్తి")):
        return "cotton", "Cotton"
    if any(k in raw for k in ("paddy", "rice", "vari", "వరి")):
        return "paddy", "Paddy"
    if any(k in raw for k in ("maize", "corn", "మొక్కజొన్న")):
        return "maize", "Maize"
    if any(k in raw for k in ("black", "urad", "మిను")):
        return "black-gram", "Black Gram"
    if any(k in raw for k in ("mango", "మామిడి")):
        return "mango", "Mango"
    if any(k in raw for k in ("tomato", "టమాటా")):
        return "tomato", "Tomato"
    if any(k in raw for k in ("onion", "ఉల్లి")):
        return "onion", "Onion"
    if any(k in raw for k in ("banana", "అరటి")):
        return "banana", "Banana"
    if any(k in raw for k in ("groundnut", "peanut", "వేరుశెనగ")):
        return "groundnut", "Groundnut"
    # Preserve ANY other spoken crop instead of silently turning it into chilli!
    label = (crop_name or crop_slug or "Produce").strip().title()
    slug = re.sub(r"[^a-z0-9]+", "-", (crop_slug or label).lower()).strip("-") or "produce"
    return slug, label


def _resolve_farmer(db: Session, actor: Profile | None, ctx: dict[str, Any]) -> Farmer:
    if actor and actor.farmer:
        return actor.farmer
    fid = ctx.get("farmer_id")
    if fid:
        found = db.get(Farmer, fid)
        if found:
            return found
    default_farmer = db.scalar(select(Farmer).limit(1))
    if default_farmer:
        return default_farmer
    # Create anonymous voice farmer record if DB had zero farmers
    role = db.scalar(select(Role).where(Role.name == "farmer"))
    prof = Profile(
        role_id=role.id,
        full_name=ctx.get("farmer_name") or "Voice Caller Farmer",
        phone=ctx.get("phone") or f"9999{str(utc_now().microsecond).zfill(6)}",
        password_hash=hash_password(generate_code("PW")),
        preferred_language="te",
    )
    db.add(prof)
    db.flush()
    f = Farmer(profile_id=prof.id, village=ctx.get("location") or "Guntur", district=ctx.get("district") or "Guntur")
    db.add(f)
    db.flush()
    return f


def execute_agent_tool(
    name: str,
    args: dict[str, Any],
    db: Session,
    session: VoiceSession,
    actor: Profile | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Execute one structured tool call against the real database.
    Returns (tool_result_dict, list_of_ws_events_to_broadcast).
    """
    ctx = dict(session.extracted_payload or {})
    events: list[dict[str, Any]] = []

    if name == "create_farmer_session":
        for k in ("farmer_name", "phone", "language"):
            if args.get(k):
                ctx[k] = args[k]
        session.extracted_payload = ctx
        db.commit()
        return {"status": "session_updated", "session_code": session.session_code, "context": ctx}, events

    if name == "update_crop_details":
        for k, v in args.items():
            if v is not None and v != "":
                ctx[k] = v
        if args.get("crop_name") or args.get("crop_slug"):
            slug, label = _normalize_crop_slug(args.get("crop_name"), args.get("crop_slug"))
            ctx["crop_slug"] = slug
            ctx["crop_name"] = label
        if args.get("quantity") is not None:
            unit = str(args.get("quantity_unit") or ctx.get("quantity_unit") or "quintal").lower()
            try:
                qty_kg = float(convert_to_kg(args["quantity"], unit))
                ctx["quantity"] = float(args["quantity"])
                ctx["quantity_unit"] = unit
                ctx["quantity_kg"] = qty_kg
            except Exception as exc:
                return {"error": str(exc)}, events
        if args.get("price_unit") == "per_quintal" and args.get("expected_price_per_kg"):
            ctx["expected_price_per_kg"] = round(float(args["expected_price_per_kg"]) / 100.0, 2)
            ctx["price_unit"] = "per_kg"
        if args.get("location"):
            ctx["village"] = args["location"]
            if not ctx.get("district"):
                ctx["district"] = "Guntur"
        session.extracted_payload = ctx
        db.commit()
        events.append({"scope": "dashboard", "event": "voice_slots_updated", "data": {"session_id": session.id, "extracted": ctx}})
        return {"status": "updated", "extracted": ctx}, events

    if name == "confirm_crop_listing":
        if not args.get("farmer_confirmed"):
            return {"status": "awaiting_confirmation", "message": "Read back crop details and obtain explicit farmer confirmation first."}, events
        if not (ctx.get("crop_slug") and ctx.get("quantity_kg") and (ctx.get("village") or ctx.get("location"))):
            return {"error": "Missing required fields (crop, quantity_kg, or location) before creating listing."}, events
        # Idempotency guard: never create a duplicate lot when farmer confirms twice!
        if ctx.get("lot_id"):
            existing_lot = db.get(CropLot, ctx["lot_id"])
            if existing_lot:
                return {
                    "status": "already_confirmed",
                    "lot_id": existing_lot.id,
                    "crop": existing_lot.crop.name_en,
                    "variety": existing_lot.variety_name,
                    "quantity_kg": float(existing_lot.quantity_kg),
                    "location": f"{existing_lot.village}, {existing_lot.district}",
                }, events
        farmer = _resolve_farmer(db, actor, ctx)
        slug, label = _normalize_crop_slug(ctx.get("crop_name"), ctx.get("crop_slug"))
        crop = db.scalar(select(Crop).where(Crop.slug == slug))
        if not crop:
            # Dynamically register any new crop spoken by the farmer (e.g. Mango, Tomato, Onion)
            crop = Crop(
                slug=slug,
                name_en=label,
                name_te=ctx.get("crop_name_te") or label,
                category="Produce",
                default_unit=ctx.get("quantity_unit") if ctx.get("quantity_unit") in ("kg", "quintal", "tonne") else "quintal",
                description=f"Farmer-listed {label} lot",
                image_url="/images/hero-farmer.jpg",
                is_active=True,
            )
            db.add(crop)
            db.flush()
        qty_kg = Decimal(str(ctx["quantity_kg"]))
        default_variety = "Teja (S17)" if slug == "chilli" else label
        variety_val = ctx.get("variety_name") or default_variety
        lot = CropLot(
            farmer_id=farmer.id,
            crop_id=crop.id,
            variety_name=variety_val,
            input_quantity=Decimal(str(ctx.get("quantity") or qty_kg)),
            input_unit=ctx.get("quantity_unit") if ctx.get("quantity_unit") in ("kg", "quintal", "tonne") else "kg",
            quantity_kg=qty_kg,
            village=ctx.get("village") or ctx.get("location") or farmer.village,
            district=ctx.get("district") or farmer.district,
            pickup_location=ctx.get("pickup_preference") or f"{ctx.get('village') or farmer.village}, {ctx.get('district') or farmer.district}",
            declared_quality=ctx.get("quality_description") or "Farmer-declared Standard",
            dryness_status=ctx.get("drying_condition") or "Sun-dried",
            visible_defects=ctx.get("visible_defects") or "None reported",
            storage_conditions=ctx.get("storage_conditions") or "Dry jute bags",
            expected_price_per_kg=Decimal(str(ctx["expected_price_per_kg"])) if ctx.get("expected_price_per_kg") else None,
            status="confirmed",
            is_demo=session.channel == "demo_voice",
        )
        db.add(lot)
        db.flush()
        ctx["lot_id"] = lot.id
        ctx["farmer_id"] = farmer.id
        session.farmer_id = farmer.id
        session.workflow_stage = "CROP_CONFIRMED"
        session.extracted_payload = ctx
        log_audit(db, "voice.confirm_crop_listing", "crop_lot", lot.id, actor, {"session_code": session.session_code})
        db.commit()
        events.append({"scope": "dashboard", "event": "lot_confirmed", "data": {"lot_id": lot.id, "farmer_id": farmer.id, "variety": lot.variety_name, "quantity_kg": float(lot.quantity_kg)}})
        return {
            "status": "listing_created",
            "lot_id": lot.id,
            "crop": crop.name_en,
            "variety": lot.variety_name,
            "quantity_kg": float(qty_kg),
            "location": f"{lot.village}, {lot.district}",
        }, events

    if name == "find_matching_buyers":
        lot_id = args.get("lot_id") or ctx.get("lot_id")
        if not lot_id:
            return {"error": "No confirmed crop lot yet. Confirm the listing first."}, events
        lot = db.get(CropLot, lot_id)
        if not lot:
            return {"error": f"Lot {lot_id} not found."}, events
        matches = match_buyers_for_lot(db, lot, max_buyers=int(args.get("max_buyers") or settings.auction_max_buyers))
        return {
            "lot_id": lot.id,
            "matched_count": len(matches),
            "buyers": [
                {
                    "buyer_id": m["buyer_id"],
                    "business_name": m["buyer"].business_name,
                    "city": m["buyer"].city,
                    "reliability_score": float(m["buyer"].reliability_score),
                    "match_score": m["score"],
                    "reasons": m["reasons"],
                }
                for m in matches
            ],
        }, events

    if name == "initiate_bidding":
        lot_id = args.get("lot_id") or ctx.get("lot_id")
        if not lot_id:
            return {"error": "No confirmed crop lot yet."}, events
        lot = db.get(CropLot, lot_id)
        if not lot:
            return {"error": "Lot not found."}, events
        existing = db.scalar(select(Auction).where(Auction.lot_id == lot.id, Auction.status.in_(["OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"])))
        if existing:
            ctx["auction_id"] = existing.id
            ctx["auction_code"] = existing.auction_code
            session.extracted_payload = ctx
            db.commit()
            return {"status": "already_open", "auction_id": existing.id, "auction_code": existing.auction_code, "matched_buyers": len(existing.participants)}, events
        lot.status = "in_auction"
        auction = Auction(
            auction_code=generate_code("AUC"),
            lot_id=lot.id,
            farmer_id=lot.farmer_id,
            status="OPEN",
            max_buyers=int(args.get("max_buyers") or settings.auction_max_buyers),
            deadline_at=utc_now() + timedelta(hours=int(args.get("duration_hours") or settings.auction_default_duration_hours)),
            is_demo=session.channel == "demo_voice",
        )
        db.add(auction)
        db.flush()
        invited = invite_matched_buyers(db, auction, max_buyers=auction.max_buyers)
        if invited:
            auction.status = "COLLECTING_BIDS"
        ctx["auction_id"] = auction.id
        ctx["auction_code"] = auction.auction_code
        session.active_auction_id = auction.id
        session.farmer_id = lot.farmer_id
        session.workflow_stage = "COLLECTING_BIDS" if invited else "MATCHING_BUYERS"
        session.extracted_payload = ctx
        db.commit()
        events.append({"scope": "auction", "auction_id": auction.id, "event": "auction_created", "data": {"auction_id": auction.id, "auction_code": auction.auction_code, "farmer_id": lot.farmer_id, "matched_buyers": len(invited)}})
        return {
            "status": "auction_opened",
            "auction_id": auction.id,
            "auction_code": auction.auction_code,
            "matched_buyers_count": len(invited),
            "buyers": [
                {"buyer_id": p.buyer_id, "business_name": p.buyer.business_name, "match_score": float(p.match_score)}
                for p in invited
            ],
        }, events

    if name == "calculate_net_earnings":
        gross, net = calculate_bid_totals(
            args["price_per_kg"],
            args["quantity_kg"],
            args.get("transport_deduction", 0),
            args.get("other_deductions", 0),
        )
        return {"gross_amount": float(gross), "net_amount": float(net), "currency": "INR"}, events

    if name == "submit_buyer_bid":
        auction_id = args.get("auction_id") or ctx.get("auction_id")
        buyer_id = args.get("buyer_id") or ctx.get("buyer_id") or (actor.buyer.id if actor and actor.buyer else None)
        if not auction_id or not buyer_id:
            return {"error": "Both auction_id and buyer_id are required to submit a bid."}, events
        auction = db.get(Auction, auction_id)
        buyer = db.get(Buyer, buyer_id)
        if not auction or not buyer:
            return {"error": "Auction or buyer not found."}, events
        if buyer.verification_status != "approved":
            return {"error": "Only admin-verified buyers may submit bids."}, events
        # Prevent duplicate active bid in same round — update instead if buyer revises via voice
        dup = db.scalar(
            select(Bid).where(Bid.auction_id == auction.id, Bid.buyer_id == buyer.id, Bid.round_number == auction.auction_round, Bid.status == "active")
        )
        gross, net = calculate_bid_totals(
            args["offered_price_per_kg"],
            auction.lot.quantity_kg,
            args.get("transport_deduction", 0),
            args.get("other_deductions", 0),
        )
        if dup:
            dup.offered_price_per_kg = Decimal(str(args["offered_price_per_kg"]))
            dup.transport_deduction = Decimal(str(args.get("transport_deduction", 0)))
            dup.other_deductions = Decimal(str(args.get("other_deductions", 0)))
            dup.gross_amount = gross
            dup.net_amount = net
            if args.get("payment_deadline_hours"):
                dup.payment_deadline_hours = int(args["payment_deadline_hours"])
            if args.get("payment_method"):
                dup.payment_method = args["payment_method"]
            bid = dup
            verb = "bid_updated"
        else:
            bid = Bid(
                auction_id=auction.id,
                buyer_id=buyer.id,
                round_number=auction.auction_round,
                offered_price_per_kg=Decimal(str(args["offered_price_per_kg"])),
                quantity_kg=auction.lot.quantity_kg,
                transport_responsibility=args.get("transport_responsibility") or "buyer",
                transport_deduction=Decimal(str(args.get("transport_deduction", 0))),
                other_deductions=Decimal(str(args.get("other_deductions", 0))),
                gross_amount=gross,
                net_amount=net,
                payment_method=args.get("payment_method") or "Bank Transfer / NEFT",
                payment_deadline_hours=int(args.get("payment_deadline_hours") or 48),
                inspection_conditions=args.get("inspection_conditions") or "Standard physical quality check at pickup",
                expires_at=utc_now() + timedelta(hours=12),
                status="active",
                source_channel="voice_agent",
            )
            db.add(bid)
            part = db.scalar(select(AuctionParticipant).where(AuctionParticipant.auction_id == auction.id, AuctionParticipant.buyer_id == buyer.id))
            if part:
                part.invitation_status = "bid_submitted"
            verb = "bid_submitted"
        if auction.status == "OPEN":
            auction.status = "COLLECTING_BIDS"
        enqueue_farmer_voice_event(
            db,
            auction,
            "bid.received" if verb == "bid_submitted" else "bid.updated",
            {
                "bid_id": bid.id,
                "buyer_name": buyer.business_name,
                "offered_price_per_kg": float(bid.offered_price_per_kg),
                "transport_deduction": float(bid.transport_deduction),
                "net_amount": float(net),
                "payment_deadline_hours": bid.payment_deadline_hours,
            },
        )
        db.commit()
        events.append({"scope": "auction", "auction_id": auction.id, "event": verb, "data": {"auction_id": auction.id, "auction_code": auction.auction_code, "farmer_id": auction.farmer_id, "buyer_name": buyer.business_name, "offered_price_per_kg": float(bid.offered_price_per_kg), "net_amount": float(net)}})
        return {
            "status": verb,
            "bid_id": bid.id,
            "offered_price_per_kg": float(bid.offered_price_per_kg),
            "gross_amount": float(gross),
            "net_amount": float(net),
            "payment_deadline_hours": bid.payment_deadline_hours,
        }, events

    if name == "rank_bids":
        auction_id = args.get("auction_id") or ctx.get("auction_id")
        if not auction_id:
            return {"error": "No active auction found yet."}, events
        auction = db.get(Auction, auction_id)
        if not auction:
            return {"error": "Auction not found."}, events
        role = "buyer" if session.agent_role == "buyer" else "farmer"
        ranks = rank_auction_bids(db, auction, viewer_role=role, viewer_buyer_id=ctx.get("buyer_id"))
        return {"auction_code": auction.auction_code, "status": auction.status, "bids_count": len(ranks), "rankings": ranks}, events

    if name == "request_counter_offer":
        auction_id = args.get("auction_id") or ctx.get("auction_id")
        auction = db.get(Auction, auction_id) if auction_id else None
        if not auction:
            return {"error": "Auction not found."}, events
        validate_auction_transition(auction.status, "COUNTER_BIDDING")
        auction.status = "COUNTER_BIDDING"
        auction.auction_round += 1
        for p in auction.participants:
            notify_user(
                db,
                p.buyer.profile_id,
                title=f"Counter-Offer Round {auction.auction_round}: {auction.auction_code}",
                message=args.get("message_to_buyers") or "Another buyer submitted a competitive net offer. Would you like to improve your bid?",
                category="counter_offer",
                entity_type="auction",
                entity_id=auction.id,
            )
        db.commit()
        events.append({"scope": "auction", "auction_id": auction.id, "event": "counter_bidding_started", "data": {"round": auction.auction_round}})
        return {"status": "COUNTER_BIDDING", "round": auction.auction_round, "notified_buyers": len(auction.participants)}, events

    if name == "get_auction_status":
        auction_id = args.get("auction_id") or ctx.get("auction_id")
        auction = db.get(Auction, auction_id) if auction_id else None
        if not auction:
            return {"error": "No active auction in this session yet."}, events
        ranks = rank_auction_bids(db, auction, viewer_role="farmer")
        deal = db.scalar(select(Deal).where(Deal.auction_id == auction.id))
        return {
            "auction_id": auction.id,
            "auction_code": auction.auction_code,
            "status": auction.status,
            "round": auction.auction_round,
            "matched_buyers": len(auction.participants),
            "bids_count": len(ranks),
            "best_net_amount": ranks[0]["net_amount"] if ranks else None,
            "deal_id": deal.id if deal else None,
            "deal_token_code": deal.deal_token_code if deal else None,
        }, events

    if name == "confirm_farmer_selection":
        auction_id = args.get("auction_id") or ctx.get("auction_id")
        auction = db.get(Auction, auction_id) if auction_id else None
        if not auction:
            return {"error": "Auction not found."}, events
        bid_id = args.get("bid_id")
        if not bid_id and args.get("rank_number") and not args.get("reject_all"):
            ranks = rank_auction_bids(db, auction, "farmer")
            idx = int(args["rank_number"]) - 1
            if 0 <= idx < len(ranks):
                bid_id = ranks[idx]["bid_id"]
        deal = select_winning_bid_atomic(
            db,
            auction,
            bid_id=bid_id,
            reject_all=bool(args.get("reject_all", False)),
            actor=actor,
            reason=args.get("reason") or "Farmer voice selection",
        )
        if deal:
            ctx["deal_id"] = deal.id
            ctx["deal_token_code"] = deal.deal_token_code
            session.extracted_payload = ctx
            db.commit()
            events.append({"scope": "auction", "auction_id": auction.id, "event": "farmer_selection_made", "data": {"deal_id": deal.id, "deal_token_code": deal.deal_token_code}})
            return {"status": "BUYER_SELECTED", "deal_id": deal.id, "deal_token_code": deal.deal_token_code, "net_amount": float(deal.net_amount), "buyer_name": deal.buyer.business_name}, events
        return {"status": "NO_VALID_BIDS", "deal_id": None}, events

    if name == "initiate_conference":
        deal_id = args.get("deal_id") or ctx.get("deal_id")
        deal = db.get(Deal, deal_id) if deal_id else None
        if not deal:
            return {"error": "No deal selected yet to start a 3-way conference."}, events
        room_name = f"rythubid-deal-{deal.deal_token_code}"
        ctx["conference_room"] = room_name
        ctx["deal_id"] = deal.id
        session.extracted_payload = ctx
        db.commit()
        events.append({"scope": "dashboard", "event": "conference_ready", "data": {"deal_id": deal.id, "room": room_name, "token_code": deal.deal_token_code}})
        return {
            "status": "conference_ready" if settings.livekit_configured else "livekit_not_configured",
            "room": room_name,
            "deal_id": deal.id,
            "deal_token_code": deal.deal_token_code,
            "conference_url": f"/conference/{deal.id}",
        }, events

    if name == "confirm_buyer_agreement":
        deal_id = args.get("deal_id") or ctx.get("deal_id")
        deal = db.get(Deal, deal_id) if deal_id else None
        if not deal:
            return {"error": "Deal not found."}, events
        if not args.get("acknowledged_inspection_condition"):
            return {"error": "Must acknowledge that the agreement is conditional upon physical inspection."}, events
        party = args.get("party")
        now = utc_now()
        if party == "farmer":
            deal.farmer_confirmed_at = now
        elif party == "buyer":
            deal.buyer_confirmed_at = now
        else:
            return {"error": "party must be 'farmer' or 'buyer'."}, events
        if deal.farmer_confirmed_at and deal.buyer_confirmed_at and deal.status == "AWAITING_CONFIRMATION":
            deal.status = "CONDITIONALLY_CONFIRMED"
            db.add(DealRevision(deal_id=deal.id, previous_status="AWAITING_CONFIRMATION", new_status="CONDITIONALLY_CONFIRMED", note="Dual voice confirmation complete", changed_by=actor.id if actor else None))
        db.commit()
        events.append({"scope": "dashboard", "event": "deal_updated", "data": {"deal_id": deal.id, "status": deal.status}})
        return {"status": deal.status, "deal_token_code": deal.deal_token_code, "farmer_confirmed": bool(deal.farmer_confirmed_at), "buyer_confirmed": bool(deal.buyer_confirmed_at)}, events

    if name == "generate_deal_token":
        deal_id = args.get("deal_id") or ctx.get("deal_id")
        deal = db.get(Deal, deal_id) if deal_id else None
        if not deal:
            return {"error": "Deal not found."}, events
        return build_deal_token_payload(deal), events

    if name == "update_inspection_status":
        deal_id = args.get("deal_id") or ctx.get("deal_id")
        deal = db.get(Deal, deal_id) if deal_id else None
        if not deal:
            return {"error": "Deal not found."}, events
        res = args.get("result")
        ins = Inspection(
            deal_id=deal.id,
            inspector_id=actor.id if actor else None,
            result=res,
            measured_moisture_pct=Decimal(str(args["measured_moisture_pct"])) if args.get("measured_moisture_pct") is not None else None,
            revised_price_per_kg=Decimal(str(args["revised_price_per_kg"])) if args.get("revised_price_per_kg") is not None else None,
            revised_quantity_kg=Decimal(str(args["revised_quantity_kg"])) if args.get("revised_quantity_kg") is not None else None,
            notes=args.get("notes") or "",
        )
        db.add(ins)
        if res == "accepted":
            deal.status = "PRODUCE_ACCEPTED"
        elif res == "renegotiate":
            deal.status = "RENEGOTIATION_REQUIRED"
            deal.proposed_revised_price = ins.revised_price_per_kg
            deal.proposed_revised_qty = ins.revised_quantity_kg
        else:
            deal.status = "DISPUTED"
        db.commit()
        events.append({"scope": "dashboard", "event": "deal_updated", "data": {"deal_id": deal.id, "status": deal.status}})
        return {"status": deal.status, "inspection_result": res}, events

    if name == "cancel_deal":
        reason = args.get("reason") or "Cancelled via voice session"
        deal_id = args.get("deal_id") or ctx.get("deal_id")
        auction_id = args.get("auction_id") or ctx.get("auction_id")
        if deal_id:
            d = db.get(Deal, deal_id)
            if d and d.status not in ("COMPLETED", "CANCELLED"):
                d.status = "CANCELLED"
                d.lot.status = "confirmed"
                db.add(DealRevision(deal_id=d.id, previous_status=None, new_status="CANCELLED", note=reason, changed_by=actor.id if actor else None))
                db.commit()
                events.append({"scope": "dashboard", "event": "deal_updated", "data": {"deal_id": d.id, "status": "CANCELLED"}})
                return {"status": "cancelled", "deal_id": d.id}, events
        if auction_id:
            a = db.get(Auction, auction_id)
            if a and a.status not in ("CLOSED", "CANCELLED"):
                a.status = "CANCELLED"
                a.cancel_reason = reason
                a.lot.status = "confirmed"
                db.commit()
                return {"status": "cancelled", "auction_id": a.id}, events
        return {"error": "No active deal or auction found to cancel."}, events

    return {"error": f"Unknown tool '{name}'."}, events
