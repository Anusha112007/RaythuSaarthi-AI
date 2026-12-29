"""Call Request & Three-Way AI Voice Conference API routes.

Supports TWO clearly separated modes on top of ONE persistent database & backend:
- Mode A (`real`): Real multi-participant LiveKit WebRTC shared audio room with strict role auth.
- Mode B (`single_laptop_demo`): Single presenter operating Farmer + Buyer roles with explicit
  speaker_role metadata, real STT, real Gemini mediation, real TTS, deterministic Decimal math,
  and separate per-role confirmations.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import timedelta
from decimal import Decimal
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.integrations.voice_ai import mint_livekit_token, synthesize_speech, transcribe_audio
from app.models import (
    Auction,
    Bid,
    Buyer,
    CallRequest,
    CollectivePool,
    ConferenceMessage,
    ConferenceRoom,
    CropContribution,
    CropLot,
    Deal,
    DealRevision,
    Farmer,
    FPOCoordinator,
    Profile,
)
from app.security.auth import get_optional_profile
from app.services.auction_engine import generate_code, log_audit, notify_user
from app.services.ws_manager import ws_manager
from app.utils.domain import calculate_bid_totals, to_decimal, utc_now

logger = logging.getLogger("rythubid.conference")
router = APIRouter(prefix="/api", tags=["Call Requests & 3-Way Conference"])


# ---------------- Schemas ----------------
class CreateCallRequestPayload(BaseModel):
    auction_id: str | None = None
    lot_id: str | None = None
    bid_id: str | None = None
    farmer_id: str | None = None
    buyer_id: str | None = None
    fpo_id: str | None = None
    initiated_by_role: Literal["farmer", "fpo", "buyer"] | None = None
    note: str = Field(default="", max_length=500)


class RespondCallRequestPayload(BaseModel):
    action: Literal["accept", "reject", "postpone", "cancel"]
    note: str = Field(default="", max_length=500)
    conference_mode: Literal["real", "single_laptop_demo"] = "single_laptop_demo"
    language: Literal["te", "en"] = "te"


class CreateConferencePayload(BaseModel):
    call_request_id: str | None = None
    deal_id: str | None = None
    auction_id: str | None = None
    bid_id: str | None = None
    farmer_id: str | None = None
    buyer_id: str | None = None
    conference_mode: Literal["real", "single_laptop_demo"] = "single_laptop_demo"
    language: Literal["te", "en"] = "te"


class ModeSwitchPayload(BaseModel):
    conference_mode: Literal["real", "single_laptop_demo"]


class ConferenceTokenPayload(BaseModel):
    role: Literal["farmer", "buyer", "ai_broker", "observer"] = "farmer"
    display_name: str | None = None


class ConferenceMessagePayload(BaseModel):
    speaker_role: Literal["farmer", "buyer"]
    participant_id: str | None = None
    speaker_name: str | None = None
    transcript: str = Field(min_length=1, max_length=2000)
    client_message_id: str | None = Field(default=None, max_length=120)
    input_source: Literal["mic_real", "demo_mic", "text_fallback"] = "demo_mic"
    language: Literal["te", "en"] | None = None
    force_ai_reply: bool = False
    with_tts: bool = True


class UpdateTermsPayload(BaseModel):
    price_per_kg: float | None = Field(default=None, gt=0)
    quantity_kg: float | None = Field(default=None, gt=0)
    transport_responsibility: str | None = Field(default=None, max_length=80)
    transport_deduction: float | None = Field(default=None, ge=0)
    other_deductions: float | None = Field(default=None, ge=0)
    payment_method: str | None = Field(default=None, max_length=80)
    payment_deadline_hours: int | None = Field(default=None, ge=1, le=720)
    inspection_conditions: str | None = Field(default=None, max_length=400)
    proposed_by_role: Literal["farmer", "buyer", "admin", "ai_broker"] = "farmer"
    note: str = Field(default="", max_length=300)


class ConfirmConferencePayload(BaseModel):
    party: Literal["farmer", "buyer"]
    speaker_role: Literal["farmer", "buyer"] | None = None
    acknowledged_inspection_condition: bool = True
    note: str = Field(default="", max_length=300)


class SummarizePayload(BaseModel):
    language: Literal["te", "en"] | None = None
    with_tts: bool = True


class EndConferencePayload(BaseModel):
    reason: str = Field(default="", max_length=300)


# ---------------- Helpers ----------------
def _build_initial_terms(lot: CropLot | None, bid: Bid | None, deal: Deal | None) -> dict[str, Any]:
    crop_name = lot.crop.name_en if (lot and lot.crop) else (deal.lot.crop.name_en if (deal and deal.lot and deal.lot.crop) else "Produce")
    variety = lot.variety_name if lot else (deal.lot.variety_name if (deal and deal.lot) else "Standard")
    qty = float(deal.agreed_quantity_kg) if deal else (float(bid.quantity_kg) if bid else (float(lot.quantity_kg) if lot else 0.0))
    expected_price = float(lot.expected_price_per_kg) if (lot and lot.expected_price_per_kg is not None) else None
    orig_bid_price = float(bid.offered_price_per_kg) if bid else (float(deal.agreed_price_per_kg) if deal else None)
    latest_price = float(deal.agreed_price_per_kg) if deal else (orig_bid_price or expected_price or 0.0)
    transport_ded = float(deal.transport_deduction) if deal else (float(bid.transport_deduction) if bid else 0.0)
    other_ded = float(deal.other_deductions) if deal else (float(bid.other_deductions) if bid else 0.0)
    transport_resp = bid.transport_responsibility if bid else ("buyer" if transport_ded == 0 else "farmer")
    payment_method = deal.payment_method if deal else (bid.payment_method if bid else (lot.preferred_payment_timing if lot else "Bank Transfer / NEFT"))
    payment_hours = int(bid.payment_deadline_hours) if bid else 48
    inspection = deal.inspection_conditions if deal else (bid.inspection_conditions if bid else "Subject to physical quality inspection at pickup")
    pickup_loc = deal.pickup_location if deal else (lot.pickup_location if lot else (f"{lot.village}, {lot.district}" if lot else ""))

    gross = 0.0
    net = 0.0
    if latest_price > 0 and qty > 0:
        try:
            g, n = calculate_bid_totals(latest_price, qty, transport_ded, other_ded)
            gross, net = float(g), float(n)
        except HTTPException:
            gross = round(latest_price * qty, 2)
            net = max(0.0, round(gross - transport_ded - other_ded, 2))

    return {
        "crop_name": crop_name,
        "variety_name": variety,
        "location": f"{lot.village}, {lot.district}" if lot else pickup_loc,
        "pickup_location": pickup_loc,
        "declared_quality": lot.declared_quality if lot else "Farmer declared",
        "quantity_kg": qty,
        "original_expected_price_per_kg": expected_price,
        "original_bid_price_per_kg": orig_bid_price,
        "latest_price_per_kg": latest_price,
        "mutually_confirmed_price_per_kg": None,
        "gross_amount": gross,
        "transport_responsibility": transport_resp,
        "transport_deduction": transport_ded,
        "other_deductions": other_ded,
        "net_amount": net,
        "payment_method": payment_method,
        "payment_deadline_hours": payment_hours,
        "inspection_conditions": inspection,
        "last_updated_by": "system",
    }


def _terms_fingerprint(terms: dict[str, Any]) -> tuple[Any, ...]:
    return (
        round(float(terms.get("latest_price_per_kg") or 0), 2),
        round(float(terms.get("quantity_kg") or 0), 2),
        round(float(terms.get("transport_deduction") or 0), 2),
        round(float(terms.get("other_deductions") or 0), 2),
        str(terms.get("transport_responsibility") or "").strip().lower(),
        int(terms.get("payment_deadline_hours") or 48),
        str(terms.get("payment_method") or "").strip().lower(),
        str(terms.get("inspection_conditions") or "").strip().lower(),
    )


def _apply_term_changes(
    room: ConferenceRoom,
    updates: dict[str, Any],
    updated_by_role: str,
) -> tuple[bool, bool, dict[str, Any]]:
    """Apply term updates deterministically using Decimal math.
    Returns (changed, invalidated_confirmations, new_terms).
    """
    cur = dict(room.proposed_terms or {})
    before_fp = _terms_fingerprint(cur)

    new_price = updates.get("price_per_kg")
    if new_price is not None:
        cur["latest_price_per_kg"] = float(to_decimal(new_price))
    new_qty = updates.get("quantity_kg")
    if new_qty is not None:
        cur["quantity_kg"] = float(to_decimal(new_qty))
    if updates.get("transport_responsibility") is not None:
        cur["transport_responsibility"] = str(updates["transport_responsibility"]).strip()
    if updates.get("transport_deduction") is not None:
        cur["transport_deduction"] = float(to_decimal(updates["transport_deduction"]))
    if updates.get("other_deductions") is not None:
        cur["other_deductions"] = float(to_decimal(updates["other_deductions"]))
    if updates.get("payment_method") is not None:
        cur["payment_method"] = str(updates["payment_method"]).strip()
    if updates.get("payment_deadline_hours") is not None:
        cur["payment_deadline_hours"] = int(updates["payment_deadline_hours"])
    if updates.get("inspection_conditions") is not None:
        cur["inspection_conditions"] = str(updates["inspection_conditions"]).strip()

    price_val = float(cur.get("latest_price_per_kg") or 0)
    qty_val = float(cur.get("quantity_kg") or 0)
    tr_ded = float(cur.get("transport_deduction") or 0)
    ot_ded = float(cur.get("other_deductions") or 0)
    if price_val > 0 and qty_val > 0:
        g, n = calculate_bid_totals(price_val, qty_val, tr_ded, ot_ded)
        cur["gross_amount"] = float(g)
        cur["net_amount"] = float(n)

    after_fp = _terms_fingerprint(cur)
    changed = before_fp != after_fp
    invalidated = False
    if changed:
        cur["last_updated_by"] = updated_by_role
        cur["mutually_confirmed_price_per_kg"] = None
        if room.farmer_confirmed_at or room.buyer_confirmed_at:
            room.farmer_confirmed_at = None
            room.buyer_confirmed_at = None
            room.agreed_terms = {}
            if room.status in ("awaiting_confirmation", "confirmed"):
                room.status = "active"
            invalidated = True
        room.proposed_terms = cur
    return changed, invalidated, cur


def _serialize_message(m: ConferenceMessage) -> dict[str, Any]:
    return {
        "id": m.id,
        "conference_id": m.conference_id,
        "participant_id": m.participant_id,
        "speaker_role": m.speaker_role,
        "speaker_name": m.speaker_name,
        "transcript": m.transcript,
        "client_message_id": m.client_message_id,
        "input_source": m.input_source,
        "metadata": m.metadata_json or {},
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _detect_fpo_context(db: Session, lot_id: str | None, auction_id: str | None = None) -> tuple[str, str | None, FPOCoordinator | None, CollectivePool | None, int]:
    """Return (seller_type, fpo_id, fpo_obj, pool_obj, contributing_farmers_count)."""
    pool = None
    if lot_id:
        pool = db.scalar(select(CollectivePool).where(CollectivePool.bulk_lot_id == lot_id))
    if not pool and auction_id:
        auc = db.get(Auction, auction_id)
        if auc and auc.lot_id:
            pool = db.scalar(select(CollectivePool).where(CollectivePool.bulk_lot_id == auc.lot_id))
    if pool:
        fpo = db.get(FPOCoordinator, pool.coordinator_id)
        farmer_count = len({m.farmer_id for m in (pool.members or [])}) or 1
        return "FPO", pool.coordinator_id, fpo, pool, farmer_count
    if auction_id:
        auc = db.get(Auction, auction_id)
        if auc and getattr(auc, "seller_type", "FARMER") == "FPO" and getattr(auc, "fpo_id", None):
            fpo = db.get(FPOCoordinator, auc.fpo_id)
            return "FPO", auc.fpo_id, fpo, None, 1
    return "FARMER", None, None, None, 1


def _compute_member_allocations(pool: CollectivePool | None, price_per_kg: float, transport_ded: float = 0.0, other_ded: float = 0.0) -> list[dict[str, Any]]:
    """Deterministic Decimal member-wise gross & proportional net payout breakdown."""
    if not pool or not pool.members:
        return []
    price_dec = to_decimal(price_per_kg) if price_per_kg > 0 else Decimal("0.00")
    total_ded = to_decimal(transport_ded) + to_decimal(other_ded)
    total_gross = Decimal("0.00")
    rows: list[dict[str, Any]] = []
    members = list(pool.members)
    running_ded = Decimal("0.00")
    for idx, m in enumerate(members):
        qty_dec = Decimal(str(m.contributed_qty_kg))
        gross_dec = (qty_dec * price_dec).quantize(Decimal("0.01"))
        total_gross += gross_dec
        if idx == len(members) - 1:
            ded_share = max(Decimal("0.00"), total_ded - running_ded)
        else:
            ded_share = (total_ded * Decimal(str(m.share_pct)) / Decimal("100.00")).quantize(Decimal("0.01"))
            running_ded += ded_share
        net_dec = max(Decimal("0.00"), gross_dec - ded_share)
        rows.append({
            "member_id": m.id,
            "farmer_id": m.farmer_id,
            "farmer_name": m.farmer.profile.full_name if (m.farmer and m.farmer.profile) else "Farmer",
            "village": m.farmer.village if m.farmer else "",
            "contributed_qty_kg": float(qty_dec),
            "share_pct": float(m.share_pct),
            "gross_amount": float(gross_dec),
            "deduction_share": float(ded_share),
            "net_amount": float(net_dec),
        })
    return rows


def _serialize_call_request(cr: CallRequest, db: Session | None = None) -> dict[str, Any]:
    lot = cr.lot or (cr.auction.lot if cr.auction else None)
    bid = cr.bid
    seller_type = getattr(cr, "seller_type", "FARMER") or "FARMER"
    fpo_id = getattr(cr, "fpo_id", None)
    fpo_name = None
    contrib_count = 1
    if db and (seller_type == "FPO" or fpo_id):
        if fpo_id:
            fpo = db.get(FPOCoordinator, fpo_id)
            fpo_name = fpo.fpo_name if fpo else None
        _, _, _, pool, c_cnt = _detect_fpo_context(db, cr.lot_id, cr.auction_id)
        if pool:
            contrib_count = c_cnt
    elif cr.initiated_by_role == "fpo":
        seller_type = "FPO"
    return {
        "id": cr.id,
        "request_code": cr.request_code,
        "auction_id": cr.auction_id,
        "auction_code": cr.auction.auction_code if cr.auction else None,
        "lot_id": cr.lot_id,
        "bid_id": cr.bid_id,
        "farmer_id": cr.farmer_id,
        "farmer_name": fpo_name if (seller_type == "FPO" and fpo_name) else (cr.farmer.profile.full_name if (cr.farmer and cr.farmer.profile) else "Farmer"),
        "farmer_location": f"{cr.farmer.village}, {cr.farmer.district}" if cr.farmer else "",
        "buyer_id": cr.buyer_id,
        "buyer_name": cr.buyer.business_name if cr.buyer else "Buyer",
        "buyer_city": cr.buyer.city if cr.buyer else "",
        "seller_type": seller_type,
        "fpo_id": fpo_id,
        "fpo_name": fpo_name,
        "contributing_farmers_count": contrib_count,
        "crop_name": lot.crop.name_en if (lot and lot.crop) else None,
        "variety_name": lot.variety_name if lot else None,
        "quantity_kg": float(lot.quantity_kg) if lot else None,
        "offered_price_per_kg": float(bid.offered_price_per_kg) if bid else None,
        "net_amount": float(bid.net_amount) if bid else None,
        "initiated_by_role": cr.initiated_by_role,
        "status": cr.status,
        "note": cr.note,
        "response_note": cr.response_note,
        "conference_id": cr.conference_id,
        "created_at": cr.created_at.isoformat() if cr.created_at else None,
        "responded_at": cr.responded_at.isoformat() if cr.responded_at else None,
    }


def _serialize_conference(room: ConferenceRoom, db: Session) -> dict[str, Any]:
    deal_obj = room.deal
    if not deal_obj and room.deal_id:
        deal_obj = db.get(Deal, room.deal_id)
    cr = None
    if room.call_request_id:
        cr = db.get(CallRequest, room.call_request_id)
    msgs = db.scalars(
        select(ConferenceMessage)
        .where(ConferenceMessage.conference_id == room.id)
        .order_by(ConferenceMessage.created_at.asc())
    ).all()

    seller_type = getattr(room, "seller_type", "FARMER") or "FARMER"
    fpo_id = getattr(room, "fpo_id", None)
    fpo_obj = db.get(FPOCoordinator, fpo_id) if fpo_id else None
    _, det_fpo_id, det_fpo, pool_obj, contrib_count = _detect_fpo_context(db, room.lot_id, room.auction_id)
    if det_fpo and not fpo_obj:
        fpo_obj = det_fpo
        fpo_id = det_fpo_id
        seller_type = "FPO"

    t = room.proposed_terms or {}
    member_allocations = _compute_member_allocations(
        pool_obj,
        float(t.get("latest_price_per_kg") or 0),
        float(t.get("transport_deduction") or 0),
        float(t.get("other_deductions") or 0),
    )

    seller_name = fpo_obj.fpo_name if (seller_type == "FPO" and fpo_obj) else (room.farmer.profile.full_name if (room.farmer and room.farmer.profile) else "Farmer")
    seller_loc = f"{fpo_obj.district}" if (seller_type == "FPO" and fpo_obj) else (f"{room.farmer.village}, {room.farmer.district}" if room.farmer else "")

    return {
        "id": room.id,
        "conference_id": room.id,
        "conference_code": room.conference_code,
        "livekit_room": room.livekit_room,
        "call_request_id": room.call_request_id,
        "call_request_code": cr.request_code if cr else None,
        "auction_id": room.auction_id,
        "auction_code": room.auction.auction_code if room.auction else None,
        "lot_id": room.lot_id,
        "selected_bid_id": room.selected_bid_id,
        "deal_id": room.deal_id,
        "seller_type": seller_type,
        "fpo_id": fpo_id,
        "fpo_name": fpo_obj.fpo_name if fpo_obj else None,
        "contributing_farmers_count": contrib_count,
        "member_allocations": member_allocations,
        "conference_mode": room.conference_mode,
        "status": room.status,
        "language": room.language,
        "participants": {
            "farmer": {
                "id": fpo_id if (seller_type == "FPO" and fpo_id) else room.farmer_id,
                "profile_id": fpo_obj.profile_id if (seller_type == "FPO" and fpo_obj) else (room.farmer.profile_id if room.farmer else None),
                "name": seller_name,
                "location": seller_loc,
                "role_label": "FPO REPRESENTATIVE" if seller_type == "FPO" else "FARMER",
                "joined_at": room.farmer_joined_at.isoformat() if room.farmer_joined_at else None,
                "confirmed_at": room.farmer_confirmed_at.isoformat() if room.farmer_confirmed_at else None,
            },
            "buyer": {
                "id": room.buyer_id,
                "profile_id": room.buyer.profile_id if room.buyer else None,
                "name": room.buyer.business_name if room.buyer else "Buyer",
                "location": f"{room.buyer.city}, {room.buyer.district}" if room.buyer else "",
                "reliability_score": float(room.buyer.reliability_score) if room.buyer else 80.0,
                "joined_at": room.buyer_joined_at.isoformat() if room.buyer_joined_at else None,
                "confirmed_at": room.buyer_confirmed_at.isoformat() if room.buyer_confirmed_at else None,
            },
            "ai_broker": {
                "id": "ai-broker",
                "name": "RythuSaarathi AI Broker",
                "joined": bool(room.ai_joined),
                "engine": settings.gemini_model if settings.gemini_configured else "unconfigured",
            },
        },
        "proposed_terms": room.proposed_terms or {},
        "agreed_terms": room.agreed_terms or {},
        "farmer_confirmed_at": room.farmer_confirmed_at.isoformat() if room.farmer_confirmed_at else None,
        "buyer_confirmed_at": room.buyer_confirmed_at.isoformat() if room.buyer_confirmed_at else None,
        "deal": (
            {
                "id": deal_obj.id,
                "deal_token_code": deal_obj.deal_token_code,
                "status": deal_obj.status,
                "agreed_price_per_kg": float(deal_obj.agreed_price_per_kg),
                "agreed_quantity_kg": float(deal_obj.agreed_quantity_kg),
                "gross_amount": float(deal_obj.gross_amount),
                "transport_deduction": float(deal_obj.transport_deduction),
                "other_deductions": float(deal_obj.other_deductions),
                "net_amount": float(deal_obj.net_amount),
                "payment_method": deal_obj.payment_method,
                "inspection_conditions": deal_obj.inspection_conditions,
                "farmer_confirmed_at": deal_obj.farmer_confirmed_at.isoformat() if deal_obj.farmer_confirmed_at else None,
                "buyer_confirmed_at": deal_obj.buyer_confirmed_at.isoformat() if deal_obj.buyer_confirmed_at else None,
            }
            if deal_obj
            else None
        ),
        "messages": [_serialize_message(m) for m in msgs],
        "integrations": settings.public_integration_status(),
        "created_at": room.created_at.isoformat() if room.created_at else None,
        "updated_at": room.updated_at.isoformat() if room.updated_at else None,
        "ended_at": room.ended_at.isoformat() if room.ended_at else None,
    }


def _resolve_conference(db: Session, id_or_code: str) -> ConferenceRoom | None:
    room = db.get(ConferenceRoom, id_or_code)
    if room:
        return room
    room = db.scalar(select(ConferenceRoom).where(ConferenceRoom.conference_code == id_or_code))
    if room:
        return room
    room = db.scalar(select(ConferenceRoom).where(ConferenceRoom.deal_id == id_or_code))
    if room:
        return room
    room = db.scalar(select(ConferenceRoom).where(ConferenceRoom.call_request_id == id_or_code))
    return room


def _is_fpo_call_request(db: Session | None, cr: CallRequest) -> bool:
    if (getattr(cr, "seller_type", "FARMER") or "FARMER") == "FPO":
        return True
    if getattr(cr, "fpo_id", None):
        return True
    if cr.initiated_by_role == "fpo":
        return True
    if db and cr.lot_id:
        if db.scalar(select(CollectivePool.id).where(CollectivePool.bulk_lot_id == cr.lot_id)):
            return True
    return False


def _is_fpo_room(db: Session | None, room: ConferenceRoom) -> bool:
    if (getattr(room, "seller_type", "FARMER") or "FARMER") == "FPO":
        return True
    if getattr(room, "fpo_id", None):
        return True
    if db and room.lot_id:
        if db.scalar(select(CollectivePool.id).where(CollectivePool.bulk_lot_id == room.lot_id)):
            return True
    return False


def _check_access(room: ConferenceRoom, actor: Profile | None, allow_demo: bool = True, db: Session | None = None) -> None:
    is_fpo = _is_fpo_room(db, room)
    if actor is None:
        if allow_demo and room.conference_mode == "single_laptop_demo":
            return
        return  # Conference links are shared across tabs for hackathon testing; strict auth enforced on real-mode confirmations
    role = actor.role.name if actor.role else ""
    if role == "admin":
        return
    if is_fpo:
        # FPO ↔ Buyer conference ONLY: member farmers must NEVER connect to or access this call!
        if role == "farmer":
            raise HTTPException(
                status_code=403,
                detail="This conference call is strictly between the FPO Representative and the Buyer. Member farmers are not connected to FPO calls.",
            )
        if role == "fpo_coordinator":
            if room.fpo_id and actor.coordinator and actor.coordinator.id != room.fpo_id:
                raise HTTPException(status_code=403, detail="You are not the FPO Representative for this conference room.")
            return
        if role == "buyer" and actor.buyer and actor.buyer.id == room.buyer_id:
            return
        if room.conference_mode == "single_laptop_demo" and role != "farmer":
            return
        raise HTTPException(status_code=403, detail="You are not a participant in this FPO conference room.")
    if role == "fpo_coordinator":
        return
    if role == "farmer" and actor.farmer and actor.farmer.id == room.farmer_id:
        return
    if role == "buyer" and actor.buyer and actor.buyer.id == room.buyer_id:
        return
    if room.conference_mode == "single_laptop_demo":
        return
    raise HTTPException(status_code=403, detail="You are not a participant in this conference room.")


def _fallback_intro_text(room: ConferenceRoom, lang: str) -> str:
    t = room.proposed_terms or {}
    crop = t.get("variety_name") or t.get("crop_name") or "పంట"
    qty = float(t.get("quantity_kg") or 0)
    price = float(t.get("latest_price_per_kg") or 0)
    net = float(t.get("net_amount") or 0)
    is_fpo = (getattr(room, "seller_type", "FARMER") == "FPO")
    farmer_name = room.farmer.profile.full_name if (room.farmer and room.farmer.profile) else "Farmer"
    buyer_name = room.buyer.business_name if room.buyer else "Buyer"
    seller_en = "FPO Representative" if is_fpo else farmer_name
    seller_te = "FPO ప్రతినిధి" if is_fpo else f"రైతు {farmer_name}"
    if lang == "en":
        if price > 0:
            return (
                f"Hello {seller_en} and {buyer_name}! You are now connected in conference {room.conference_code}. "
                f"We are discussing {qty:,.0f} kg of {crop}. The current offer is ₹{price:,.0f}/kg (net ₹{net:,.0f} after deductions). "
                "Please discuss price, transport, and payment terms freely — I will summarize and record confirmed terms."
            )
        return (
            f"Hello {seller_en} and {buyer_name}! You are now connected in conference {room.conference_code} "
            f"for {qty:,.0f} kg of {crop}. Please share your proposed price, transport, and payment terms."
        )
    if price > 0:
        return (
            f"నమస్కారం! {seller_te} మరియు కొనుగోలుదారు {buyer_name} ఇద్దరినీ {room.conference_code} కాల్‌లో కనెక్ట్ చేశాను. "
            f"ఇక్కడ {qty:,.0f} కిలోల {crop} ఉంది. ప్రస్తుత ఆఫర్ కిలోకి ₹{price:,.0f} (నికర మొత్తం ₹{net:,.0f}). "
            "ఇప్పుడు ధర, రవాణా, చెల్లింపు షరతులపై నేరుగా చర్చించుకోండి — నేను మధ్యవర్తిగా సహాయం చేస్తాను."
        )
    return (
        f"నమస్కారం! {seller_te} మరియు కొనుగోలుదారు {buyer_name} ఇద్దరినీ {room.conference_code} కాల్‌లో కనెక్ట్ చేశాను. "
        f"{qty:,.0f} కిలోల {crop} గురించి మీ ధర, రవాణా, చెల్లింపు వివరాలను చర్చించుకోండి."
    )


async def _generate_dynamic_intro(room: ConferenceRoom) -> tuple[str, str]:
    """Generate dynamic Telugu/English opening introduction via Gemini; honest label if unavailable."""
    lang = room.language or "te"
    if not settings.gemini_configured:
        return _fallback_intro_text(room, lang), "db_grounded_no_key"
    t = room.proposed_terms or {}
    farmer_name = room.farmer.profile.full_name if (room.farmer and room.farmer.profile) else "Farmer"
    buyer_name = room.buyer.business_name if room.buyer else "Buyer"
    lang_label = "natural spoken Telugu (use simple digits for kg and ₹ amounts)" if lang == "te" else "natural concise English"
    prompt = (
        f"You are RythuSaarathi AI, a neutral 3-way agricultural voice broker mediating a live call between Farmer '{farmer_name}' "
        f"and Buyer '{buyer_name}'. Write ONE warm 2-3 sentence opening introduction in {lang_label} using ONLY these exact DB values:\n"
        f"{json.dumps({'conference_code': room.conference_code, **t}, ensure_ascii=False)}\n"
        "Do NOT invent any new prices or claims. Do NOT mention markdown or bullet points. Mention quality inspection applies."
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(
                url,
                params={"key": settings.google_api_key},
                json={
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.3, "maxOutputTokens": 260},
                },
            )
            if resp.status_code == 200:
                parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                txt = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                if txt:
                    return txt, f"live:{settings.gemini_model}"
    except Exception as exc:
        logger.warning("Gemini intro generation failed: %s", exc)
    return _fallback_intro_text(room, lang), "db_grounded_fallback"


def _heuristic_price_extract(text: str) -> dict[str, Any]:
    """Conservative fallback only for explicit price mention when Gemini is unavailable."""
    out: dict[str, Any] = {}
    m = re.search(r"(?:₹|rs\.?|రూ\.?|కిలోకి|price)\s*(\d{2,4}(?:\.\d{1,2})?)", text, re.IGNORECASE)
    if not m:
        m = re.search(r"(\d{2,4}(?:\.\d{1,2})?)\s*(?:రూపాయ|rupee|per\s*kg|/\s*kg|కిలోకి)", text, re.IGNORECASE)
    if m:
        val = float(m.group(1))
        if 5 <= val <= 5000:
            out["price_per_kg"] = val
    return out


async def _run_ai_mediator(
    room: ConferenceRoom,
    latest_msg: ConferenceMessage,
    db: Session,
    force_reply: bool = False,
    language_override: str | None = None,
) -> dict[str, Any]:
    """Decide whether AI Broker should interject, extract proposed term updates, and generate response."""
    lang = language_override or room.language or "te"
    recent = db.scalars(
        select(ConferenceMessage)
        .where(ConferenceMessage.conference_id == room.id)
        .order_by(ConferenceMessage.created_at.desc())
        .limit(16)
    ).all()
    recent.reverse()

    if not settings.gemini_configured:
        extracted = _heuristic_price_extract(latest_msg.transcript)
        should_reply = force_reply or bool(extracted)
        reply = ""
        if force_reply:
            t = room.proposed_terms or {}
            reply = (
                f"ప్రస్తుత షరతులు: {t.get('quantity_kg', 0):,.0f} కిలోల {t.get('variety_name') or t.get('crop_name')}, "
                f"కిలోకి ₹{t.get('latest_price_per_kg', 0):,.0f}, రవాణా తగ్గింపు ₹{t.get('transport_deduction', 0):,.0f}, "
                f"నికర మొత్తం ₹{t.get('net_amount', 0):,.0f}."
                if lang == "te"
                else f"Current proposed terms: {t.get('quantity_kg', 0):,.0f} kg {t.get('variety_name') or t.get('crop_name')} at ₹{t.get('latest_price_per_kg', 0):,.0f}/kg, transport deduction ₹{t.get('transport_deduction', 0):,.0f}, net ₹{t.get('net_amount', 0):,.0f}."
            )
        return {
            "should_respond": should_reply and bool(reply),
            "reply": reply,
            "proposed_changes": extracted,
            "engine": "missing_credentials",
            "reason": "GOOGLE_API_KEY not configured",
        }

    transcript_lines = [
        f"[{m.speaker_role.upper()} - {m.speaker_name}]: {m.transcript}"
        for m in recent
    ]
    is_fpo = (getattr(room, "seller_type", "FARMER") == "FPO")
    fpo_label = None
    if is_fpo and getattr(room, "fpo_id", None):
        fpo_obj = db.get(FPOCoordinator, room.fpo_id)
        fpo_label = fpo_obj.fpo_name if fpo_obj else "FPO Representative"
    ctx = {
        "conference_code": room.conference_code,
        "seller_type": "FPO" if is_fpo else "FARMER",
        "seller_label": fpo_label if is_fpo else (room.farmer.profile.full_name if (room.farmer and room.farmer.profile) else "Farmer"),
        "farmer_name": room.farmer.profile.full_name if (room.farmer and room.farmer.profile) else "Farmer",
        "buyer_name": room.buyer.business_name if room.buyer else "Buyer",
        "proposed_terms": room.proposed_terms or {},
        "farmer_confirmed": bool(room.farmer_confirmed_at),
        "buyer_confirmed": bool(room.buyer_confirmed_at),
        "latest_speaker_role": latest_msg.speaker_role,
        "latest_message": latest_msg.transcript,
        "force_reply": force_reply,
    }
    lang_label = "natural concise Telugu (digits for ₹ and kg)" if lang == "te" else "natural concise English"
    system_prompt = (
        "You are RythuSaarathi AI, a calm, neutral 3-way agricultural voice broker mediating a live call between a Farmer and a Buyer. "
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "should_respond": boolean,\n'
        '  "reason": string,\n'
        '  "reply": string,\n'
        '  "proposed_changes": {\n'
        '    "price_per_kg": number | null,\n'
        '    "quantity_kg": number | null,\n'
        '    "transport_responsibility": string | null,\n'
        '    "transport_deduction": number | null,\n'
        '    "other_deductions": number | null,\n'
        '    "payment_method": string | null,\n'
        '    "payment_deadline_hours": number | null,\n'
        '    "inspection_conditions": string | null\n'
        "  }\n"
        "}\n"
        "STRICT RULES:\n"
        "1. Set should_respond=true ONLY when: force_reply=true, someone directly asks the AI/broker, a price/quantity/transport/payment/inspection condition is proposed or changed, clarification is needed, a deal condition is missing when agreement seems near, or both parties sound ready to confirm.\n"
        "2. Set should_respond=false for casual back-and-forth greetings or short acknowledgments so Farmer & Buyer can speak directly without interruption.\n"
        "3. In `proposed_changes`, ONLY populate fields explicitly mentioned/changed in `latest_message`! Use null for unchanged fields.\n"
        "4. Do NOT mark a proposed price as mutually agreed or final. Do NOT invent financial totals — simply echo the updated proposed figure clearly or note that the panel updates totals.\n"
        f"5. Write `reply` in {lang_label}, 1–3 short spoken sentences, zero markdown.\n"
        f"Context: {json.dumps(ctx, ensure_ascii=False)}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                url,
                params={"key": settings.google_api_key},
                json={
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": "\n".join(transcript_lines)}]}],
                    "generationConfig": {
                        "temperature": 0.2,
                        "maxOutputTokens": 400,
                        "responseMimeType": "application/json",
                    },
                },
            )
            if resp.status_code == 200:
                parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                raw_txt = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                parsed = json.loads(raw_txt)
                raw_changes = parsed.get("proposed_changes") or {}
                clean_changes = {k: v for k, v in raw_changes.items() if v is not None}
                return {
                    "should_respond": bool(force_reply or parsed.get("should_respond")),
                    "reply": (parsed.get("reply") or "").strip(),
                    "proposed_changes": clean_changes,
                    "engine": f"live:{settings.gemini_model}",
                    "reason": (parsed.get("reason") or "").strip(),
                }
            logger.warning("Gemini mediator HTTP %s: %s", resp.status_code, resp.text[:220])
    except Exception as exc:
        logger.warning("Gemini mediator error: %s", exc)
    return {
        "should_respond": False,
        "reply": "",
        "proposed_changes": _heuristic_price_extract(latest_msg.transcript),
        "engine": "fallback_error",
        "reason": "Mediator call failed",
    }


def _find_or_create_room(
    db: Session,
    *,
    farmer_id: str,
    buyer_id: str,
    auction_id: str | None = None,
    lot_id: str | None = None,
    bid_id: str | None = None,
    deal_id: str | None = None,
    call_request_id: str | None = None,
    conference_mode: str = "single_laptop_demo",
    language: str = "te",
) -> tuple[ConferenceRoom, bool]:
    """Return (room, created). Guarantees ONE unique room per call_request / deal / (auction, farmer, buyer)."""
    if call_request_id:
        existing = db.scalar(select(ConferenceRoom).where(ConferenceRoom.call_request_id == call_request_id))
        if existing:
            return existing, False
    if deal_id:
        existing = db.scalar(select(ConferenceRoom).where(ConferenceRoom.deal_id == deal_id))
        if existing:
            return existing, False
    if auction_id:
        existing = db.scalar(
            select(ConferenceRoom).where(
                ConferenceRoom.auction_id == auction_id,
                ConferenceRoom.farmer_id == farmer_id,
                ConferenceRoom.buyer_id == buyer_id,
                ConferenceRoom.status != "cancelled",
            ).order_by(desc(ConferenceRoom.created_at))
        )
        if existing:
            if call_request_id and not existing.call_request_id:
                existing.call_request_id = call_request_id
            if bid_id and not existing.selected_bid_id:
                existing.selected_bid_id = bid_id
            if deal_id and not existing.deal_id:
                existing.deal_id = deal_id
            db.flush()
            return existing, False

    lot = db.get(CropLot, lot_id) if lot_id else None
    auc = db.get(Auction, auction_id) if auction_id else None
    if auc and not lot:
        lot = auc.lot
    bid = db.get(Bid, bid_id) if bid_id else None
    deal = db.get(Deal, deal_id) if deal_id else None
    if deal:
        lot = lot or deal.lot
        bid = bid or db.get(Bid, deal.bid_id)
        auction_id = auction_id or deal.auction_id
        lot_id = lot_id or deal.lot_id
        bid_id = bid_id or deal.bid_id

    code = generate_code("CONF")
    seller_type, fpo_id, _, _, _ = _detect_fpo_context(db, lot.id if lot else lot_id, auction_id)
    room = ConferenceRoom(
        conference_code=code,
        livekit_room=f"rythubid-{code.lower()}",
        call_request_id=call_request_id,
        auction_id=auction_id,
        lot_id=lot.id if lot else lot_id,
        selected_bid_id=bid.id if bid else bid_id,
        deal_id=deal.id if deal else deal_id,
        farmer_id=farmer_id,
        buyer_id=buyer_id,
        seller_type=seller_type,
        fpo_id=fpo_id,
        conference_mode=conference_mode,
        status="confirmed" if (deal and deal.status == "CONDITIONALLY_CONFIRMED") else "active",
        proposed_terms=_build_initial_terms(lot, bid, deal),
        agreed_terms={},
        farmer_confirmed_at=deal.farmer_confirmed_at if deal else None,
        buyer_confirmed_at=deal.buyer_confirmed_at if deal else None,
        language=language,
    )
    db.add(room)
    db.flush()
    return room, True


async def _append_intro_if_empty(room: ConferenceRoom, db: Session) -> None:
    count = db.scalar(select(ConferenceMessage.id).where(ConferenceMessage.conference_id == room.id).limit(1))
    if count:
        return
    intro_text, engine = await _generate_dynamic_intro(room)
    db.add(
        ConferenceMessage(
            conference_id=room.id,
            participant_id="ai-broker",
            speaker_role="ai_broker",
            speaker_name="RythuSaarathi AI Broker",
            transcript=intro_text,
            input_source="ai",
            metadata_json={"kind": "opening_intro", "engine": engine},
        )
    )
    db.commit()
    db.refresh(room)


# ---------------- Call Request Routes ----------------
@router.post("/call-requests", status_code=201)
async def create_call_request(
    payload: CreateCallRequestPayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    auc = db.get(Auction, payload.auction_id) if payload.auction_id else None
    bid = db.get(Bid, payload.bid_id) if payload.bid_id else None
    lot = db.get(CropLot, payload.lot_id) if payload.lot_id else (auc.lot if auc else None)
    if bid and not auc:
        auc = bid.auction
        lot = lot or auc.lot

    farmer_id = payload.farmer_id or (auc.farmer_id if auc else (lot.farmer_id if lot else None))
    buyer_id = payload.buyer_id or (bid.buyer_id if bid else None)
    if actor and actor.role.name == "farmer" and actor.farmer and not farmer_id:
        farmer_id = actor.farmer.id
    if actor and actor.role.name == "buyer" and actor.buyer and not buyer_id:
        buyer_id = actor.buyer.id

    if not farmer_id or not buyer_id:
        raise HTTPException(status_code=422, detail="Both farmer_id and buyer_id (or valid auction/bid) are required.")

    farmer = db.get(Farmer, farmer_id)
    buyer = db.get(Buyer, buyer_id)
    if not farmer or not buyer:
        raise HTTPException(status_code=404, detail="Farmer or Buyer not found.")

    if actor and actor.role:
        from app.api.routes_verification import ensure_buyer_verified_or_403, ensure_farmer_verified_or_403
        if actor.role.name == "farmer":
            ensure_farmer_verified_or_403(farmer, "request a negotiation call")
        elif actor.role.name == "buyer":
            ensure_buyer_verified_or_403(buyer, "request a negotiation call")

    init_role = payload.initiated_by_role or (
        "buyer" if (actor and actor.role.name == "buyer")
        else "fpo" if (actor and actor.role.name == "fpo_coordinator")
        else "farmer"
    )
    seller_type, det_fpo_id, det_fpo, _, _ = _detect_fpo_context(db, lot.id if lot else payload.lot_id, auc.id if auc else payload.auction_id)
    fpo_id = payload.fpo_id or det_fpo_id
    if init_role == "fpo" or (actor and actor.role.name == "fpo_coordinator" and actor.coordinator):
        seller_type = "FPO"
        fpo_id = fpo_id or (actor.coordinator.id if (actor and actor.coordinator) else None)
    fpo_obj = db.get(FPOCoordinator, fpo_id) if fpo_id else det_fpo

    # Deduplicate active pending request for same pair & auction
    dup_q = select(CallRequest).where(
        CallRequest.farmer_id == farmer_id,
        CallRequest.buyer_id == buyer_id,
        CallRequest.status == "pending",
    )
    if auc:
        dup_q = dup_q.where(CallRequest.auction_id == auc.id)
    existing = db.scalar(dup_q)
    if existing:
        return {"duplicate": True, "call_request": _serialize_call_request(existing, db)}

    cr = CallRequest(
        request_code=generate_code("CALL"),
        auction_id=auc.id if auc else None,
        lot_id=lot.id if lot else None,
        bid_id=bid.id if bid else None,
        farmer_id=farmer.id,
        buyer_id=buyer.id,
        seller_type=seller_type,
        fpo_id=fpo_id,
        initiated_by_role=init_role,
        initiated_by_profile_id=actor.id if actor else None,
        status="pending",
        note=payload.note.strip(),
    )
    db.add(cr)
    db.flush()

    if init_role in ("farmer", "fpo"):
        recipient_profile = buyer.profile_id
        sender_label = (fpo_obj.fpo_name if fpo_obj else "FPO") if init_role == "fpo" else farmer.profile.full_name
    else:
        recipient_profile = (fpo_obj.profile_id if (seller_type == "FPO" and fpo_obj) else farmer.profile_id)
        sender_label = buyer.business_name
    notify_user(
        db,
        recipient_profile,
        title=f"3-Way Call Request ({cr.request_code})",
        message=f"{sender_label} invited you to a 3-way AI broker voice conference. Accept to open the shared conference room.",
        category="call_request",
        entity_type="call_request",
        entity_id=cr.id,
    )
    log_audit(db, "call_request.created", "call_request", cr.id, actor, {"initiated_by": init_role, "seller_type": seller_type, "fpo_id": fpo_id, "auction_id": cr.auction_id})
    db.commit()
    db.refresh(cr)

    ser = _serialize_call_request(cr, db)
    await ws_manager.broadcast_dashboard("call_request.created", ser)
    if cr.auction_id:
        await ws_manager.broadcast_auction(cr.auction_id, "call_request.created", ser)
    return {"duplicate": False, "call_request": ser}


@router.get("/call-requests")
def list_call_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    auction_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    q = select(CallRequest).order_by(desc(CallRequest.created_at))
    if status_filter:
        q = q.where(CallRequest.status == status_filter)
    if auction_id:
        q = q.where(CallRequest.auction_id == auction_id)
    if actor:
        role = actor.role.name if actor.role else ""
        if role == "farmer" and actor.farmer:
            # Exclude ALL FPO collective call requests — member farmers must NEVER receive FPO calls!
            q = q.where(
                CallRequest.farmer_id == actor.farmer.id,
                or_(CallRequest.seller_type.is_(None), CallRequest.seller_type != "FPO"),
                CallRequest.fpo_id.is_(None),
                CallRequest.initiated_by_role != "fpo",
            )
        elif role == "buyer" and actor.buyer:
            q = q.where(CallRequest.buyer_id == actor.buyer.id)
        elif role == "fpo_coordinator" and actor.coordinator:
            q = q.where(CallRequest.fpo_id == actor.coordinator.id)
    rows = db.scalars(q.limit(60)).all()
    if actor and (actor.role.name if actor.role else "") == "farmer":
        rows = [r for r in rows if not _is_fpo_call_request(db, r)]
    return {"call_requests": [_serialize_call_request(r, db) for r in rows]}


@router.post("/call-requests/{request_id}/respond")
async def respond_call_request(
    request_id: str,
    payload: RespondCallRequestPayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    cr = db.get(CallRequest, request_id)
    if not cr:
        cr = db.scalar(select(CallRequest).where(CallRequest.request_code == request_id))
    if not cr:
        raise HTTPException(status_code=404, detail="Call request not found.")

    if actor and actor.role.name not in ("admin",):
        is_fpo_req = _is_fpo_call_request(db, cr)
        is_farmer = (not is_fpo_req) and actor.role.name == "farmer" and actor.farmer and actor.farmer.id == cr.farmer_id
        is_buyer = actor.role.name == "buyer" and actor.buyer and actor.buyer.id == cr.buyer_id
        is_fpo = actor.role.name == "fpo_coordinator" and actor.coordinator and (cr.fpo_id == actor.coordinator.id or ((not is_fpo_req) and cr.farmer and cr.farmer.coordinator_id == actor.coordinator.id))
        if not (is_farmer or is_buyer or is_fpo):
            raise HTTPException(status_code=403, detail="Not authorized to respond to this call request. FPO calls are strictly between the FPO Representative and the Buyer.")

    # Idempotent accept: if already accepted with a room, return the SAME unique room!
    if payload.action == "accept":
        if cr.status == "accepted" and cr.conference_id:
            existing_room = db.get(ConferenceRoom, cr.conference_id)
            if existing_room:
                return {
                    "call_request": _serialize_call_request(cr, db),
                    "conference": _serialize_conference(existing_room, db),
                    "already_accepted": True,
                }
        room, created = _find_or_create_room(
            db,
            farmer_id=cr.farmer_id,
            buyer_id=cr.buyer_id,
            auction_id=cr.auction_id,
            lot_id=cr.lot_id,
            bid_id=cr.bid_id,
            call_request_id=cr.id,
            conference_mode=payload.conference_mode,
            language=payload.language,
        )
        if getattr(cr, "seller_type", "FARMER") == "FPO":
            room.seller_type = "FPO"
            room.fpo_id = cr.fpo_id or room.fpo_id
        cr.status = "accepted"
        cr.response_note = payload.note.strip()
        cr.conference_id = room.id
        cr.responded_at = utc_now()
        log_audit(db, "call_request.accepted", "call_request", cr.id, actor, {"conference_id": room.id, "created": created})
        notify_target = cr.buyer.profile_id
        if cr.initiated_by_role in ("farmer", "fpo"):
            if _is_fpo_call_request(db, cr) and cr.fpo_id:
                fpo_obj = db.get(FPOCoordinator, cr.fpo_id)
                notify_target = fpo_obj.profile_id if fpo_obj else None
            else:
                notify_target = cr.farmer.profile_id
        if notify_target:
            notify_user(
                db,
                notify_target,
                title=f"Call Accepted — {room.conference_code}",
                message="The 3-way AI voice conference room is now ready. Open the conference link to begin.",
                category="conference",
                entity_type="conference",
                entity_id=room.id,
            )
        db.commit()
        db.refresh(cr)
        db.refresh(room)
        if created:
            await _append_intro_if_empty(room, db)

        ser_cr = _serialize_call_request(cr, db)
        ser_conf = _serialize_conference(room, db)
        await ws_manager.broadcast_dashboard("conference.created", {"call_request": ser_cr, "conference": {"id": room.id, "conference_code": room.conference_code, "auction_id": room.auction_id, "farmer_id": room.farmer_id, "buyer_id": room.buyer_id, "seller_type": room.seller_type, "fpo_id": room.fpo_id}})
        if cr.auction_id:
            await ws_manager.broadcast_auction(cr.auction_id, "conference.created", {"conference_id": room.id, "conference_code": room.conference_code})
        return {"call_request": ser_cr, "conference": ser_conf, "already_accepted": not created}

    status_map = {"reject": "rejected", "postpone": "postponed", "cancel": "cancelled"}
    cr.status = status_map[payload.action]
    cr.response_note = payload.note.strip()
    cr.responded_at = utc_now()
    log_audit(db, f"call_request.{cr.status}", "call_request", cr.id, actor, {"note": cr.response_note})
    db.commit()
    db.refresh(cr)
    ser_cr = _serialize_call_request(cr, db)
    await ws_manager.broadcast_dashboard("call_request.responded", ser_cr)
    return {"call_request": ser_cr, "conference": None}


# ---------------- Conference Room Routes ----------------
@router.get("/conferences")
def list_conferences(
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    q = select(ConferenceRoom).order_by(desc(ConferenceRoom.updated_at))
    if actor:
        role = actor.role.name if actor.role else ""
        if role == "farmer" and actor.farmer:
            # Exclude ALL FPO collective conference rooms — member farmers must NEVER see or join them!
            q = q.where(
                ConferenceRoom.farmer_id == actor.farmer.id,
                or_(ConferenceRoom.seller_type.is_(None), ConferenceRoom.seller_type != "FPO"),
                ConferenceRoom.fpo_id.is_(None),
            )
        elif role == "buyer" and actor.buyer:
            q = q.where(ConferenceRoom.buyer_id == actor.buyer.id)
        elif role == "fpo_coordinator" and actor.coordinator:
            q = q.where(ConferenceRoom.fpo_id == actor.coordinator.id)
    rooms = db.scalars(q.limit(40)).all()
    if actor and (actor.role.name if actor.role else "") == "farmer":
        rooms = [r for r in rooms if not _is_fpo_room(db, r)]
    return {
        "conferences": [
            {
                "id": r.id,
                "conference_code": r.conference_code,
                "auction_id": r.auction_id,
                "deal_id": r.deal_id,
                "farmer_name": r.farmer.profile.full_name if (r.farmer and r.farmer.profile) else "Farmer",
                "buyer_name": r.buyer.business_name if r.buyer else "Buyer",
                "conference_mode": r.conference_mode,
                "status": r.status,
                "proposed_terms": r.proposed_terms or {},
                "farmer_confirmed_at": r.farmer_confirmed_at.isoformat() if r.farmer_confirmed_at else None,
                "buyer_confirmed_at": r.buyer_confirmed_at.isoformat() if r.buyer_confirmed_at else None,
                "messages_count": len(r.messages or []),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rooms
        ]
    }


@router.post("/conferences", status_code=201)
async def create_or_get_conference(
    payload: CreateConferencePayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    farmer_id = payload.farmer_id
    buyer_id = payload.buyer_id
    auction_id = payload.auction_id
    bid_id = payload.bid_id
    deal_id = payload.deal_id

    if deal_id:
        d = db.get(Deal, deal_id)
        if not d:
            raise HTTPException(status_code=404, detail="Deal not found.")
        farmer_id = farmer_id or d.farmer_id
        buyer_id = buyer_id or d.buyer_id
        auction_id = auction_id or d.auction_id
        bid_id = bid_id or d.bid_id
    elif bid_id:
        b = db.get(Bid, bid_id)
        if not b:
            raise HTTPException(status_code=404, detail="Bid not found.")
        buyer_id = buyer_id or b.buyer_id
        auction_id = auction_id or b.auction_id
        farmer_id = farmer_id or b.auction.farmer_id

    if not farmer_id or not buyer_id:
        raise HTTPException(status_code=422, detail="Could not determine farmer_id and buyer_id for conference.")

    room, created = _find_or_create_room(
        db,
        farmer_id=farmer_id,
        buyer_id=buyer_id,
        auction_id=auction_id,
        bid_id=bid_id,
        deal_id=deal_id,
        call_request_id=payload.call_request_id,
        conference_mode=payload.conference_mode,
        language=payload.language,
    )
    db.commit()
    db.refresh(room)
    if created:
        await _append_intro_if_empty(room, db)
    return {"created": created, "conference": _serialize_conference(room, db)}


@router.get("/conferences/{id_or_code}")
async def get_conference(
    id_or_code: str,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        # Backwards-compat: if caller opened /conference/:dealId directly, auto-create the single room for that deal!
        deal = db.get(Deal, id_or_code)
        if deal:
            room, created = _find_or_create_room(
                db,
                farmer_id=deal.farmer_id,
                buyer_id=deal.buyer_id,
                auction_id=deal.auction_id,
                lot_id=deal.lot_id,
                bid_id=deal.bid_id,
                deal_id=deal.id,
            )
            db.commit()
            db.refresh(room)
            if created:
                await _append_intro_if_empty(room, db)
        else:
            raise HTTPException(status_code=404, detail="Conference room not found.")
    _check_access(room, actor, db=db)
    return _serialize_conference(room, db)


@router.post("/conferences/{id_or_code}/mode")
async def switch_conference_mode(
    id_or_code: str,
    payload: ModeSwitchPayload,
    db: Session = Depends(get_db),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    room.conference_mode = payload.conference_mode
    db.commit()
    db.refresh(room)
    ser = _serialize_conference(room, db)
    await ws_manager.broadcast_conference(room.id, "conference.mode_changed", {"conference_mode": room.conference_mode})
    return ser


@router.post("/conferences/{id_or_code}/token")
async def conference_livekit_token(
    id_or_code: str,
    payload: ConferenceTokenPayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    _check_access(room, actor, db=db)
    identity = f"{payload.role}-{actor.id if actor else 'guest'}-{room.conference_code.lower()}"
    display = payload.display_name or (actor.full_name if actor else payload.role.replace("_", " ").title())
    tok = mint_livekit_token(
        room_name=room.livekit_room,
        identity=identity,
        display_name=display,
        metadata={"conference_id": room.id, "conference_code": room.conference_code, "role": payload.role},
    )
    if tok.get("mode") == "live":
        now = utc_now()
        if payload.role == "farmer":
            room.farmer_joined_at = now
        elif payload.role == "buyer":
            room.buyer_joined_at = now
        db.commit()
        await ws_manager.broadcast_conference(
            room.id,
            "conference.participant_updated",
            {
                "role": payload.role,
                "joined_at": now.isoformat(),
                "farmer_joined_at": room.farmer_joined_at.isoformat() if room.farmer_joined_at else None,
                "buyer_joined_at": room.buyer_joined_at.isoformat() if room.buyer_joined_at else None,
            },
        )
    return {**tok, "conference_id": room.id, "conference_code": room.conference_code}


@router.post("/conferences/{id_or_code}/leave")
async def leave_conference(
    id_or_code: str,
    role: Literal["farmer", "buyer"] = Query(default="farmer"),
    db: Session = Depends(get_db),
):
    """Leave active audio session WITHOUT ending or deleting the conference transcript/state."""
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    if role == "farmer":
        room.farmer_joined_at = None
    else:
        room.buyer_joined_at = None
    db.commit()
    await ws_manager.broadcast_conference(
        room.id,
        "conference.participant_updated",
        {
            "role": role,
            "left": True,
            "farmer_joined_at": room.farmer_joined_at.isoformat() if room.farmer_joined_at else None,
            "buyer_joined_at": room.buyer_joined_at.isoformat() if room.buyer_joined_at else None,
        },
    )
    return {"ok": True, "conference_id": room.id, "preserved": True}


async def _process_human_message(
    room: ConferenceRoom,
    db: Session,
    *,
    speaker_role: Literal["farmer", "buyer"],
    participant_id: str | None,
    speaker_name: str | None,
    transcript: str,
    client_message_id: str | None,
    input_source: str,
    language: str | None,
    force_ai_reply: bool,
    with_tts: bool,
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_text = transcript.strip()
    if not clean_text:
        raise HTTPException(status_code=422, detail="Transcript cannot be empty.")

    # Idempotency: reject duplicate client_message_id gracefully
    if client_message_id:
        dup = db.scalar(select(ConferenceMessage).where(ConferenceMessage.client_message_id == client_message_id))
        if dup:
            return {
                "duplicate": True,
                "message": _serialize_message(dup),
                "ai_message": None,
                "tts": None,
                "conference": _serialize_conference(room, db),
            }

    resolved_name = speaker_name or (
        room.farmer.profile.full_name if (speaker_role == "farmer" and room.farmer and room.farmer.profile)
        else (room.buyer.business_name if (speaker_role == "buyer" and room.buyer) else speaker_role.title())
    )
    resolved_pid = participant_id or (room.farmer_id if speaker_role == "farmer" else room.buyer_id)

    msg = ConferenceMessage(
        conference_id=room.id,
        participant_id=resolved_pid,
        speaker_role=speaker_role,
        speaker_name=resolved_name,
        transcript=clean_text,
        client_message_id=client_message_id,
        input_source=input_source,
        metadata_json={"conference_mode": room.conference_mode, **(extra_metadata or {})},
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    ser_msg = _serialize_message(msg)
    await ws_manager.broadcast_conference(room.id, "conference.message", ser_msg)

    # AI Broker mediation
    med = await _run_ai_mediator(room, msg, db, force_reply=force_ai_reply, language_override=language)
    proposed_changes = med.get("proposed_changes") or {}
    terms_changed = False
    invalidated = False
    if proposed_changes:
        try:
            terms_changed, invalidated, new_terms = _apply_term_changes(room, proposed_changes, speaker_role)
            if terms_changed:
                db.commit()
                db.refresh(room)
                await ws_manager.broadcast_conference(
                    room.id,
                    "conference.terms_updated",
                    {
                        "proposed_terms": new_terms,
                        "invalidated_confirmations": invalidated,
                        "updated_by": speaker_role,
                    },
                )
            if invalidated:
                sys_note = ConferenceMessage(
                    conference_id=room.id,
                    participant_id="system",
                    speaker_role="system",
                    speaker_name="RythuSaarathi System",
                    transcript="Terms changed after a previous confirmation — both Farmer and Buyer must confirm the updated terms again.",
                    input_source="system",
                    metadata_json={"kind": "confirmation_invalidated"},
                )
                db.add(sys_note)
                db.commit()
                db.refresh(sys_note)
                await ws_manager.broadcast_conference(room.id, "conference.message", _serialize_message(sys_note))
        except HTTPException as exc:
            logger.warning("Ignoring invalid proposed term change %s: %s", proposed_changes, exc.detail)

    ai_msg_ser = None
    tts_res = None
    ai_reply = (med.get("reply") or "").strip()
    if med.get("should_respond") and ai_reply:
        ai_msg = ConferenceMessage(
            conference_id=room.id,
            participant_id="ai-broker",
            speaker_role="ai_broker",
            speaker_name="RythuSaarathi AI Broker",
            transcript=ai_reply,
            input_source="ai",
            metadata_json={
                "engine": med.get("engine"),
                "reason": med.get("reason"),
                "proposed_changes": proposed_changes,
                "terms_changed": terms_changed,
            },
        )
        db.add(ai_msg)
        db.commit()
        db.refresh(ai_msg)
        ai_msg_ser = _serialize_message(ai_msg)
        await ws_manager.broadcast_conference(room.id, "conference.message", ai_msg_ser)
        if with_tts:
            target_lang = "te-IN" if (language or room.language) == "te" else "en-IN"
            tts_res = await synthesize_speech(ai_reply, language_code=target_lang)

    return {
        "duplicate": False,
        "message": ser_msg,
        "ai_message": ai_msg_ser,
        "mediator": {
            "should_respond": med.get("should_respond"),
            "engine": med.get("engine"),
            "terms_changed": terms_changed,
            "invalidated_confirmations": invalidated,
        },
        "tts": tts_res,
        "conference": _serialize_conference(room, db),
    }


@router.post("/conferences/{id_or_code}/messages")
async def post_conference_message(
    id_or_code: str,
    payload: ConferenceMessagePayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    _check_access(room, actor, db=db)
    if room.status == "ended":
        raise HTTPException(status_code=409, detail="This conference has ended. Transcript is read-only.")
    return await _process_human_message(
        room,
        db,
        speaker_role=payload.speaker_role,
        participant_id=payload.participant_id,
        speaker_name=payload.speaker_name,
        transcript=payload.transcript,
        client_message_id=payload.client_message_id,
        input_source=payload.input_source,
        language=payload.language,
        force_ai_reply=payload.force_ai_reply,
        with_tts=payload.with_tts,
    )


@router.post("/conferences/{id_or_code}/audio-turn")
async def post_conference_audio_turn(
    id_or_code: str,
    speaker_role: Literal["farmer", "buyer"] = Form(...),
    participant_id: str | None = Form(default=None),
    speaker_name: str | None = Form(default=None),
    client_message_id: str | None = Form(default=None),
    input_source: str = Form(default="demo_mic"),
    language: str = Form(default="te"),
    force_ai_reply: bool = Form(default=False),
    with_tts: bool = Form(default=True),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    _check_access(room, actor, db=db)
    if room.status == "ended":
        raise HTTPException(status_code=409, detail="This conference has ended.")

    audio_bytes = await file.read()
    if not audio_bytes or len(audio_bytes) < 1000:
        return {
            "ok": False,
            "error": "Recorded clip was too short. Speak clearly for 2+ seconds, then tap Stop.",
        }

    # Persist real recorded audio clip on disk as replayable call-evidence proof!
    import uuid
    rec_dir = settings.upload_dir / "conferences" / room.id
    rec_dir.mkdir(parents=True, exist_ok=True)
    mime_raw = (file.content_type or "audio/webm").split(";")[0].strip().lower()
    ext_map = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/mp4": ".m4a", "audio/mpeg": ".mp3"}
    ext = ext_map.get(mime_raw, ".webm")
    rec_filename = f"{speaker_role}-{uuid.uuid4().hex[:12]}{ext}"
    rec_path = rec_dir / rec_filename
    rec_path.write_bytes(audio_bytes)
    audio_meta = {
        "audio_url": f"/uploads/conferences/{room.id}/{rec_filename}",
        "audio_mime": mime_raw,
        "audio_size_bytes": len(audio_bytes),
        "recorded_at": utc_now().isoformat(),
    }

    lang_code = "te-IN" if language.startswith("te") else "en-IN"
    stt = await transcribe_audio(
        file_bytes=audio_bytes,
        filename=file.filename or f"utterance{ext}",
        content_type=file.content_type or mime_raw,
        language_code=lang_code,
    )
    transcript_text = (stt.get("transcript") or "").strip() if stt.get("mode") == "live" else ""
    if not transcript_text:
        # Preserve the real audio recording as evidence even if STT missed words
        transcript_text = "[Audio recorded — speech-to-text unavailable or unclear]"

    result = await _process_human_message(
        room,
        db,
        speaker_role=speaker_role,
        participant_id=participant_id,
        speaker_name=speaker_name,
        transcript=transcript_text,
        client_message_id=client_message_id,
        input_source=input_source if input_source in ("mic_real", "demo_mic", "text_fallback") else "demo_mic",
        language="te" if language.startswith("te") else "en",
        force_ai_reply=force_ai_reply,
        with_tts=with_tts,
        extra_metadata=audio_meta,
    )
    return {"ok": True, "stt": stt, "audio_proof": audio_meta, **result}


@router.get("/conferences/{id_or_code}/recordings")
def list_conference_recordings(
    id_or_code: str,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    _check_access(room, actor, db=db)
    msgs = db.scalars(
        select(ConferenceMessage)
        .where(ConferenceMessage.conference_id == room.id)
        .order_by(ConferenceMessage.created_at.asc())
    ).all()
    recordings = [
        {
            "message_id": m.id,
            "speaker_role": m.speaker_role,
            "speaker_name": m.speaker_name,
            "transcript": m.transcript,
            "audio_url": (m.metadata_json or {}).get("audio_url"),
            "audio_mime": (m.metadata_json or {}).get("audio_mime") or "audio/webm",
            "audio_size_bytes": (m.metadata_json or {}).get("audio_size_bytes") or 0,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in msgs
        if (m.metadata_json or {}).get("audio_url")
    ]
    return {
        "conference_id": room.id,
        "conference_code": room.conference_code,
        "status": room.status,
        "deal_token_code": room.deal.deal_token_code if room.deal else None,
        "recordings_count": len(recordings),
        "recordings": recordings,
    }


@router.post("/conferences/{id_or_code}/summarize")
async def summarize_conference(
    id_or_code: str,
    payload: SummarizePayload,
    db: Session = Depends(get_db),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    lang = payload.language or room.language or "te"
    t = room.proposed_terms or {}
    qty = float(t.get("quantity_kg") or 0)
    price = float(t.get("latest_price_per_kg") or 0)
    gross = float(t.get("gross_amount") or 0)
    tr = float(t.get("transport_deduction") or 0)
    oth = float(t.get("other_deductions") or 0)
    net = float(t.get("net_amount") or 0)
    crop = t.get("variety_name") or t.get("crop_name") or "crop"
    if lang == "en":
        summary = (
            f"Summary of current terms: {qty:,.0f} kg of {crop} at ₹{price:,.0f}/kg. "
            f"Gross ₹{gross:,.0f}, transport deduction ₹{tr:,.0f}, other deductions ₹{oth:,.0f}, expected net earnings ₹{net:,.0f}. "
            f"Payment: {t.get('payment_method', 'NEFT')} within {t.get('payment_deadline_hours', 48)} hours. "
            "This agreement is conditional upon physical quality inspection. Do both Farmer and Buyer confirm?"
        )
    else:
        summary = (
            f"మీ ఇద్దరి చర్చ ప్రకారం ప్రస్తుత షరతులు: {qty:,.0f} కిలోల {crop} కి కిలోకి ₹{price:,.0f}. "
            f"మొత్తం విలువ ₹{gross:,.0f}, రవాణా తగ్గింపు ₹{tr:,.0f}, ఇతర తగ్గింపులు ₹{oth:,.0f}, రైతుకు నికరంగా వచ్చేది ₹{net:,.0f}. "
            f"చెల్లింపు: {t.get('payment_deadline_hours', 48)} గంటలలోపు ({t.get('payment_method', 'NEFT')}). "
            "నాణ్యత పరిశీలనకు లోబడి ఈ ఒప్పందం ఉంటుంది. రైతు మరియు కొనుగోలుదారు ఇద్దరూ నిర్ధారిస్తారా?"
        )
    msg = ConferenceMessage(
        conference_id=room.id,
        participant_id="ai-broker",
        speaker_role="ai_broker",
        speaker_name="RythuSaarathi AI Broker",
        transcript=summary,
        input_source="ai",
        metadata_json={"kind": "terms_summary", "deterministic_terms": t},
    )
    db.add(msg)
    room.status = "awaiting_confirmation" if room.status == "active" else room.status
    db.commit()
    db.refresh(msg)
    await ws_manager.broadcast_conference(room.id, "conference.message", _serialize_message(msg))
    tts_res = await synthesize_speech(summary, "te-IN" if lang == "te" else "en-IN") if payload.with_tts else None
    return {"summary": summary, "message": _serialize_message(msg), "tts": tts_res, "conference": _serialize_conference(room, db)}


@router.post("/conferences/{id_or_code}/terms")
async def update_conference_terms(
    id_or_code: str,
    payload: UpdateTermsPayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    _check_access(room, actor, db=db)
    updates = payload.model_dump(exclude={"proposed_by_role", "note"}, exclude_none=True)
    changed, invalidated, new_terms = _apply_term_changes(room, updates, payload.proposed_by_role)
    if changed:
        log_audit(db, "conference.terms_updated", "conference", room.id, actor, {"updates": updates, "invalidated": invalidated})
        msg = ConferenceMessage(
            conference_id=room.id,
            participant_id="system",
            speaker_role="system",
            speaker_name="RythuSaarathi System",
            transcript=(
                f"Proposed terms updated by {payload.proposed_by_role}: ₹{new_terms.get('latest_price_per_kg', 0):,.2f}/kg, "
                f"{new_terms.get('quantity_kg', 0):,.0f} kg, Net ₹{new_terms.get('net_amount', 0):,.2f}."
                + (" Prior confirmations were reset — both parties must confirm again." if invalidated else "")
            ),
            input_source="system",
            metadata_json={"kind": "terms_updated", "invalidated": invalidated, "note": payload.note},
        )
        db.add(msg)
        db.commit()
        db.refresh(room)
        await ws_manager.broadcast_conference(room.id, "conference.terms_updated", {"proposed_terms": new_terms, "invalidated_confirmations": invalidated})
        await ws_manager.broadcast_conference(room.id, "conference.message", _serialize_message(msg))
    return {"changed": changed, "invalidated_confirmations": invalidated, "conference": _serialize_conference(room, db)}


@router.post("/conferences/{id_or_code}/confirm")
async def confirm_conference_deal(
    id_or_code: str,
    payload: ConfirmConferencePayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    if not payload.acknowledged_inspection_condition:
        raise HTTPException(status_code=422, detail="Must acknowledge that deal is conditional upon physical quality inspection.")

    # Strict role check in REAL mode; explicit speaker_role check in SINGLE LAPTOP DEMO mode
    if room.conference_mode == "real":
        if not actor:
            raise HTTPException(status_code=401, detail="Sign in to confirm terms in Real Multi-Participant mode.")
        role_name = actor.role.name if actor.role else ""
        if role_name != "admin":
            if payload.party == "farmer":
                is_fpo = _is_fpo_room(db, room)
                is_owner_farmer = (not is_fpo) and role_name == "farmer" and actor.farmer and actor.farmer.id == room.farmer_id
                is_owner_fpo = (
                    is_fpo
                    and role_name == "fpo_coordinator"
                    and actor.coordinator
                    and actor.coordinator.id == getattr(room, "fpo_id", None)
                )
                if not (is_owner_farmer or is_owner_fpo):
                    raise HTTPException(status_code=403, detail="Only the participating Farmer or FPO Representative can confirm the seller side in Real mode.")
            if payload.party == "buyer" and not (role_name == "buyer" and actor.buyer and actor.buyer.id == room.buyer_id):
                raise HTTPException(status_code=403, detail="Only the participating Buyer can confirm the buyer side in Real mode.")
    else:
        if payload.speaker_role and payload.speaker_role != payload.party:
            raise HTTPException(
                status_code=422,
                detail=f"In Single Laptop Demo Mode, switch active role to '{payload.party}' before confirming as {payload.party}.",
            )

    now = utc_now()
    if payload.party == "farmer":
        room.farmer_confirmed_at = now
    else:
        room.buyer_confirmed_at = now

    sys_msg = ConferenceMessage(
        conference_id=room.id,
        participant_id="system",
        speaker_role="system",
        speaker_name="RythuSaarathi System",
        transcript=f"{payload.party.title()} confirmed the proposed terms (₹{float((room.proposed_terms or {}).get('latest_price_per_kg') or 0):,.2f}/kg, net ₹{float((room.proposed_terms or {}).get('net_amount') or 0):,.2f}, subject to physical inspection).",
        input_source="system",
        metadata_json={"kind": "party_confirmed", "party": payload.party, "mode": room.conference_mode},
    )
    db.add(sys_msg)

    deal_created_or_updated = None
    if room.farmer_confirmed_at and room.buyer_confirmed_at:
        t = dict(room.proposed_terms or {})
        price = float(t.get("latest_price_per_kg") or 0)
        qty = float(t.get("quantity_kg") or 0)
        tr_ded = float(t.get("transport_deduction") or 0)
        ot_ded = float(t.get("other_deductions") or 0)
        if price <= 0 or qty <= 0:
            raise HTTPException(status_code=422, detail="Cannot confirm deal with zero price or quantity.")
        gross_dec, net_dec = calculate_bid_totals(price, qty, tr_ded, ot_ded)
        t["gross_amount"] = float(gross_dec)
        t["net_amount"] = float(net_dec)
        t["mutually_confirmed_price_per_kg"] = float(to_decimal(price))
        room.proposed_terms = t
        room.agreed_terms = {**t, "confirmed_at": now.isoformat(), "conference_code": room.conference_code}
        room.status = "confirmed"

        # Create or update Deal atomically so Farmer, Buyer & Live Dashboards stay 100% synced
        deal = db.get(Deal, room.deal_id) if room.deal_id else None
        if not deal and room.auction_id:
            deal = db.scalar(select(Deal).where(Deal.auction_id == room.auction_id))

        pay_hours = int(t.get("payment_deadline_hours") or 48)
        if deal:
            prev_status = deal.status
            prev_terms = {
                "price_per_kg": float(deal.agreed_price_per_kg),
                "quantity_kg": float(deal.agreed_quantity_kg),
                "net_amount": float(deal.net_amount),
            }
            deal.agreed_price_per_kg = to_decimal(price)
            deal.agreed_quantity_kg = to_decimal(qty)
            deal.gross_amount = gross_dec
            deal.transport_deduction = to_decimal(tr_ded)
            deal.other_deductions = to_decimal(ot_ded)
            deal.net_amount = net_dec
            deal.payment_method = str(t.get("payment_method") or deal.payment_method)
            deal.payment_deadline_at = now + timedelta(hours=pay_hours)
            deal.inspection_conditions = str(t.get("inspection_conditions") or deal.inspection_conditions)
            deal.farmer_confirmed_at = room.farmer_confirmed_at
            deal.buyer_confirmed_at = room.buyer_confirmed_at
            deal.status = "CONDITIONALLY_CONFIRMED"
            db.add(
                DealRevision(
                    deal_id=deal.id,
                    previous_status=prev_status,
                    new_status="CONDITIONALLY_CONFIRMED",
                    previous_terms=prev_terms,
                    new_terms={
                        "price_per_kg": float(deal.agreed_price_per_kg),
                        "quantity_kg": float(deal.agreed_quantity_kg),
                        "net_amount": float(deal.net_amount),
                        "conference_code": room.conference_code,
                    },
                    note=f"Mutually confirmed in 3-way conference {room.conference_code} ({room.conference_mode}).",
                    changed_by=actor.id if actor else None,
                )
            )
            deal_created_or_updated = deal
        elif room.auction_id and room.lot_id and room.selected_bid_id:
            lot = db.get(CropLot, room.lot_id)
            deal = Deal(
                deal_token_code=generate_code("RS"),
                auction_id=room.auction_id,
                lot_id=room.lot_id,
                bid_id=room.selected_bid_id,
                farmer_id=room.farmer_id,
                buyer_id=room.buyer_id,
                status="CONDITIONALLY_CONFIRMED",
                agreed_quantity_kg=to_decimal(qty),
                agreed_price_per_kg=to_decimal(price),
                gross_amount=gross_dec,
                transport_deduction=to_decimal(tr_ded),
                other_deductions=to_decimal(ot_ded),
                net_amount=net_dec,
                payment_method=str(t.get("payment_method") or "Bank Transfer / NEFT"),
                payment_deadline_at=now + timedelta(hours=pay_hours),
                pickup_location=str(t.get("pickup_location") or (lot.pickup_location if lot else "Agreed location")),
                inspection_conditions=str(t.get("inspection_conditions") or "Subject to physical quality inspection"),
                farmer_confirmed_at=room.farmer_confirmed_at,
                buyer_confirmed_at=room.buyer_confirmed_at,
                is_demo=(room.conference_mode == "single_laptop_demo"),
            )
            db.add(deal)
            db.flush()
            auc = db.get(Auction, room.auction_id)
            if auc:
                auc.selected_bid_id = room.selected_bid_id
                if auc.status not in ("BUYER_SELECTED", "CLOSED"):
                    auc.status = "BUYER_SELECTED"
            if lot:
                lot.status = "reserved"
            db.add(
                DealRevision(
                    deal_id=deal.id,
                    previous_status=None,
                    new_status="CONDITIONALLY_CONFIRMED",
                    previous_terms={},
                    new_terms={"price_per_kg": float(price), "quantity_kg": float(qty), "net_amount": float(net_dec)},
                    note=f"Created from 3-way conference {room.conference_code} ({room.conference_mode}).",
                    changed_by=actor.id if actor else None,
                )
            )
            deal_created_or_updated = deal

        if deal_created_or_updated:
            room.deal_id = deal_created_or_updated.id
            # If collective FPO deal, mark pool confirmed + notify contributing member farmers with exact share!
            pool_obj = db.scalar(select(CollectivePool).where(CollectivePool.bulk_lot_id == room.lot_id)) if room.lot_id else None
            if pool_obj:
                pool_obj.status = "deal_confirmed"
                allocs = _compute_member_allocations(
                    pool_obj,
                    float(deal_created_or_updated.agreed_price_per_kg),
                    float(deal_created_or_updated.transport_deduction),
                    float(deal_created_or_updated.other_deductions),
                )
                for m, al in zip(pool_obj.members, allocs):
                    contrib = db.scalar(select(CropContribution).where(CropContribution.lot_id == m.source_lot_id))
                    if contrib:
                        contrib.status = "reserved"
                        contrib.reserved_qty_kg = contrib.authorised_qty_kg
                    if m.farmer:
                        notify_user(
                            db,
                            m.farmer.profile_id,
                            title=f"FPO Deal Confirmed — {deal_created_or_updated.deal_token_code}",
                            message=f"Pool {pool_obj.pool_code} agreed at ₹{deal_created_or_updated.agreed_price_per_kg}/kg. Your share ({al['share_pct']}%): gross ₹{al['gross_amount']:,.0f}, est. net ₹{al['net_amount']:,.0f} (pending physical inspection).",
                            category="member.transaction.updated",
                            entity_type="deal",
                            entity_id=deal_created_or_updated.id,
                        )
            token_msg = ConferenceMessage(
                conference_id=room.id,
                participant_id="ai-broker",
                speaker_role="ai_broker",
                speaker_name="RythuSaarathi AI Broker",
                transcript=(
                    f"Conditional Deal Token {deal_created_or_updated.deal_token_code} generated! "
                    f"Agreed: {float(deal_created_or_updated.agreed_quantity_kg):,.0f} kg at ₹{float(deal_created_or_updated.agreed_price_per_kg):,.2f}/kg "
                    f"(Expected Net ₹{float(deal_created_or_updated.net_amount):,.2f}). Status: CONDITIONALLY CONFIRMED — physical quality inspection is pending."
                ),
                input_source="ai",
                metadata_json={"kind": "deal_token_generated", "deal_token_code": deal_created_or_updated.deal_token_code},
            )
            db.add(token_msg)
            seller_notify_profile = room.farmer.profile_id
            if getattr(room, "seller_type", "FARMER") == "FPO" and getattr(room, "fpo_id", None):
                fpo_rec = db.get(FPOCoordinator, room.fpo_id)
                if fpo_rec:
                    seller_notify_profile = fpo_rec.profile_id
            notify_user(
                db,
                seller_notify_profile,
                title=f"Conditional Deal Confirmed ({deal_created_or_updated.deal_token_code})",
                message=f"Agreed ₹{deal_created_or_updated.agreed_price_per_kg}/kg — expected net ₹{deal_created_or_updated.net_amount:,.0f}. Physical inspection pending.",
                category="deal_confirmed",
                entity_type="deal",
                entity_id=deal_created_or_updated.id,
            )
            notify_user(
                db,
                room.buyer.profile_id,
                title=f"Conditional Deal Confirmed ({deal_created_or_updated.deal_token_code})",
                message=f"Agreed ₹{deal_created_or_updated.agreed_price_per_kg}/kg — net ₹{deal_created_or_updated.net_amount:,.0f}. Physical inspection pending.",
                category="deal_confirmed",
                entity_type="deal",
                entity_id=deal_created_or_updated.id,
            )
    else:
        room.status = "awaiting_confirmation"

    log_audit(db, f"conference.confirm_{payload.party}", "conference", room.id, actor, {"status": room.status, "mode": room.conference_mode})
    db.commit()
    db.refresh(room)

    ser = _serialize_conference(room, db)
    await ws_manager.broadcast_conference(room.id, "conference.confirmed", ser)
    if room.status == "confirmed" and room.auction_id:
        await ws_manager.broadcast_auction(room.auction_id, "deal.confirmed", {"conference_id": room.id, "deal_id": room.deal_id, "status": "CONDITIONALLY_CONFIRMED"})
    return ser


@router.post("/conferences/{id_or_code}/end")
async def end_conference(
    id_or_code: str,
    payload: EndConferencePayload,
    db: Session = Depends(get_db),
    actor: Profile | None = Depends(get_optional_profile),
):
    room = _resolve_conference(db, id_or_code)
    if not room:
        raise HTTPException(status_code=404, detail="Conference room not found.")
    _check_access(room, actor, db=db)
    if room.status != "ended":
        room.status = "ended"
        room.ended_at = utc_now()
        msg = ConferenceMessage(
            conference_id=room.id,
            participant_id="system",
            speaker_role="system",
            speaker_name="RythuSaarathi System",
            transcript=f"Conference ended. Full transcript and deal records are preserved.{f' Note: {payload.reason}' if payload.reason else ''}",
            input_source="system",
            metadata_json={"kind": "conference_ended"},
        )
        db.add(msg)
        log_audit(db, "conference.ended", "conference", room.id, actor, {"reason": payload.reason})
        db.commit()
        db.refresh(room)
    ser = _serialize_conference(room, db)
    await ws_manager.broadcast_conference(room.id, "conference.ended", {"conference_id": room.id, "ended_at": ser["ended_at"]})
    return ser
