"""RythuSaarathi AI Real Conversational Voice Broker API routes.
Supports persistent farmer identity, session restoration, offline bid event queue,
contextual resumption greeting, real audio STT/TTS, and LiveKit 3-way rooms.
"""

from __future__ import annotations

import secrets
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.integrations.voice_ai import (
    mint_livekit_token,
    run_agent_turn_with_tools,
    synthesize_speech,
    transcribe_audio,
)
from app.models import Auction, Buyer, Deal, Farmer, Profile, VoiceSession
from app.security.auth import get_optional_profile
from app.services.auction_engine import generate_code, rank_auction_bids
from app.services.ws_manager import ws_manager
from app.utils.domain import utc_now

router = APIRouter(prefix="/api/voice", tags=["RythuSaarathi AI Voice Broker"])


class CreateVoiceSessionReq(BaseModel):
    agent_role: Literal["farmer", "buyer", "deal", "fpo"] = "farmer"
    language: Literal["te", "en"] = "te"
    mode: Literal["demo", "live"] = "live"
    farmer_id: str | None = None
    fpo_id: str | None = None
    auction_id: str | None = None
    buyer_id: str | None = None
    deal_id: str | None = None
    speak_greeting: bool = True
    resume_if_active: bool = True
    force_new: bool = False


class ConverseReq(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=2000)
    with_tts: bool = True
    language: Literal["te", "en"] | None = None


class UpdateLanguageReq(BaseModel):
    language: Literal["te", "en"]


class ConferenceTokenReq(BaseModel):
    deal_id: str
    role: Literal["farmer", "buyer", "ai_broker", "observer"] = "farmer"
    display_name: str | None = None


async def _emit_ws_events(events: list[dict[str, Any]]) -> None:
    for ev in events:
        if ev.get("scope") == "auction" and ev.get("auction_id"):
            await ws_manager.broadcast_auction(ev["auction_id"], ev["event"], ev.get("data", {}))
        else:
            await ws_manager.broadcast_dashboard(ev["event"], ev.get("data", {}))


def _serialize_session_bundle(sess: VoiceSession, db: Session) -> dict[str, Any]:
    ctx = dict(sess.extracted_payload or {})
    auction_id = sess.active_auction_id or ctx.get("auction_id")
    auction_data = None
    deal_data = None
    if auction_id:
        auc = db.get(Auction, auction_id)
        if auc:
            ranks = rank_auction_bids(db, auc, "farmer")
            deal = db.scalar(select(Deal).where(Deal.auction_id == auc.id))
            auction_data = {
                "id": auc.id,
                "auction_code": auc.auction_code,
                "status": auc.status,
                "round": auc.auction_round,
                "matched_buyers": [
                    {
                        "buyer_id": p.buyer_id,
                        "name": p.buyer.business_name,
                        "city": p.buyer.city,
                        "score": float(p.match_score),
                        "status": p.invitation_status,
                    }
                    for p in auc.participants
                ],
                "rankings": ranks,
            }
            if deal:
                deal_data = {
                    "id": deal.id,
                    "deal_token_code": deal.deal_token_code,
                    "status": deal.status,
                    "net_amount": float(deal.net_amount),
                    "buyer_name": deal.buyer.business_name,
                    "farmer_confirmed": bool(deal.farmer_confirmed_at),
                    "buyer_confirmed": bool(deal.buyer_confirmed_at),
                }
    # Live dynamic registered buyer recommendations & diagnostics for confirmed lot
    recommendations_data = None
    lot_id = ctx.get("lot_id")
    if lot_id:
        from app.models import CropLot
        from app.services.matching_engine import match_registered_buyers_detailed
        lot_obj = db.get(CropLot, lot_id)
        if lot_obj:
            rec_raw = match_registered_buyers_detailed(db, lot_obj, only_approved=False, max_results=10)
            rec_raw.pop("_matched_with_orm", None)
            recommendations_data = rec_raw
            # Keep extracted payload crop/variety honest with authoritative DB lot
            if lot_obj.crop:
                ctx["crop_name"] = lot_obj.crop.name_en
                ctx["crop_slug"] = lot_obj.crop.slug
                ctx["variety_name"] = lot_obj.variety_name

    return {
        "session_id": sess.id,
        "session_code": sess.session_code,
        "farmer_id": sess.farmer_id or ctx.get("farmer_id"),
        "buyer_id": sess.buyer_id or ctx.get("buyer_id"),
        "fpo_id": getattr(sess, "fpo_id", None) or ctx.get("fpo_id"),
        "active_auction_id": auction_id,
        "agent_role": sess.agent_role,
        "language": sess.language,
        "channel": sess.channel,
        "status": sess.status,
        "workflow_stage": sess.workflow_stage,
        "conversation_summary": sess.conversation_summary,
        "room": sess.livekit_room,
        "extracted": ctx,
        "transcript": sess.transcript or [],
        "unread_events": sess.unread_events or [],
        "auction": auction_data,
        "recommendations": recommendations_data,
        "deal": deal_data,
        "last_activity_at": sess.last_activity_at.isoformat() if sess.last_activity_at else None,
        "integrations": settings.public_integration_status(),
    }


def _build_contextual_greeting(sess: VoiceSession, bundle: dict[str, Any]) -> str:
    lang = sess.language
    ctx = bundle["extracted"]
    auc = bundle.get("auction")
    deal = bundle.get("deal")
    unread = bundle.get("unread_events") or []

    # Returning farmer with a confirmed/selected deal
    if deal:
        return (
            f"మళ్ళీ స్వాగతం! మీ {deal['deal_token_code']} ఒప్పందం {deal['buyer_name']} తో ₹{deal['net_amount']:,.0f} నికర ధర వద్ద ప్రస్తుతం {deal['status'].replace('_', ' ')} దశలో ఉంది."
            if lang == "te"
            else f"Welcome back! Your deal {deal['deal_token_code']} with {deal['buyer_name']} for ₹{deal['net_amount']:,.0f} net is currently {deal['status'].replace('_', ' ')}."
        )

    # Returning farmer with active auction & genuine bids
    if auc and auc["rankings"]:
        top = auc["rankings"][0]
        cnt = len(auc["rankings"])
        unread_hint = " కొత్తగా వచ్చిన ధర వివరాలు ఉన్నాయి." if (unread and lang == "te") else (" There are new bid updates since you were away." if unread else "")
        return (
            f"మళ్ళీ స్వాగతం! మీరు ఇంతకుముందు {ctx.get('village', 'మీ ప్రాంతం')}లో {float(ctx.get('quantity_kg') or 0):,.0f} కిలోల {ctx.get('variety_name') or ctx.get('crop_name') or 'పంట'} వేలానికి పెట్టారు. ఇప్పటివరకు {cnt} ధరలు వచ్చాయి. అత్యధిక నికర ఆఫర్ కిలోకి ₹{top['offered_price_per_kg']:,.0f} (నికరంగా ₹{top['net_amount']:,.0f}).{unread_hint} వివరాలు పోల్చి చెప్పమంటారా?"
            if lang == "te"
            else f"Welcome back! Your auction {auc['auction_code']} for {float(ctx.get('quantity_kg') or 0):,.0f} kg {ctx.get('variety_name') or ctx.get('crop_name') or 'crop'} has {cnt} offer(s). The best net offer is ₹{top['net_amount']:,.0f} (₹{top['offered_price_per_kg']:,.0f}/kg before deductions).{unread_hint} Would you like me to compare them?"
        )

    if auc:
        return (
            f"మళ్ళీ స్వాగతం! మీ {auc['auction_code']} వేలం {len(auc['matched_buyers'])} కొనుగోలుదారులతో ఇంకా తెరిచి ఉంది. కొత్త ధరలు ఇంకా రాలేదు. అవి రాగానే మీకు తెలియజేస్తాను."
            if lang == "te"
            else f"Welcome back! Your auction {auc['auction_code']} is still open with {len(auc['matched_buyers'])} invited buyer(s), waiting for bids."
        )

    # Interrupted intake before confirmation — ask ONLY for missing fields!
    if ctx.get("crop_name") or ctx.get("quantity_kg") or ctx.get("village"):
        missing_te, missing_en = [], []
        if not ctx.get("crop_name"):
            missing_te.append("పంట పేరు"); missing_en.append("crop name")
        if not ctx.get("quantity_kg"):
            missing_te.append("పరిమాణం"); missing_en.append("quantity")
        if not ctx.get("village"):
            missing_te.append("గ్రామం/ప్రాంతం"); missing_en.append("location")
        if not ctx.get("expected_price_per_kg"):
            missing_te.append("ఆశిస్తున్న ధర"); missing_en.append("expected price per kg")
        if missing_en:
            return (
                f"మళ్ళీ స్వాగతం! ఇంతకుముందు మీరు {ctx.get('variety_name') or ctx.get('crop_name') or ''} వివరాలు చెప్పారు. దయచేసి మిగిలిన {', '.join(missing_te)} చెప్పండి."
                if lang == "te"
                else f"Welcome back! I saved your previous details ({ctx.get('variety_name') or ctx.get('crop_name') or 'crop'}). Please share the missing {', '.join(missing_en)}."
            )
        return (
            f"మళ్ళీ స్వాగతం! {ctx.get('village')} నుండి {float(ctx.get('quantity_kg') or 0):,.0f} కిలోల {ctx.get('variety_name') or ctx.get('crop_name')}, కిలోకి ₹{ctx.get('expected_price_per_kg')}. ఈ వివరాలతో వేలం ప్రారంభించమంటారా?"
            if lang == "te"
            else f"Welcome back! I have {float(ctx.get('quantity_kg') or 0):,.0f} kg of {ctx.get('variety_name') or ctx.get('crop_name')} from {ctx.get('village')} at ₹{ctx.get('expected_price_per_kg')}/kg. Ready to confirm and start bidding?"
        )

    return (
        "నమస్కారం! నేను మీ రైతుసారథి ఏఐ వ్యవసాయ సహాయకుడిని. మీరు ఏ పంటను అమ్మాలనుకుంటున్నారు?"
        if lang == "te"
        else "Hello! I am RythuSaarathi AI, your voice auction broker. Which crop would you like to sell today?"
    )


def _initial_greeting(role: str, language: str, ctx: dict[str, Any], db: Session | None = None) -> str:
    if role == "fpo":
        fpo_name = ctx.get("fpo_name") or "FPO"
        if db is not None and ctx.get("fpo_id"):
            from app.api.routes_fpo import compute_collective_inventory
            inv = compute_collective_inventory(db, ctx["fpo_id"])
            if inv["total_available_kg"] > 0:
                return (
                    f"నమస్కారం! {fpo_name} AI వాయిస్ బ్రోకర్‌కు స్వాగతం. ప్రస్తుతం {inv['unique_contributing_farmers']} మంది రైతుల నుంచి మొత్తం {inv['total_available_kg']:,.0f} కిలోల పంట అందుబాటులో ఉంది. కొనుగోలుదారులను వెతకమంటారా?"
                    if language == "te"
                    else f"Welcome to {fpo_name} AI Voice Broker! You currently have {inv['total_available_kg']:,.0f} kg of authorised inventory from {inv['unique_contributing_farmers']} farmer(s). Would you like me to match registered buyers or check bids?"
                )
        return (
            f"నమస్కారం! {fpo_name} AI వాయిస్ బ్రోకర్‌కు స్వాగతం. మీ FPO వద్ద ఉన్న సామూహిక పంట వివరాలను లేదా బయ్యర్ మ్యాచింగ్ గురించి అడగండి."
            if language == "te"
            else f"Welcome to {fpo_name} AI Voice Broker! Ask about your collective inventory, pool member lots, match registered buyers, or review bids."
        )
    if role == "buyer":
        crop = ctx.get("lot_summary")
        if not crop and db is not None and ctx.get("buyer_id"):
            from app.models import Proposal
            latest_prop = db.scalar(
                select(Proposal)
                .where(Proposal.buyer_id == ctx["buyer_id"], Proposal.status.in_(["sent", "viewed"]))
                .order_by(desc(Proposal.created_at))
                .limit(1)
            )
            if latest_prop and latest_prop.lot:
                lot = latest_prop.lot
                return (
                    f"నమస్కారం! మీ కొనుగోలు అవసరాలకు సరిపోయే రైతు ప్రతిపాదన వచ్చింది. రైతు దగ్గర {float(lot.quantity_kg):,.0f} కిలోల {lot.variety_name} ({lot.crop.name_en}) ఉంది. మీరు ధర ఇవ్వాలనుకుంటున్నారా?"
                    if language == "te"
                    else f"Hello! You have an incoming farmer proposal matching your requirements: {float(lot.quantity_kg):,.0f} kg of {lot.variety_name} ({lot.crop.name_en}) in {lot.village}. Would you like to submit an offer?"
                )
            return (
                "నమస్కారం! నేను రైతుసారథి ఏఐ బయ్యర్ సహాయకుడిని. మీకు ఏ పంట, ఎంత పరిమాణం, ఎంత ధర వరకు కావాలో చెప్పండి — నేను మీ కొనుగోలు ప్రొఫైల్‌లో సేవ్ చేస్తాను."
                if language == "te"
                else "Hello! I am RythuSaarathi AI for buyers. Tell me which crop, variety, quantity, region, and maximum price you want to purchase, and I will save it to your profile."
            )
        crop = crop or "crop lot"
        return (
            f"నమస్కారం! నేను రైతుసారథి ఏఐ వాయిస్ బ్రోకర్‌ని. {crop} వేలం కోసం అందుబాటులో ఉంది. మీరు కిలోకి ఎంత ధరకు కొనుగోలు చేయగలరు?"
            if language == "te"
            else f"Hello! I am RythuSaarathi AI calling regarding {crop}. What price per kilogram can you offer?"
        )
    if role == "deal":
        tok = ctx.get("deal_token_code") or "deal"
        return (
            f"నమస్కారం! రైతుసారథి ఏఐ మూడు-మార్గాల కాన్ఫరెన్స్‌కు స్వాగతం ({tok}). ఇది భౌతిక నాణ్యత తనిఖీకి లోబడి ఉంటుంది. ముందుగా రైతుగారు ధర మరియు నిబంధనలను నిర్ధారిస్తారా?"
            if language == "te"
            else f"Welcome to the RythuSaarathi AI 3-way conference for {tok}. This agreement is conditional on physical quality inspection. Farmer, do you confirm the agreed price and terms?"
        )
    return (
        "నమస్కారం! నేను మీ రైతుసారథి ఏఐ వ్యవసాయ సహాయకుడిని. మీరు ఏ పంటను అమ్మాలనుకుంటున్నారు?"
        if language == "te"
        else "Hello! I am RythuSaarathi AI, your voice auction broker. Which crop would you like to sell today?"
    )


def _find_active_farmer_session(
    db: Session,
    profile: Profile | None,
    farmer_id: str | None,
    session_id: str | None,
) -> VoiceSession | None:
    if session_id:
        s = db.get(VoiceSession, session_id)
        if s:
            # Strict farmer isolation if user is authenticated as a farmer
            if profile and profile.farmer and s.farmer_id and s.farmer_id != profile.farmer.id:
                return None
            return s
    target_farmer_id = (profile.farmer.id if (profile and profile.farmer) else None) or farmer_id
    if target_farmer_id:
        return db.scalar(
            select(VoiceSession)
            .where(VoiceSession.agent_role == "farmer", VoiceSession.farmer_id == target_farmer_id, VoiceSession.status.in_(["active", "paused"]))
            .order_by(desc(VoiceSession.last_activity_at), desc(VoiceSession.started_at))
            .limit(1)
        )
    if profile:
        return db.scalar(
            select(VoiceSession)
            .where(VoiceSession.agent_role == "farmer", VoiceSession.profile_id == profile.id, VoiceSession.status.in_(["active", "paused"]))
            .order_by(desc(VoiceSession.last_activity_at), desc(VoiceSession.started_at))
            .limit(1)
        )
    return None


@router.get("/farmer/active-session")
async def get_active_farmer_session(
    farmer_id: str | None = Query(default=None),
    session_id: str | None = Query(default=None),
    speak_resume: bool = Query(default=False),
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    sess = _find_active_farmer_session(db, profile, farmer_id, session_id)
    if not sess:
        return {"found": False, "session": None}
    bundle = _serialize_session_bundle(sess, db)
    resume_greeting = _build_contextual_greeting(sess, bundle)
    tts = await synthesize_speech(resume_greeting, "te-IN" if sess.language == "te" else "en-IN") if speak_resume else {"audio_base64": None, "engine": "skipped"}
    return {
        "found": True,
        "resumed": True,
        "resume_greeting": resume_greeting,
        "tts": tts,
        **bundle,
    }


@router.get("/buyer/active-session")
async def get_active_buyer_session(
    buyer_id: str | None = Query(default=None),
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    from app.models import Proposal
    from app.api.routes_matching import serialize_proposal, serialize_purchasing_profile
    target_buyer_id = (profile.buyer.id if (profile and profile.buyer) else None) or buyer_id
    if not target_buyer_id:
        return {"found": False, "proposals": []}
    buyer = db.get(Buyer, target_buyer_id)
    if not buyer:
        return {"found": False, "proposals": []}
    sess = db.scalar(
        select(VoiceSession)
        .where(VoiceSession.agent_role == "buyer", VoiceSession.buyer_id == buyer.id)
        .order_by(desc(VoiceSession.last_activity_at), desc(VoiceSession.started_at))
        .limit(1)
    )
    props = db.scalars(
        select(Proposal).where(Proposal.buyer_id == buyer.id).order_by(desc(Proposal.created_at)).limit(20)
    ).all()
    return {
        "found": bool(sess),
        "session_id": sess.id if sess else None,
        "purchasing_profile": serialize_purchasing_profile(buyer),
        "proposals": [serialize_proposal(p, db) for p in props],
        "transcript": (sess.transcript or []) if sess else [],
    }


@router.get("/fpo/active-session")
async def get_active_fpo_session(
    fpo_id: str | None = Query(default=None),
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    from app.api.routes_fpo import compute_collective_inventory
    target_fpo_id = (profile.coordinator.id if (profile and profile.coordinator) else None) or fpo_id
    if not target_fpo_id:
        return {"found": False, "inventory": None}
    sess = db.scalar(
        select(VoiceSession)
        .where(VoiceSession.agent_role == "fpo", VoiceSession.fpo_id == target_fpo_id)
        .order_by(desc(VoiceSession.last_activity_at), desc(VoiceSession.started_at))
        .limit(1)
    )
    return {
        "found": bool(sess),
        "session_id": sess.id if sess else None,
        "inventory": compute_collective_inventory(db, target_fpo_id),
        "transcript": (sess.transcript or []) if sess else [],
    }


@router.post("/session")
async def create_voice_session(
    payload: CreateVoiceSessionReq,
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    # Resolve stable REAL farmer identity — never silently fall back to dummy/demo farmers!
    resolved_farmer_id = (profile.farmer.id if (profile and profile.farmer) else None) or payload.farmer_id
    if payload.agent_role == "farmer" and not resolved_farmer_id:
        real_farmer = db.scalar(
            select(Farmer).join(Profile, Farmer.profile_id == Profile.id).where(Profile.is_demo.is_(False)).limit(1)
        )
        if real_farmer:
            resolved_farmer_id = real_farmer.id

    # Reuse existing active farmer session unless explicit force_new=True
    if payload.agent_role == "farmer" and payload.resume_if_active and not payload.force_new:
        existing = _find_active_farmer_session(db, profile, resolved_farmer_id, None)
        if existing:
            if payload.language in ("te", "en"):
                existing.language = payload.language
            existing.status = "active"
            existing.last_activity_at = utc_now()
            db.commit()
            db.refresh(existing)
            bundle = _serialize_session_bundle(existing, db)
            greeting = _build_contextual_greeting(existing, bundle)
            tts = await synthesize_speech(greeting, "te-IN" if existing.language == "te" else "en-IN") if payload.speak_greeting else {"audio_base64": None, "engine": "skipped"}
            return {**bundle, "resumed": True, "greeting": greeting, "tts": tts}

    ctx: dict[str, Any] = {}
    if resolved_farmer_id:
        f = db.get(Farmer, resolved_farmer_id)
        if f:
            ctx["farmer_id"] = f.id
            ctx["farmer_name"] = f.profile.full_name
    if payload.auction_id:
        auc = db.get(Auction, payload.auction_id)
        if auc:
            ctx["auction_id"] = auc.id
            ctx["auction_code"] = auc.auction_code
            ctx["lot_summary"] = f"{auc.lot.village}, {auc.lot.district} లో {float(auc.lot.quantity_kg):,.0f} కిలోల {auc.lot.variety_name} {auc.lot.crop.name_en}"
    resolved_buyer_id = payload.buyer_id or (profile.buyer.id if (profile and profile.buyer) else None)
    if resolved_buyer_id:
        b = db.get(Buyer, resolved_buyer_id)
        if b:
            ctx["buyer_id"] = b.id
            ctx["buyer_name"] = b.business_name
    resolved_fpo_id = payload.fpo_id or (profile.coordinator.id if (profile and profile.coordinator) else None)
    if payload.agent_role == "fpo" and resolved_fpo_id:
        from app.models import FPOCoordinator
        fpo_obj = db.get(FPOCoordinator, resolved_fpo_id)
        if fpo_obj:
            ctx["fpo_id"] = fpo_obj.id
            ctx["fpo_name"] = fpo_obj.fpo_name
    if payload.deal_id:
        d = db.get(Deal, payload.deal_id)
        if d:
            ctx["deal_id"] = d.id
            ctx["deal_token_code"] = d.deal_token_code
            ctx["conference_room"] = f"rythubid-deal-{d.deal_token_code}"

    room = ctx.get("conference_room") or f"rythubid-{payload.agent_role}-{secrets.token_hex(4)}"
    greeting = _initial_greeting(payload.agent_role, payload.language, ctx, db=db)
    sess = VoiceSession(
        session_code=generate_code("RB"),
        profile_id=profile.id if profile else None,
        farmer_id=resolved_farmer_id if payload.agent_role == "farmer" else None,
        buyer_id=resolved_buyer_id if payload.agent_role == "buyer" else None,
        fpo_id=resolved_fpo_id if payload.agent_role == "fpo" else None,
        active_auction_id=payload.auction_id,
        agent_role=payload.agent_role,
        language=payload.language,
        channel="demo_voice" if payload.mode == "demo" else "live_voice",
        provider_mode=f"live:{settings.gemini_model}" if settings.gemini_configured else "missing_credentials",
        livekit_room=room,
        status="active",
        workflow_stage="COLLECTING_CROP_DETAILS",
        extracted_payload=ctx,
        transcript=[{"speaker": "ai", "text": greeting, "ts": utc_now().isoformat()}],
        unread_events=[],
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)

    tts = await synthesize_speech(greeting, "te-IN" if payload.language == "te" else "en-IN") if payload.speak_greeting else {"audio_base64": None, "engine": "skipped"}
    bundle = _serialize_session_bundle(sess, db)
    return {**bundle, "resumed": False, "greeting": greeting, "tts": tts}


@router.get("/session/{session_id}")
def get_voice_session(session_id: str, db: Session = Depends(get_db)):
    sess = db.get(VoiceSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Voice session not found.")
    return _serialize_session_bundle(sess, db)


@router.post("/session/{session_id}/close")
def close_voice_session(session_id: str, db: Session = Depends(get_db)):
    """Close/minimise the voice UI WITHOUT deleting transcript, farmer identity, auction, or bids."""
    sess = db.get(VoiceSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Voice session not found.")
    sess.status = "paused"
    sess.last_activity_at = utc_now()
    db.commit()
    return {"status": "paused", "session_id": sess.id, "auction_preserved": bool(sess.active_auction_id)}


@router.post("/session/{session_id}/ack-events")
def ack_unread_events(session_id: str, db: Session = Depends(get_db)):
    sess = db.get(VoiceSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Voice session not found.")
    sess.unread_events = []
    sess.last_activity_at = utc_now()
    db.commit()
    return {"status": "acknowledged", "session_id": sess.id}


@router.post("/session/{session_id}/language")
def update_session_language(session_id: str, payload: UpdateLanguageReq, db: Session = Depends(get_db)):
    sess = db.get(VoiceSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Voice session not found.")
    sess.language = payload.language
    sess.last_activity_at = utc_now()
    db.commit()
    return {"status": "updated", "session_id": sess.id, "language": sess.language}


@router.post("/converse")
async def voice_converse(
    payload: ConverseReq,
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    sess = db.get(VoiceSession, payload.session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Voice session not found.")
    if payload.language in ("te", "en") and sess.language != payload.language:
        sess.language = payload.language
        db.commit()
    res = await run_agent_turn_with_tools(payload.message, sess, db, profile)
    await _emit_ws_events(res.pop("ws_events", []))
    if res.get("mode") in ("missing_credentials", "error"):
        return {**res, "session_id": sess.id, "tts": {"audio_base64": None, "engine": "none"}}
    tts = await synthesize_speech(res["reply"], "te-IN" if sess.language == "te" else "en-IN") if payload.with_tts else {"audio_base64": None, "engine": "skipped"}
    return {
        **res,
        "session_id": sess.id,
        "session_code": sess.session_code,
        "tts": tts,
    }


@router.post("/audio-turn")
async def voice_audio_turn(
    session_id: str = Form(...),
    file: UploadFile = File(...),
    with_tts: bool = Form(default=True),
    language: str | None = Form(default=None),
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    sess = db.get(VoiceSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Voice session not found.")
    if language in ("te", "en") and sess.language != language:
        sess.language = language
        db.commit()
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio clip exceeds 10 MB limit.")

    lang_code = "te-IN" if sess.language == "te" else "en-IN"
    stt = await transcribe_audio(raw, file.filename or "speech.webm", file.content_type or "audio/webm", lang_code)
    if stt.get("mode") != "live" or not (stt.get("transcript") or "").strip():
        return {
            "mode": stt.get("mode", "error"),
            "transcript": "",
            "stt_engine": stt.get("engine", "none"),
            "error": stt.get("error") or "No clear speech detected. Please speak again closer to the microphone.",
            "stage": "listening",
        }

    transcript = stt["transcript"].strip()
    agent = await run_agent_turn_with_tools(transcript, sess, db, profile)
    await _emit_ws_events(agent.pop("ws_events", []))
    if agent.get("mode") != "live":
        return {**agent, "transcript": transcript, "stt_engine": stt.get("engine")}

    tts = await synthesize_speech(agent["reply"], lang_code) if with_tts else {"audio_base64": None, "engine": "skipped"}
    return {
        **agent,
        "session_id": sess.id,
        "session_code": sess.session_code,
        "transcript": transcript,
        "stt_engine": stt.get("engine"),
        "tts": tts,
    }


@router.post("/conference/token")
def conference_room_token(
    payload: ConferenceTokenReq,
    profile: Profile | None = Depends(get_optional_profile),
    db: Session = Depends(get_db),
):
    deal = db.get(Deal, payload.deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    room_name = f"rythubid-deal-{deal.deal_token_code}"
    ident = f"{payload.role}-{profile.id[:8] if profile else secrets.token_hex(3)}"
    name = payload.display_name or (profile.full_name if profile else payload.role.replace("_", " ").title())
    tok = mint_livekit_token(room_name, ident, display_name=name, metadata={"deal_id": deal.id, "role": payload.role})
    return {**tok, "deal_id": deal.id, "deal_token_code": deal.deal_token_code, "deal_status": deal.status}


@router.get("/active-auctions/public")
def list_active_auctions_for_demo(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Auction)
        .where(Auction.status.in_(["OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"]))
        .order_by(Auction.created_at.desc())
        .limit(10)
    ).all()
    return [
        {
            "id": a.id,
            "auction_code": a.auction_code,
            "status": a.status,
            "round": a.auction_round,
            "crop": a.lot.crop.name_en,
            "variety": a.lot.variety_name,
            "quantity_kg": float(a.lot.quantity_kg),
            "village": a.lot.village,
            "district": a.lot.district,
            "participants": [
                {"buyer_id": p.buyer_id, "business_name": p.buyer.business_name, "city": p.buyer.city, "invitation_status": p.invitation_status}
                for p in a.participants
            ],
            "bids_count": sum(1 for b in a.bids if b.status in ("active", "selected")),
        }
        for a in rows
    ]
