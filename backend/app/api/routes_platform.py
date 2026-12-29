"""Market prices, notifications, complaints, admin analytics, voice AI, and telephony routes."""

from __future__ import annotations

import csv
import io
import json
import secrets
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, engine, get_db
from app.integrations.telephony import get_telephony_provider
from app.integrations.voice_ai import run_agent_turn_with_tools, mint_livekit_token, synthesize_speech, transcribe_audio
from app.models import (
    Auction,
    AuditLog,
    Bid,
    Buyer,
    CallEvent,
    CallRecord,
    Complaint,
    Crop,
    CropLot,
    Deal,
    Farmer,
    MarketPrice,
    Notification,
    Profile,
    VoiceSession,
)
from app.schemas import (
    ComplaintCreate,
    ComplaintUpdate,
    SimulateCallRequest,
    TTSRequest,
    VoiceDemoTurnRequest,
    VoiceTokenRequest,
)
from app.security.auth import (
    get_current_profile,
    get_optional_profile,
    require_roles,
    verify_voice_service_or_user,
    verify_webhook_signature,
)
from app.seed import seed_database
from app.services.auction_engine import (
    generate_code,
    invite_matched_buyers,
    log_audit,
    rank_auction_bids,
    select_winning_bid_atomic,
)
from app.services.ws_manager import ws_manager
from app.utils.domain import calculate_bid_totals, convert_to_kg, utc_now

router = APIRouter(prefix="/api", tags=["Platform, Voice & Telephony"])


# ---------------- Public Status & Market Prices ----------------
@router.get("/system/status")
def system_status():
    return {
        "app": settings.app_name,
        "env": settings.app_env,
        "integrations": settings.public_integration_status(),
        "timestamp": utc_now().isoformat(),
    }


@router.get("/market-prices")
def get_market_prices(
    crop: str | None = Query(default=None),
    district: str | None = Query(default=None),
    variety: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = select(MarketPrice)
    if crop:
        q = q.where(MarketPrice.crop_name.ilike(f"%{crop.strip()}%"))
    if district:
        q = q.where(MarketPrice.district.ilike(f"%{district.strip()}%"))
    if variety:
        q = q.where(MarketPrice.variety.ilike(f"%{variety.strip()}%"))
    rows = db.scalars(q.order_by(MarketPrice.observation_date.asc())).all()
    is_sample = any(r.is_sample_data for r in rows) if rows else True
    last_updated = max((r.fetched_at for r in rows), default=utc_now()).isoformat()
    return {
        "is_sample_data": is_sample,
        "source_label": (
            "Clearly Labelled Sample Data — Live Agmarknet/eNAM API key not configured"
            if is_sample
            else "Authorized Live Market Feed"
        ),
        "last_updated": last_updated,
        "records": [
            {
                "id": r.id,
                "crop_name": r.crop_name,
                "variety": r.variety,
                "market_name": r.market_name,
                "district": r.district,
                "state": r.state,
                "min_price_per_kg": float(r.min_price_per_kg),
                "max_price_per_kg": float(r.max_price_per_kg),
                "modal_price_per_kg": float(r.modal_price_per_kg),
                "observation_date": r.observation_date.isoformat(),
                "data_source": r.data_source,
                "is_sample_data": r.is_sample_data,
            }
            for r in rows
        ],
    }


# ---------------- Notifications ----------------
@router.get("/notifications")
def list_notifications(profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Notification)
        .where(Notification.profile_id == profile.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "related_entity_type": n.related_entity_type,
            "related_entity_id": n.related_entity_id,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    profile: Profile = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    n = db.get(Notification, notification_id)
    if not n or n.profile_id != profile.id:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


# ---------------- Complaints ----------------
@router.get("/complaints")
def list_complaints(profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    q = select(Complaint)
    if profile.role.name != "admin":
        q = q.where(Complaint.reporter_id == profile.id)
    rows = db.scalars(q.order_by(Complaint.created_at.desc())).all()
    return [
        {
            "id": c.id,
            "reporter_id": c.reporter_id,
            "deal_id": c.deal_id,
            "category": c.category,
            "subject": c.subject,
            "description": c.description,
            "status": c.status,
            "resolution_notes": c.resolution_notes,
            "created_at": c.created_at.isoformat(),
        }
        for c in rows
    ]


@router.post("/complaints", status_code=status.HTTP_201_CREATED)
def create_complaint(payload: ComplaintCreate, profile: Profile = Depends(get_current_profile), db: Session = Depends(get_db)):
    c = Complaint(
        reporter_id=profile.id,
        deal_id=payload.deal_id,
        category=payload.category,
        subject=payload.subject,
        description=payload.description,
        status="open",
    )
    db.add(c)
    log_audit(db, "complaint.create", "complaint", c.id, profile, {"category": payload.category})
    db.commit()
    return {"id": c.id, "status": c.status, "subject": c.subject}


@router.patch("/complaints/{complaint_id}")
def update_complaint(
    complaint_id: str,
    payload: ComplaintUpdate,
    admin: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    c = db.get(Complaint, complaint_id)
    if not c:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    c.status = payload.status
    c.resolution_notes = payload.resolution_notes
    c.assigned_admin_id = admin.id
    log_audit(db, "complaint.update", "complaint", c.id, admin, {"status": payload.status})
    db.commit()
    return {"id": c.id, "status": c.status, "resolution_notes": c.resolution_notes}


# ---------------- Admin Analytics, Calls, Audit, Export ----------------
@router.get("/admin/analytics")
def admin_analytics(admin: Profile = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    farmers_count = db.scalar(select(func.count(Farmer.id))) or 0
    verified_buyers = db.scalar(select(func.count(Buyer.id)).where(Buyer.verification_status.in_(["VERIFIED", "approved"]))) or 0
    pending_buyers = db.scalar(select(func.count(Buyer.id)).where(Buyer.verification_status.in_(["PENDING_VERIFICATION", "UNDER_REVIEW", "pending"]))) or 0
    active_auctions = db.scalar(
        select(func.count(Auction.id)).where(
            Auction.status.in_(["OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"])
        )
    ) or 0
    bids_count = db.scalar(select(func.count(Bid.id))) or 0
    completed_deals = db.scalar(select(func.count(Deal.id)).where(Deal.status == "COMPLETED")) or 0
    pending_inspections = db.scalar(
        select(func.count(Deal.id)).where(Deal.status.in_(["CONDITIONALLY_CONFIRMED", "INSPECTION_PENDING", "RENEGOTIATION_REQUIRED"]))
    ) or 0
    dispute_count = db.scalar(select(func.count(Deal.id)).where(Deal.status == "DISPUTED")) or 0
    open_complaints = db.scalar(select(func.count(Complaint.id)).where(Complaint.status.in_(["open", "investigating"]))) or 0
    calls_count = db.scalar(select(func.count(CallRecord.id))) or 0

    # Breakdown by auction status
    status_rows = db.execute(select(Auction.status, func.count(Auction.id)).group_by(Auction.status)).all()
    auctions_by_status = [{"status": s, "count": int(cnt)} for s, cnt in status_rows]

    # Breakdown by crop
    crop_rows = db.execute(
        select(Crop.name_en, func.sum(CropLot.quantity_kg))
        .join(CropLot, CropLot.crop_id == Crop.id)
        .group_by(Crop.name_en)
    ).all()
    volume_by_crop = [{"crop": name, "quantity_kg": float(qty or 0)} for name, qty in crop_rows]

    return {
        "kpis": {
            "registered_farmers": int(farmers_count),
            "verified_buyers": int(verified_buyers),
            "pending_buyers": int(pending_buyers),
            "active_auctions": int(active_auctions),
            "bids_received": int(bids_count),
            "completed_deals": int(completed_deals),
            "pending_inspections": int(pending_inspections),
            "payment_delays": 0,
            "dispute_count": int(dispute_count),
            "open_complaints": int(open_complaints),
            "total_calls": int(calls_count),
        },
        "auctions_by_status": auctions_by_status,
        "volume_by_crop": volume_by_crop,
        "integrations": settings.public_integration_status(),
    }


@router.get("/admin/calls")
def admin_list_calls(admin: Profile = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    rows = db.scalars(select(CallRecord).order_by(CallRecord.created_at.desc()).limit(100)).all()
    return [
        {
            "id": c.id,
            "provider": c.provider,
            "provider_call_sid": c.provider_call_sid,
            "direction": c.direction,
            "participant_role": c.participant_role,
            "auction_id": c.auction_id,
            "deal_id": c.deal_id,
            "status": c.status,
            "duration_seconds": c.duration_seconds,
            "is_simulated": c.is_simulated,
            "events_count": len(c.events or []),
            "metadata": c.metadata_json,
            "created_at": c.created_at.isoformat(),
        }
        for c in rows
    ]


@router.get("/admin/audit-logs")
def admin_audit_logs(admin: Profile = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)).all()
    return [
        {
            "id": a.id,
            "actor_role": a.actor_role,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "details": a.details,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/admin/export/{entity}.csv")
def export_csv(entity: str, admin: Profile = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    buf = io.StringIO()
    writer = csv.writer(buf)
    if entity == "deals":
        writer.writerow(["Token", "Status", "Crop", "Variety", "Qty_kg", "Price_per_kg", "Gross", "Transport", "Net", "Payment_Method"])
        for d in db.scalars(select(Deal).order_by(Deal.created_at.desc())).all():
            writer.writerow([d.deal_token_code, d.status, d.lot.crop.name_en, d.lot.variety_name, d.agreed_quantity_kg, d.agreed_price_per_kg, d.gross_amount, d.transport_deduction, d.net_amount, d.payment_method])
    elif entity == "auctions":
        writer.writerow(["Code", "Status", "Round", "Crop", "Variety", "Qty_kg", "Deadline"])
        for a in db.scalars(select(Auction).order_by(Auction.created_at.desc())).all():
            writer.writerow([a.auction_code, a.status, a.auction_round, a.lot.crop.name_en, a.lot.variety_name, a.lot.quantity_kg, a.deadline_at.isoformat()])
    else:
        raise HTTPException(status_code=400, detail="Supported CSV exports: deals, auctions")
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="rythusaarathi_{entity}.csv"'},
    )


@router.post("/admin/demo/reset")
def reset_demo_data(admin: Profile = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if not settings.is_dev:
        raise HTTPException(status_code=403, detail="Demo reset is disabled outside development mode.")
    db.close()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as fresh:
        seed_database(fresh, force=True)
    return {"status": "reset_complete", "message": "Database reset to clean demo seed dataset."}


# ---------------- Voice AI & Demo Endpoints ----------------
@router.post("/voice/token")
def create_voice_token(
    payload: VoiceTokenRequest,
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    room = f"rs-{payload.agent_role}-{secrets.token_hex(4)}"
    identity = f"{payload.agent_role}-{profile.id[:8] if profile else secrets.token_hex(3)}"
    tok = mint_livekit_token(room, identity, {"role": payload.agent_role, "language": payload.language})
    sess = VoiceSession(
        session_code=generate_code("VS"),
        profile_id=profile.id if profile else None,
        agent_role=payload.agent_role,
        language=payload.language,
        channel="browser_demo",
        provider_mode=tok["mode"],
        livekit_room=room,
        status="active",
    )
    db.add(sess)
    db.commit()
    return {**tok, "session_id": sess.id, "session_code": sess.session_code}


@router.post("/voice/demo/turn")
async def voice_demo_turn(
    payload: VoiceDemoTurnRequest,
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    sess = db.get(VoiceSession, payload.session_id) if payload.session_id else None
    if not sess:
        sess = VoiceSession(
            session_code=generate_code("VS"),
            profile_id=profile.id if profile else None,
            agent_role=payload.agent_role,
            language=payload.language,
            channel="browser_demo",
            provider_mode="live_gemini" if settings.gemini_configured else "simulation",
            extracted_payload=payload.context or {},
            transcript=[],
        )
        db.add(sess)
        db.flush()

    merged_ctx = {**(sess.extracted_payload or {}), **(payload.context or {})}
    sess.extracted_payload = merged_ctx
    db.flush()
    result = await run_agent_turn_with_tools(payload.message, sess, db, profile)
    result.pop("ws_events", None)
    return {"session_id": sess.id, "session_code": sess.session_code, **result}


@router.post("/voice/tts")
async def voice_tts(payload: TTSRequest):
    return await synthesize_speech(payload.text, payload.language_code)


@router.post("/voice/stt")
async def voice_stt(file: UploadFile = File(...), language_code: str = "te-IN"):
    raw = await file.read()
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio exceeds 8 MB limit.")
    return await transcribe_audio(raw, file.filename or "audio.webm", file.content_type or "audio/webm", language_code)


# ---------------- Structured Voice Agent Tool Endpoints ----------------
@router.post("/voice/tools/create-lot")
async def tool_create_lot(
    body: dict,
    auth: tuple[bool, Profile | None] = Depends(verify_voice_service_or_user),
    db: Session = Depends(get_db),
):
    _is_svc, actor = auth
    farmer_id = body.get("farmer_id")
    farmer = db.get(Farmer, farmer_id) if farmer_id else (actor.farmer if actor and actor.farmer else db.scalar(select(Farmer).limit(1)))
    if not farmer:
        raise HTTPException(status_code=404, detail="Farmer not found.")
    crop_slug = (body.get("crop_slug") or "chilli").lower()
    crop = db.scalar(select(Crop).where(Crop.slug == crop_slug)) or db.scalar(select(Crop).limit(1))
    qty_kg = convert_to_kg(body.get("input_quantity", 20), body.get("input_unit", "quintal"))
    lot = CropLot(
        farmer_id=farmer.id,
        crop_id=crop.id,
        variety_name=body.get("variety_name") or "Teja (S17)",
        input_quantity=Decimal(str(body.get("input_quantity", 20))),
        input_unit=body.get("input_unit", "quintal"),
        quantity_kg=qty_kg,
        village=body.get("village") or farmer.village,
        district=body.get("district") or farmer.district,
        pickup_location=body.get("pickup_location") or farmer.default_pickup_location or farmer.village,
        expected_price_per_kg=Decimal(str(body["expected_price_per_kg"])) if body.get("expected_price_per_kg") else None,
        status="in_auction",
    )
    db.add(lot)
    db.flush()
    auction = Auction(
        auction_code=generate_code("AUC"),
        lot_id=lot.id,
        farmer_id=farmer.id,
        status="OPEN",
        max_buyers=settings.auction_max_buyers,
        deadline_at=utc_now() + timedelta(hours=settings.auction_default_duration_hours),
    )
    db.add(auction)
    db.flush()
    matched = invite_matched_buyers(db, auction)
    if matched:
        auction.status = "COLLECTING_BIDS"
    db.commit()
    await ws_manager.broadcast_auction(auction.id, "voice_lot_created", {"lot_id": lot.id, "matched_buyers": len(matched)})
    return {
        "lot_id": lot.id,
        "auction_id": auction.id,
        "auction_code": auction.auction_code,
        "quantity_kg": float(qty_kg),
        "matched_buyers_count": len(matched),
        "matched_buyers": [{"name": p.buyer.business_name, "score": float(p.match_score)} for p in matched],
    }


@router.get("/voice/tools/get-offers/{auction_id}")
def tool_get_offers(
    auction_id: str,
    auth: tuple[bool, Profile | None] = Depends(verify_voice_service_or_user),
    db: Session = Depends(get_db),
):
    auction = db.get(Auction, auction_id)
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    return {"auction_code": auction.auction_code, "rankings": rank_auction_bids(db, auction, "farmer")}


@router.post("/voice/tools/submit-bid")
async def tool_submit_bid(
    body: dict,
    auth: tuple[bool, Profile | None] = Depends(verify_voice_service_or_user),
    db: Session = Depends(get_db),
):
    auction = db.get(Auction, body.get("auction_id"))
    buyer = db.get(Buyer, body.get("buyer_id"))
    if not auction or not buyer:
        raise HTTPException(status_code=404, detail="Auction or buyer not found.")
    if settings.require_buyer_verification and (buyer.verification_status or "").upper() != "VERIFIED":
        raise HTTPException(status_code=403, detail="Only verified buyers can submit bids.")
    gross, net = calculate_bid_totals(
        body["offered_price_per_kg"],
        auction.lot.quantity_kg,
        body.get("transport_deduction", 0),
        body.get("other_deductions", 0),
    )
    bid = Bid(
        auction_id=auction.id,
        buyer_id=buyer.id,
        round_number=auction.auction_round,
        offered_price_per_kg=Decimal(str(body["offered_price_per_kg"])),
        quantity_kg=auction.lot.quantity_kg,
        transport_deduction=Decimal(str(body.get("transport_deduction", 0))),
        other_deductions=Decimal(str(body.get("other_deductions", 0))),
        gross_amount=gross,
        net_amount=net,
        payment_method=body.get("payment_method", "Bank Transfer / NEFT"),
        payment_deadline_hours=int(body.get("payment_deadline_hours", 48)),
        expires_at=utc_now() + timedelta(hours=12),
        status="active",
        source_channel="voice_agent",
    )
    db.add(bid)
    db.commit()
    await ws_manager.broadcast_auction(auction.id, "bid_submitted", {"net_amount": float(net), "channel": "voice_agent"})
    return {"bid_id": bid.id, "gross_amount": float(gross), "net_amount": float(net)}


@router.post("/voice/tools/select-offer")
async def tool_select_offer(
    body: dict,
    auth: tuple[bool, Profile | None] = Depends(verify_voice_service_or_user),
    db: Session = Depends(get_db),
):
    _is_svc, actor = auth
    auction = db.get(Auction, body.get("auction_id"))
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    deal = select_winning_bid_atomic(
        db,
        auction,
        bid_id=body.get("bid_id"),
        reject_all=bool(body.get("reject_all", False)),
        actor=actor,
        reason="Selected via voice agent confirmation",
    )
    return {"deal_id": deal.id if deal else None, "deal_token_code": deal.deal_token_code if deal else None}


# ---------------- Telephony Webhooks & Simulation ----------------
@router.post("/telephony/simulate-call", status_code=status.HTTP_201_CREATED)
async def simulate_call(
    payload: SimulateCallRequest,
    profile: Profile = Depends(require_roles("admin", "farmer", "buyer")),
    db: Session = Depends(get_db),
):
    tel = get_telephony_provider()
    res = await tel.initiate_outbound_call("99990XXXXX", "https://example.invalid/callback", {"notes": payload.notes})
    call = CallRecord(
        provider=res["provider"],
        provider_call_sid=res["provider_call_sid"],
        direction="conference" if payload.participant_role == "conference" else "outbound",
        participant_profile_id=payload.participant_profile_id or profile.id,
        participant_role=payload.participant_role,
        auction_id=payload.auction_id,
        deal_id=payload.deal_id,
        status=res["status"],
        is_simulated=res["is_simulated"],
        metadata_json={"notes": payload.notes, "notice": res.get("notice")},
    )
    db.add(call)
    log_audit(db, "telephony.simulate_call", "call", call.id, profile, {"provider": res["provider"], "simulated": res["is_simulated"]})
    db.commit()
    await ws_manager.broadcast_dashboard("call_status_updated", {"call_id": call.id, "status": call.status, "is_simulated": call.is_simulated})
    return {
        "call_id": call.id,
        "provider_call_sid": call.provider_call_sid,
        "status": call.status,
        "is_simulated": call.is_simulated,
        "notice": res.get("notice", "Simulated call recorded locally. No real phone call was placed."),
    }


@router.post("/telephony/webhook/{provider}")
async def telephony_webhook(
    provider: str,
    request: Request,
    x_webhook_signature: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    if not verify_webhook_signature(raw_body, x_webhook_signature, settings.telephony_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Malformed webhook JSON.") from exc

    event_id = str(data.get("event_id") or "")
    if not event_id:
        raise HTTPException(status_code=422, detail="event_id is required for idempotent webhook processing.")

    # Idempotency check
    existing = db.scalar(select(CallEvent).where(CallEvent.event_id == event_id))
    if existing:
        return {"status": "duplicate_ignored", "event_id": event_id}

    call_sid = data.get("call_sid")
    call = db.scalar(select(CallRecord).where(CallRecord.provider_call_sid == call_sid)) if call_sid else None
    evt = CallEvent(
        call_id=call.id if call else None,
        provider=provider,
        event_id=event_id,
        event_type=str(data.get("event_type", "status_update")),
        payload=data,
    )
    db.add(evt)
    if call and data.get("call_status"):
        call.status = str(data["call_status"])
        if data.get("duration_seconds") is not None:
            call.duration_seconds = int(data["duration_seconds"])
    db.commit()
    if call:
        await ws_manager.broadcast_dashboard("call_status_updated", {"call_id": call.id, "status": call.status})
    return {"status": "processed", "event_id": event_id}
