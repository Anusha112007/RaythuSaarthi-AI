"""All 16 RythuSaarathi AI Structured Agent Tools executing real backend DB & auction logic."""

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
                "crop_name": {"type": "STRING", "description": "Exact crop spoken by the farmer in English (e.g., Mango, Tomato, Onion, Paddy, Cotton, Turmeric, Red Chilli, Maize). NEVER default to Red Chilli if the farmer said another crop."},
                "crop_slug": {"type": "STRING", "description": "Lowercase slug matching crop_name exactly (e.g., mango, tomato, onion, paddy, cotton, turmeric, chilli, maize)."},
                "variety_name": {"type": "STRING", "description": "Exact variety spoken by the farmer (e.g., Banganapalli, Sona Masuri, Teja (S17), Duggirala). Leave empty if not stated — NEVER default to Teja."},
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
    {
        "name": "find_registered_matching_buyers",
        "description": "Search ALL registered buyer accounts in the database (not only seeded demo buyers) whose purchasing profile matches the confirmed crop lot. Returns matched buyers, exact match reasons, and excluded diagnostics.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "lot_id": {"type": "STRING"},
                "max_results": {"type": "INTEGER"},
            },
        },
    },
    {
        "name": "send_crop_proposal",
        "description": "Send a real persistent crop proposal invitation from the farmer's confirmed lot to one or more recommended registered buyer IDs.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "lot_id": {"type": "STRING"},
                "buyer_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
                "message": {"type": "STRING"},
            },
            "required": ["buyer_ids"],
        },
    },
    {
        "name": "get_proposal_delivery_status",
        "description": "Retrieve all proposals sent by the farmer (or received by the buyer) and their current status (sent, bid_submitted, declined).",
        "parameters": {
            "type": "OBJECT",
            "properties": {"lot_id": {"type": "STRING"}},
        },
    },
    {
        "name": "update_buyer_purchasing_profile",
        "description": "Save or update the registered buyer's purchasing requirements (crop, variety, required quantity + unit, max price/kg, procurement area, availability) directly into the database so the matching engine discovers this buyer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "crop_name": {"type": "STRING"},
                "crop_subtype": {"type": "STRING", "description": "any, dried_red, or fresh_green"},
                "varieties": {"type": "ARRAY", "items": {"type": "STRING"}},
                "required_quantity": {"type": "NUMBER"},
                "quantity_unit": {"type": "STRING", "description": "kg, quintal, or tonne"},
                "max_price_per_kg": {"type": "NUMBER"},
                "procurement_area": {"type": "STRING"},
                "quality_requirement": {"type": "STRING"},
                "transport_preference": {"type": "STRING"},
                "is_available": {"type": "BOOLEAN"},
            },
            "required": ["crop_name"],
        },
    },
    {
        "name": "get_incoming_farmer_proposals",
        "description": "Retrieve actual incoming crop proposals sent by Individual Farmers or FPOs to this buyer account from the database.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_fpo_profile",
        "description": "Retrieve the authenticated FPO's profile (name, district, member count).",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_fpo_members",
        "description": "List approved and pending member farmers under this FPO.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_collective_inventory",
        "description": "Dynamically retrieve real crop-wise & variety-wise authorised collective inventory (available, reserved, sold kg, and contributing farmer counts) for this FPO.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "submit_crop_contribution_to_fpo",
        "description": "Allow a farmer linked to an FPO to explicitly authorise a crop quantity and minimum acceptable price for collective FPO marketing.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "crop_name": {"type": "STRING"},
                "variety_name": {"type": "STRING"},
                "quantity": {"type": "NUMBER"},
                "unit": {"type": "STRING", "description": "kg, quintal, or tonne"},
                "min_price_per_kg": {"type": "NUMBER"},
                "quality_grade": {"type": "STRING"},
                "explicit_authorisation": {"type": "BOOLEAN"},
            },
            "required": ["crop_name", "quantity", "explicit_authorisation"],
        },
    },
    {
        "name": "create_collective_crop_lot",
        "description": "Aggregate 2+ available same-crop member lots/contributions into a single FPO collective bulk CropLot ready for registered buyer matching.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING"},
                "lot_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
                "contribution_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
                "expected_price_per_kg": {"type": "NUMBER"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "get_member_earnings_breakdown",
        "description": "Calculate exact deterministic per-farmer gross/net payout breakdown for a collective pool at a given price per kg.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "pool_id": {"type": "STRING"},
                "price_per_kg": {"type": "NUMBER"},
                "deductions": {"type": "NUMBER"},
            },
        },
    },
    {
        "name": "get_farmer_verification_status",
        "description": "Check the authenticated farmer's real backend verification status (NOT_SUBMITTED, PENDING_VERIFICATION, UNDER_REVIEW, ADDITIONAL_INFORMATION_REQUIRED, VERIFIED, REJECTED, SUSPENDED), assigned FPO, and officer feedback.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_required_documents",
        "description": "Return required verification documents for farmers (including tenant farmers — Aadhaar not mandatory, land ownership not required).",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_buyer_verification_status",
        "description": "Check the authenticated buyer's real backend GST verification status, GSTIN validation result, and admin feedback.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_required_business_documents",
        "description": "Return required GST & business verification documents for commercial buyers.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
]


def _normalize_crop_slug(crop_name: str | None, crop_slug: str | None) -> tuple[str, str]:
    from app.services.matching_engine import normalize_crop_canonical
    c = normalize_crop_canonical(crop_name=crop_name, crop_slug=crop_slug)
    return c["slug"], c["name_en"]


def _resolve_farmer(db: Session, actor: Profile | None, ctx: dict[str, Any]) -> Farmer:
    if actor and actor.farmer:
        return actor.farmer
    fid = ctx.get("farmer_id")
    if fid:
        found = db.get(Farmer, fid)
        if found:
            return found
    real_farmer = db.scalar(
        select(Farmer).join(Profile, Farmer.profile_id == Profile.id).where(Profile.is_demo.is_(False)).limit(1)
    )
    if real_farmer:
        return real_farmer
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
        # Guard against LLM accidentally replacing a saved non-chilli crop with generic chilli/Teja
        existing_lot = db.get(CropLot, ctx["lot_id"]) if ctx.get("lot_id") else None
        for k, v in args.items():
            if v is None or v == "":
                continue
            if existing_lot and k in ("crop_name", "crop_slug", "variety_name"):
                # Keep authoritative DB lot crop unless farmer explicitly updates via a new listing
                continue
            ctx[k] = v
        if not existing_lot and (args.get("crop_name") or args.get("crop_slug")):
            slug, label = _normalize_crop_slug(args.get("crop_name"), args.get("crop_slug"))
            ctx["crop_slug"] = slug
            ctx["crop_name"] = label
        elif existing_lot and existing_lot.crop:
            ctx["crop_slug"] = existing_lot.crop.slug
            ctx["crop_name"] = existing_lot.crop.name_en
            ctx["variety_name"] = existing_lot.variety_name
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
            is_demo=False,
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
        from app.config import settings
        if settings.require_farmer_verification and session.agent_role == "farmer":
            f_obj = _resolve_farmer(db, actor, ctx)
            if (f_obj.verification_status or "").upper() != "VERIFIED":
                return {
                    "error": f"Farmer verification required (current status: {f_obj.verification_status}). Wait for your FPO officer to approve your verification application before sending bidding invitations.",
                    "verification_status": f_obj.verification_status,
                    "blocked_by_verification": True,
                }, events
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
            is_demo=False,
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
        from app.config import settings
        if settings.require_buyer_verification and (buyer.verification_status or "").upper() != "VERIFIED":
            return {
                "error": f"Buyer verification required (current status: {buyer.verification_status}). Cannot submit bids until an administrator approves your GST verification.",
                "verification_status": buyer.verification_status,
                "blocked_by_verification": True,
            }, events
        if settings.require_buyer_verification and (buyer.verification_status or "").upper() != "VERIFIED":
            return {"error": "Only verified buyers may submit bids."}, events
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
        from app.models import Proposal
        linked_prop = db.scalar(select(Proposal).where(Proposal.lot_id == auction.lot_id, Proposal.buyer_id == buyer.id))
        if linked_prop:
            linked_prop.status = "bid_submitted"
            linked_prop.responded_at = utc_now()
            if not linked_prop.auction_id:
                linked_prop.auction_id = auction.id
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

    if name == "find_registered_matching_buyers":
        from app.services.matching_engine import match_registered_buyers_detailed
        lot_id = args.get("lot_id") or ctx.get("lot_id")
        if not lot_id:
            return {"error": "No confirmed crop lot yet. Confirm crop details first."}, events
        lot = db.get(CropLot, lot_id)
        if not lot:
            return {"error": f"Lot {lot_id} not found."}, events
        res = match_registered_buyers_detailed(db, lot, only_approved=False, include_demo=False, max_results=int(args.get("max_results") or 10))
        recs = res["recommended_buyers"]
        ctx["matched_buyers_count"] = len(recs)
        ctx["recommended_buyer_ids"] = [m["buyer_id"] for m in recs]
        session.extracted_payload = ctx
        db.commit()
        events.append({"scope": "dashboard", "event": "buyers.matched", "data": {"lot_id": lot.id, "farmer_id": lot.farmer_id, "matched_count": len(recs)}})
        return {
            "lot_id": lot.id,
            "matched_count": len(recs),
            "diagnostics": res["diagnostics"],
            "recommended_buyers": [
                {
                    "buyer_id": m["buyer_id"],
                    "business_name": m["business_name"],
                    "city": m["city"],
                    "district": m["district"],
                    "verification_status": m["verification_status"],
                    "required_crop": m["required_crop"],
                    "accepted_varieties": m["accepted_varieties"],
                    "purchase_capacity_kg": m["purchase_capacity_kg"],
                    "max_price_per_kg": m["max_price_per_kg"],
                    "match_score": m["match_score"],
                    "reasons": m["match_reasons"],
                    "proposal_status": m["proposal_status"],
                }
                for m in recs
            ],
        }, events

    if name == "send_crop_proposal":
        from app.api.routes_matching import deliver_proposals_to_buyers, serialize_proposal
        lot_id = args.get("lot_id") or ctx.get("lot_id")
        if not lot_id:
            return {"error": "No confirmed crop lot yet."}, events
        lot = db.get(CropLot, lot_id)
        if not lot:
            return {"error": "Lot not found."}, events
        from app.config import settings
        if settings.require_farmer_verification and session.agent_role == "farmer":
            f_obj = _resolve_farmer(db, actor, ctx)
            if (f_obj.verification_status or "").upper() != "VERIFIED":
                return {
                    "error": f"Farmer verification required (current status: {f_obj.verification_status}). Your FPO officer must approve your verification before sending active crop proposals.",
                    "verification_status": f_obj.verification_status,
                    "blocked_by_verification": True,
                }, events
        buyer_ids = list(args.get("buyer_ids") or [])
        if not buyer_ids:
            return {"error": "Provide at least one buyer_id from find_registered_matching_buyers."}, events
        auction, props = deliver_proposals_to_buyers(db, lot, buyer_ids, actor, message=args.get("message") or "")
        ctx["auction_id"] = auction.id
        ctx["auction_code"] = auction.auction_code
        session.active_auction_id = auction.id
        session.extracted_payload = ctx
        db.commit()
        ser_props = [serialize_proposal(p, db) for p in props]
        for sp in ser_props:
            events.append({"scope": "dashboard", "event": "proposal.sent", "data": sp})
            events.append({"scope": "auction", "auction_id": auction.id, "event": "proposal.received", "data": sp})
        return {"status": "proposals_sent", "auction_id": auction.id, "auction_code": auction.auction_code, "sent_count": len(ser_props), "proposals": ser_props}, events

    if name == "get_proposal_delivery_status":
        from app.models import Proposal
        from app.api.routes_matching import serialize_proposal
        q = select(Proposal)
        if session.agent_role == "buyer":
            bid_id = ctx.get("buyer_id") or (actor.buyer.id if actor and actor.buyer else None)
            if not bid_id:
                return {"proposals": []}, events
            q = q.where(Proposal.buyer_id == bid_id)
        else:
            lid = args.get("lot_id") or ctx.get("lot_id")
            if lid:
                q = q.where(Proposal.lot_id == lid)
            elif ctx.get("farmer_id"):
                q = q.where(Proposal.farmer_id == ctx["farmer_id"])
        rows = db.scalars(q.order_by(Proposal.created_at.desc()).limit(20)).all()
        return {"count": len(rows), "proposals": [serialize_proposal(p, db) for p in rows]}, events

    if name == "update_buyer_purchasing_profile":
        from app.api.routes_matching import BuyerPurchasingProfilePayload, PurchasingPreferenceItem, apply_buyer_purchasing_profile, serialize_purchasing_profile
        buyer_id = ctx.get("buyer_id") or (actor.buyer.id if actor and actor.buyer else None)
        buyer = db.get(Buyer, buyer_id) if buyer_id else None
        if not buyer:
            return {"error": "No registered buyer account linked to this voice session. Sign in as a Buyer first."}, events
        req_qty = args.get("required_quantity")
        unit = str(args.get("quantity_unit") or "kg").lower()
        if unit not in ("kg", "quintal", "tonne"):
            unit = "kg"
        pref = PurchasingPreferenceItem(
            crop_name=args["crop_name"],
            crop_subtype=args.get("crop_subtype") or "any",
            preferred_varieties=args.get("varieties") or [],
            preferred_districts=[d.strip() for d in str(args.get("procurement_area") or buyer.district).split(",") if d.strip()],
            required_quantity=float(req_qty) if req_qty is not None else None,
            quantity_unit=unit,
            max_qty_kg=float(convert_to_kg(req_qty, unit)) if req_qty is not None else 50000,
            max_price_per_kg=float(args["max_price_per_kg"]) if args.get("max_price_per_kg") is not None else None,
            quality_requirement=args.get("quality_requirement") or "",
            transport_preference=args.get("transport_preference") or "",
        )
        pl = BuyerPurchasingProfilePayload(
            procurement_area=args.get("procurement_area") or buyer.procurement_area,
            quality_requirement=args.get("quality_requirement") or buyer.quality_requirement,
            transport_preference=args.get("transport_preference") or buyer.transport_preference,
            is_available=bool(args.get("is_available", True)),
            preferences=[pref],
        )
        updated_buyer = apply_buyer_purchasing_profile(db, buyer, pl, actor or buyer.profile)
        events.append({"scope": "dashboard", "event": "buyer.preferences.updated", "data": {"buyer_id": updated_buyer.id, "business_name": updated_buyer.business_name}})
        return {"status": "purchasing_profile_saved", "profile": serialize_purchasing_profile(updated_buyer)}, events

    if name == "get_incoming_farmer_proposals":
        from app.models import Proposal
        from app.api.routes_matching import serialize_proposal
        buyer_id = ctx.get("buyer_id") or (actor.buyer.id if actor and actor.buyer else None)
        if not buyer_id:
            return {"error": "No buyer profile associated with this session."}, events
        rows = db.scalars(
            select(Proposal).where(Proposal.buyer_id == buyer_id).order_by(Proposal.created_at.desc()).limit(20)
        ).all()
        return {"count": len(rows), "proposals": [serialize_proposal(p, db) for p in rows]}, events

    if name == "get_fpo_profile":
        from app.models import FPOCoordinator
        fpo_id = ctx.get("fpo_id") or (actor.coordinator.id if actor and actor.coordinator else None)
        fpo = db.get(FPOCoordinator, fpo_id) if fpo_id else None
        if not fpo:
            return {"error": "No FPO coordinator account linked to this session."}, events
        members = db.scalars(select(Farmer).where(Farmer.coordinator_id == fpo.id)).all()
        return {
            "fpo_id": fpo.id,
            "fpo_name": fpo.fpo_name,
            "district": fpo.district,
            "state": fpo.state,
            "member_farmers_count": len(members),
        }, events

    if name == "get_fpo_members":
        fpo_id = ctx.get("fpo_id") or (actor.coordinator.id if actor and actor.coordinator else None)
        if not fpo_id:
            return {"error": "No FPO account linked."}, events
        members = db.scalars(select(Farmer).where(Farmer.coordinator_id == fpo_id)).all()
        return {
            "count": len(members),
            "members": [
                {"farmer_id": f.id, "name": f.profile.full_name if f.profile else "Farmer", "village": f.village, "district": f.district}
                for f in members
            ],
        }, events

    if name == "get_collective_inventory":
        from app.api.routes_fpo import compute_collective_inventory
        fpo_id = ctx.get("fpo_id") or (actor.coordinator.id if actor and actor.coordinator else None)
        if not fpo_id:
            return {"error": "No FPO account linked."}, events
        inv = compute_collective_inventory(db, fpo_id)
        return inv, events

    if name == "submit_crop_contribution_to_fpo":
        from app.models import FPOCoordinator
        from app.api.routes_fpo import CreateContributionPayload, _serialize_contribution, create_contribution_record
        if not args.get("explicit_authorisation"):
            return {"status": "awaiting_authorisation", "message": "Obtain explicit farmer authorisation before submitting crop to FPO."}, events
        farmer = _resolve_farmer(db, actor, ctx)
        from app.config import settings
        if settings.require_farmer_verification and (farmer.verification_status or "").upper() != "VERIFIED":
            return {
                "error": f"Farmer verification required (current status: {farmer.verification_status}). Your FPO officer must approve your verification before contributing crops.",
                "verification_status": farmer.verification_status,
                "blocked_by_verification": True,
            }, events
        if not farmer.coordinator_id:
            return {"error": "Farmer is not linked to an approved FPO yet."}, events
        fpo = db.get(FPOCoordinator, farmer.coordinator_id)
        if not fpo:
            return {"error": "Linked FPO not found."}, events
        pl = CreateContributionPayload(
            fpo_id=fpo.id,
            crop_name=args["crop_name"],
            variety_name=args.get("variety_name") or args["crop_name"],
            quantity=float(args["quantity"]),
            unit=args.get("unit") if args.get("unit") in ("kg", "quintal", "tonne") else "kg",
            min_price_per_kg=float(args["min_price_per_kg"]) if args.get("min_price_per_kg") else None,
            quality_grade=args.get("quality_grade") or "Standard",
            explicit_authorisation=True,
        )
        cc = create_contribution_record(db, farmer, fpo, pl, actor)
        ctx["lot_id"] = cc.lot_id
        session.extracted_payload = ctx
        db.commit()
        ser = _serialize_contribution(cc)
        events.append({"scope": "dashboard", "event": "crop_contribution.created", "data": ser})
        return {"status": "contribution_saved", "contribution": ser}, events

    if name == "create_collective_crop_lot":
        from app.models import CollectivePool, CollectivePoolMember, FPOCoordinator
        from app.api.routes_fpo import _serialize_pool
        fpo_id = ctx.get("fpo_id") or (actor.coordinator.id if actor and actor.coordinator else None)
        fpo = db.get(FPOCoordinator, fpo_id) if fpo_id else None
        if not fpo:
            return {"error": "No FPO account linked."}, events
        lot_ids = list(args.get("lot_ids") or [])
        if not lot_ids:
            avail_lots = db.scalars(select(CropLot).where(CropLot.coordinator_id == fpo.id, CropLot.status == "confirmed")).all()
            if len(avail_lots) >= 2:
                first_cid = avail_lots[0].crop_id
                lot_ids = [l.id for l in avail_lots if l.crop_id == first_cid]
        if len(lot_ids) < 2:
            return {"error": "Need at least 2 available same-crop member lots to form a collective lot."}, events
        valid_lots = [db.get(CropLot, lid) for lid in lot_ids]
        valid_lots = [l for l in valid_lots if l and l.status not in ("sold", "reserved", "pooled")]
        if len(valid_lots) < 2:
            return {"error": "Fewer than 2 eligible unpooled lots available."}, events
        total_qty = sum((Decimal(str(l.quantity_kg)) for l in valid_lots), Decimal("0.00"))
        first = valid_lots[0]
        exp_p = Decimal(str(args["expected_price_per_kg"])) if args.get("expected_price_per_kg") else first.expected_price_per_kg
        bulk_lot = CropLot(
            farmer_id=first.farmer_id,
            coordinator_id=fpo.id,
            crop_id=first.crop_id,
            variety_name=first.variety_name,
            input_quantity=total_qty,
            input_unit="kg",
            quantity_kg=total_qty,
            village=first.village,
            district=fpo.district,
            pickup_location=f"{fpo.fpo_name} Collection Center, {fpo.district}",
            declared_quality=first.declared_quality,
            expected_price_per_kg=exp_p,
            status="confirmed",
            is_demo=False,
        )
        db.add(bulk_lot)
        db.flush()
        pool = CollectivePool(
            pool_code=generate_code("POOL"),
            coordinator_id=fpo.id,
            title=args.get("title") or f"{fpo.fpo_name} Bulk {first.variety_name}",
            crop_name=first.crop.name_en if first.crop else "Produce",
            variety_name=first.variety_name,
            total_quantity_kg=total_qty,
            bulk_lot_id=bulk_lot.id,
            expected_price_per_kg=exp_p,
            status="active",
        )
        db.add(pool)
        db.flush()
        for src_lot in valid_lots:
            qty = Decimal(str(src_lot.quantity_kg))
            share = ((qty / total_qty) * Decimal("100.00")).quantize(Decimal("0.01"))
            db.add(CollectivePoolMember(pool_id=pool.id, farmer_id=src_lot.farmer_id, source_lot_id=src_lot.id, contributed_qty_kg=qty, share_pct=share))
            src_lot.status = "pooled"
        ctx["lot_id"] = bulk_lot.id
        ctx["pool_id"] = pool.id
        session.extracted_payload = ctx
        db.commit()
        ser = _serialize_pool(pool, db)
        events.append({"scope": "dashboard", "event": "collective_lot.created", "data": ser})
        return {"status": "collective_lot_created", "pool": ser}, events

    if name == "get_member_earnings_breakdown":
        from app.models import CollectivePool
        pool_id = args.get("pool_id") or ctx.get("pool_id")
        pool = db.get(CollectivePool, pool_id) if pool_id else None
        if not pool:
            fpo_id = ctx.get("fpo_id") or (actor.coordinator.id if actor and actor.coordinator else None)
            if fpo_id:
                pool = db.scalar(select(CollectivePool).where(CollectivePool.coordinator_id == fpo_id).order_by(CollectivePool.created_at.desc()).limit(1))
        if not pool:
            return {"error": "No collective pool found."}, events
        price = Decimal(str(args.get("price_per_kg") or pool.expected_price_per_kg or 0))
        ded = Decimal(str(args.get("deductions") or 0))
        total_qty = Decimal(str(pool.total_quantity_kg))
        gross_total = (price * total_qty).quantize(Decimal("0.01"))
        net_total = max(Decimal("0.00"), gross_total - ded)
        breakdown = []
        for m in (pool.members or []):
            qty = Decimal(str(m.contributed_qty_kg))
            m_gross = (price * qty).quantize(Decimal("0.01"))
            share = (qty / total_qty) if total_qty > 0 else Decimal("0")
            m_net = (net_total * share).quantize(Decimal("0.01"))
            breakdown.append({
                "farmer_name": m.farmer.profile.full_name if (m.farmer and m.farmer.profile) else "Farmer",
                "contributed_qty_kg": float(qty),
                "share_pct": float(m.share_pct),
                "gross_earnings": float(m_gross),
                "net_earnings": float(m_net),
            })
        return {"pool_code": pool.pool_code, "price_per_kg": float(price), "gross_total": float(gross_total), "net_total": float(net_total), "members": breakdown}, events

    if name == "get_farmer_verification_status":
        from app.models import FarmerVerificationRequest
        from app.api.routes_verification import is_farmer_verified
        farmer = _resolve_farmer(db, actor, ctx)
        req = db.scalar(
            select(FarmerVerificationRequest)
            .where(FarmerVerificationRequest.farmer_id == farmer.id)
            .order_by(FarmerVerificationRequest.created_at.desc())
        )
        return {
            "verification_status": farmer.verification_status or "NOT_SUBMITTED",
            "is_verified": is_farmer_verified(farmer),
            "assigned_fpo_name": req.assigned_fpo.fpo_name if (req and req.assigned_fpo) else None,
            "decision_reason": req.decision_reason if req else "",
            "review_notes": req.review_notes if req else "",
            "can_sell_or_send_proposals": is_farmer_verified(farmer),
        }, events

    if name == "get_required_documents":
        return {
            "role": "farmer",
            "accepted_formats": ["PDF", "JPG", "PNG (max 5 MB)"],
            "aadhaar_mandatory": False,
            "land_ownership_mandatory": False,
            "documents": [
                "Pattadar passbook / land record (for owner cultivators)",
                "Tenancy/lease agreement or officer-assisted local farming evidence (for tenant farmers)",
                "Cultivation record or FPO membership document",
            ],
        }, events

    if name == "get_buyer_verification_status":
        from app.models import BuyerVerificationRequest
        from app.api.routes_verification import is_buyer_verified
        buyer = actor.buyer if (actor and actor.buyer) else (db.get(Buyer, ctx["buyer_id"]) if ctx.get("buyer_id") else None)
        if not buyer:
            return {"error": "No buyer account linked."}, events
        req = db.scalar(
            select(BuyerVerificationRequest)
            .where(BuyerVerificationRequest.buyer_id == buyer.id)
            .order_by(BuyerVerificationRequest.created_at.desc())
        )
        return {
            "verification_status": buyer.verification_status or "NOT_SUBMITTED",
            "is_verified": is_buyer_verified(buyer),
            "gstin": buyer.gst_number,
            "official_gst_checked": bool(req.official_gst_checked) if req else False,
            "official_gst_status": req.official_gst_status if req else "NOT_CHECKED",
            "decision_reason": req.decision_reason if req else "",
            "can_bid_or_negotiate": is_buyer_verified(buyer),
        }, events

    if name == "get_required_business_documents":
        return {
            "role": "buyer",
            "accepted_formats": ["PDF", "JPG", "PNG (max 5 MB)"],
            "policy_note": "GST verification is this marketplace's onboarding policy for the GST-registered commercial buyer category.",
            "documents": [
                "Valid 15-character GSTIN matching legal business name",
                "GST Registration Certificate (PDF/JPG/PNG)",
            ],
        }, events

    return {"error": f"Unknown tool '{name}'."}, events
