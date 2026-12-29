"""Real Voice AI pipeline for RythuSaarathi AI:
- STT: Sarvam AI (saaras:v4) primary, Gemini multimodal audio transcription fallback
- LLM: Gemini (gemini-3.5-flash-lite) with REAL structured function calling (16 tools)
- TTS: Sarvam AI (bulbul:v3) primary, Gemini TTS (gemini-3.1-flash-tts-preview -> WAV) fallback
- WebRTC Rooms: LiveKit JWT token minting for real 3-way shared browser audio rooms
Never silently invents fake buyer offers, fake transcripts, or fake call statuses.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import logging
import time
import wave
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Profile, VoiceSession
from app.services.agent_tools import GEMINI_FUNCTION_DECLARATIONS, execute_agent_tool

logger = logging.getLogger("rythubid.voice_ai")
_gemini_tts_cooldown_until: float = 0.0


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def mint_livekit_token(room_name: str, identity: str, display_name: str | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    """Generate a signed LiveKit WebRTC room JWT."""
    if not settings.livekit_configured:
        return {
            "mode": "missing_credentials",
            "room": room_name,
            "identity": identity,
            "url": None,
            "token": None,
            "notice": "LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET are not configured.",
        }
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict[str, Any] = {
        "iss": settings.livekit_api_key,
        "sub": identity,
        "name": display_name or identity,
        "nbf": now - 5,
        "exp": now + 3600,
        "video": {
            "roomJoin": True,
            "room": room_name,
            "canPublish": True,
            "canSubscribe": True,
            "canPublishData": True,
        },
        "metadata": json.dumps(metadata or {}),
    }
    enc_h = _b64url(json.dumps(header, separators=(",", ":")).encode())
    enc_p = _b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(settings.livekit_api_secret.encode(), f"{enc_h}.{enc_p}".encode(), hashlib.sha256).digest()
    return {
        "mode": "live",
        "room": room_name,
        "identity": identity,
        "url": settings.livekit_url,
        "token": f"{enc_h}.{enc_p}.{_b64url(sig)}",
    }


async def transcribe_audio(
    file_bytes: bytes,
    filename: str = "utterance.webm",
    content_type: str = "audio/webm",
    language_code: str = "te-IN",
) -> dict[str, Any]:
    """Real Speech-to-Text: Sarvam AI (preferred) -> Gemini multimodal audio fallback."""
    if not file_bytes or len(file_bytes) < 1000:
        return {"mode": "error", "transcript": "", "error": "Recorded clip was too short. Tap the orb, speak clearly for 2+ seconds, then tap again."}

    if settings.sarvam_configured:
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    "https://api.sarvam.ai/speech-to-text",
                    headers={"api-subscription-key": settings.sarvam_api_key},
                    files={"file": (filename, file_bytes, content_type)},
                    data={"model": settings.sarvam_stt_model, "mode": "transcribe", "language_code": language_code},
                )
                resp.raise_for_status()
                data = resp.json()
                return {
                    "mode": "live",
                    "engine": "sarvam",
                    "transcript": (data.get("transcript") or "").strip(),
                    "language_code": data.get("language_code", language_code),
                }
        except Exception as exc:
            logger.warning("Sarvam STT failed, checking Gemini fallback: %s", exc)

    if settings.gemini_configured:
        mime = content_type.split(";")[0].strip() or "audio/webm"
        if mime not in ("audio/webm", "audio/wav", "audio/mp3", "audio/mpeg", "audio/ogg", "audio/mp4", "audio/aac"):
            mime = "audio/webm"
        lang_label = "Telugu (తెలుగు script with standard numerals like 20, 160)" if language_code.startswith("te") else "English"
        prompt = (
            f"Transcribe this agricultural speaker audio accurately into {lang_label}. "
            "Output ONLY the spoken transcript text — no commentary, no translation, no quotes. "
            "If the audio is silent or unintelligible, return empty text."
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    url,
                    params={"key": settings.google_api_key},
                    json={
                        "contents": [
                            {
                                "role": "user",
                                "parts": [
                                    {"text": prompt},
                                    {"inlineData": {"mimeType": mime, "data": base64.b64encode(file_bytes).decode("ascii")}},
                                ],
                            }
                        ],
                        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 300},
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    transcript = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                    return {
                        "mode": "live",
                        "engine": "gemini_audio",
                        "transcript": transcript,
                        "language_code": language_code,
                    }
                logger.warning("Gemini audio STT %s: %s", resp.status_code, resp.text[:240])
                return {"mode": "error", "transcript": "", "error": f"STT service returned HTTP {resp.status_code}."}
        except Exception as exc:
            logger.warning("Gemini audio STT error: %s", exc)
            return {"mode": "error", "transcript": "", "error": f"Speech recognition failed: {exc}"}

    return {
        "mode": "missing_credentials",
        "transcript": "",
        "error": "No STT API key configured. Set SARVAM_API_KEY (recommended for Telugu) or GOOGLE_API_KEY.",
    }


async def synthesize_speech(text: str, language_code: str = "te-IN") -> dict[str, Any]:
    """Real Text-to-Speech: Sarvam AI (preferred) -> Gemini TTS (PCM->WAV) fallback."""
    clean_text = (text or "").strip()[:1800]
    if not clean_text:
        return {"mode": "error", "audio_base64": None, "error": "Empty text for TTS."}

    if settings.sarvam_configured:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.sarvam.ai/text-to-speech",
                    headers={"api-subscription-key": settings.sarvam_api_key, "Content-Type": "application/json"},
                    json={
                        "text": clean_text,
                        "target_language_code": language_code,
                        "model": settings.sarvam_tts_model,
                        "speaker": settings.sarvam_tts_speaker,
                        "pace": 1.0,
                        "speech_sample_rate": 22050,
                        "enable_preprocessing": True,
                    },
                )
                resp.raise_for_status()
                audios = resp.json().get("audios") or []
                if audios:
                    return {
                        "mode": "live",
                        "engine": "sarvam",
                        "audio_base64": audios[0],
                        "mime_type": "audio/wav",
                        "model": settings.sarvam_tts_model,
                    }
        except Exception as exc:
            logger.warning("Sarvam TTS failed, checking Gemini TTS fallback: %s", exc)

    global _gemini_tts_cooldown_until
    if settings.gemini_configured and time.monotonic() >= _gemini_tts_cooldown_until:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_tts_model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=22.0) as client:
                resp = await client.post(
                    url,
                    params={"key": settings.google_api_key},
                    json={
                        "contents": [{"parts": [{"text": clean_text}]}],
                        "generationConfig": {
                            "responseModalities": ["AUDIO"],
                            "speechConfig": {
                                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": settings.gemini_tts_voice}}
                            },
                        },
                    },
                )
                if resp.status_code == 429:
                    _gemini_tts_cooldown_until = time.monotonic() + 300.0
                    logger.warning("Gemini TTS quota reached (429); cooling down for 5 min and switching to Edge Neural TTS.")
                elif resp.status_code == 200:
                    data = resp.json()
                    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    for part in parts:
                        inline = part.get("inlineData") or {}
                        raw_b64 = inline.get("data")
                        mime = inline.get("mimeType") or "audio/l16; rate=24000"
                        if raw_b64:
                            raw_bytes = base64.b64decode(raw_b64)
                            if "l16" in mime.lower() or "pcm" in mime.lower():
                                wav_bytes = _pcm16_to_wav_bytes(raw_bytes, sample_rate=24000)
                                return {
                                    "mode": "live",
                                    "engine": "gemini_tts",
                                    "audio_base64": base64.b64encode(wav_bytes).decode("ascii"),
                                    "mime_type": "audio/wav",
                                    "model": settings.gemini_tts_model,
                                }
                            return {
                                "mode": "live",
                                "engine": "gemini_tts",
                                "audio_base64": raw_b64,
                                "mime_type": mime,
                                "model": settings.gemini_tts_model,
                            }
                logger.warning("Gemini TTS %s: %s", resp.status_code, resp.text[:220])
        except Exception as exc:
            logger.warning("Gemini TTS failed: %s", exc)

    # Reliable live neural TTS fallback (works in Desktop, Mobile, and Installed PWA without OS Telugu voices!)
    try:
        import edge_tts

        is_telugu = (language_code or "").lower().startswith("te")
        voice_name = "te-IN-ShrutiNeural" if is_telugu else "en-IN-NeerjaNeural"
        communicate = edge_tts.Communicate(clean_text, voice=voice_name, rate="+0%")
        audio_buf = bytearray()
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                audio_buf.extend(chunk["data"])
        if audio_buf:
            return {
                "mode": "live",
                "engine": "edge_tts",
                "audio_base64": base64.b64encode(bytes(audio_buf)).decode("ascii"),
                "mime_type": "audio/mpeg",
                "model": voice_name,
            }
    except Exception as exc:
        logger.warning("Edge Neural TTS fallback failed: %s", exc)

    return {
        "mode": "missing_credentials" if not (settings.sarvam_configured or settings.gemini_configured) else "fallback",
        "engine": "none",
        "audio_base64": None,
        "error": "TTS API unavailable; client may use browser Web Speech synthesis as fallback.",
    }


def _system_instruction_for_role(agent_role: str, language: str, ctx: dict[str, Any]) -> str:
    lang_desc = "natural, warm spoken Telugu (use simple digits for prices/kg so numbers are unmistakable)" if language == "te" else "clear, warm, concise spoken English"
    if agent_role == "fpo":
        return (
            "You are RythuSaarathi AI, the dedicated FPO (Farmer Producer Organisation) AI Voice Broker representing an FPO coordinator and its authorised member farmers. "
            "Always speak concisely (1–3 short sentences) because EVERY reply is converted to live speech audio! "
            f"Respond in {lang_desc}. "
            "CAPABILITIES: "
            "1. Whenever the FPO representative asks about members or available crop inventory, call `get_fpo_members` and `get_collective_inventory` — NEVER invent quantities or farmer counts! "
            "2. When they want to sell pooled inventory at a target price, call `create_collective_crop_lot` (if not pooled yet), then `find_registered_matching_buyers` to search ONLY real registered buyer accounts. "
            "3. Dynamically explain matched registered buyers (name, capacity, budget, region) and call `send_crop_proposal` when asked to send collective proposals. "
            "4. When checking bids, call `rank_bids` and `get_member_earnings_breakdown` to quote exact deterministic net collective & per-farmer share earnings. "
            "5. NEVER invent fake buyers, fake bids, or unauthorised farmer sales! "
            f"Current session state JSON: {json.dumps({k: v for k, v in ctx.items() if k not in ('matched_buyers_count', 'recommended_buyer_ids')}, ensure_ascii=False)}"
        )
    if agent_role == "buyer":
        return (
            "You are RythuSaarathi AI, a professional agricultural voice assistant for a registered Buyer. "
            "Always speak concisely (1–3 short sentences) because your response will be spoken aloud as audio. "
            f"Respond in {lang_desc}. "
            "CAPABILITIES: "
            "0. FIRST check `get_buyer_verification_status` before bidding or negotiating. If the buyer is NOT `VERIFIED`, politely explain in Telugu/English that their GST registration certificate is under review and they can update their purchasing profile now, but bidding & negotiations open after administrator approval. NEVER bypass verification. "
            "1. When the buyer tells you what crops, varieties, quantities (kg/quintal/tonne), procurement region, or max price they want to buy, call `update_buyer_purchasing_profile` to save it into the database so both Individual Farmers and FPOs dynamically match with them! "
            "2. Whenever the buyer asks about incoming offers/proposals (or at session start), call `get_incoming_farmer_proposals` and clearly distinguish whether each proposal is from an **Individual Farmer** or an **FPO Collective Lot** (with contributing farmer count & total bulk kg). "
            "3. When the buyer wants to bid on a proposal/auction, collect offered price/kg, transport responsibility/deduction, and payment timeline, call `calculate_net_earnings`, confirm, and call `submit_buyer_bid` with the exact `auction_id` from the proposal. "
            "4. NEVER invent fake farmer/FPO proposals, rival buyer names, or fake bids. "
            f"Current session state JSON: {json.dumps(ctx, ensure_ascii=False)}"
        )
    if agent_role == "deal":
        return (
            "You are RythuSaarathi AI moderating a REAL 3-way confirmation call between a Farmer and a Selected Buyer. "
            "Speak concisely (1–3 short sentences) for live voice playback. "
            f"Respond in {lang_desc}. "
            "Summarize the exact agreed price, quantity (kg), transport deductions, net earnings, payment timeline, and pickup location from the DB tools. "
            "Explicitly state the agreement is conditional upon physical quality inspection — NOT proof of payment or delivery. "
            "Use `confirm_buyer_agreement` separately when farmer confirms (`party='farmer'`) and when buyer confirms (`party='buyer'`), then call `generate_deal_token`. "
            f"Current session state JSON: {json.dumps(ctx, ensure_ascii=False)}"
        )
    return (
        "You are RythuSaarathi AI (రైతుసారథి ఏఐ), an intelligent conversational agricultural voice broker helping farmers sell ANY crop through voice. "
        "Speak concisely (1–3 short natural sentences) because EVERY reply is converted to live speech audio! "
        f"Respond in {lang_desc}. "
        "BEHAVIOR: "
        "0. Check `get_farmer_verification_status` early. If the farmer is NOT `VERIFIED`, warmly explain in Telugu/English that their farmer verification application is with their FPO officer (or guide them to `get_required_documents` — noting Aadhaar is NOT mandatory and tenant farmers can submit tenancy/officer-assisted evidence). You may collect draft crop details, but do NOT send proposals, initiate bidding, or confirm deals until `VERIFIED`. "
        "1. Understand natural speech & remember everything previously stated — NEVER repeat questions for details already in session state! "
        "2. Whenever the farmer gives or CORRECTS crop, variety, quantity, unit, location, quality, harvest date, expected price, or pickup preference, IMMEDIATELY call `update_crop_details` with the EXACT crop and variety spoken (e.g. Mango/Banganapalli, Paddy/Sona Masuri, Tomato, Onion, Red Chilli/Teja). NEVER substitute Red Chilli or Teja for another crop! "
        "3. Ask smart follow-up questions for missing info (crop & variety, quantity & unit, location, drying/quality condition, expected price/kg, pickup preference). Ask 1–2 crisp questions max. "
        "4. Before calling `confirm_crop_listing`, read back the crop, variety, normalized weight in kg, location, and expected price and ask the farmer to confirm or correct. "
        "5. Once confirmed, call `confirm_crop_listing(farmer_confirmed=true)`, then IMMEDIATELY call `find_registered_matching_buyers` to search ONLY real registered buyer accounts in the database (zero dummy data!). "
        "6. Whenever the farmer asks about buyers or matches (e.g., 'buyers ఉన్నారా?', 'match అయ్యారా?', 'check again'), ALWAYS call `find_registered_matching_buyers` FRESH — NEVER rely on any previous count in session state because new buyers may have just registered! "
        "7. Dynamically tell the farmer how many compatible registered buyers matched, mention their exact business name/crop/capacity/budget from the tool result, note they are shown in Recommendations, and ask if the farmer wants to send the crop proposal! When they say yes, call `send_crop_proposal(buyer_ids=[...])`. "
        "8. When checking or presenting bids, call `rank_bids` and NEVER invent fake buyer offers or do mental math — quote exact DB numbers including transport deductions, net earnings, payment timing, and buyer reliability! "
        "9. If farmer asks to negotiate, call `request_counter_offer`. If farmer explicitly selects a buyer (or rejects all), call `confirm_farmer_selection`, then `initiate_conference`. "
        f"Current session state JSON: {json.dumps({k: v for k, v in ctx.items() if k not in ('matched_buyers_count', 'recommended_buyer_ids')}, ensure_ascii=False)}"
    )


def _derive_stage(agent_role: str, ctx: dict[str, Any], tool_names: list[str]) -> str:
    if "generate_deal_token" in tool_names or ctx.get("deal_token_status") == "CONDITIONALLY_CONFIRMED":
        return "deal_confirmed"
    if ctx.get("conference_room") or "initiate_conference" in tool_names:
        return "conference_active"
    if "request_counter_offer" in tool_names:
        return "negotiating"
    if ctx.get("deal_id"):
        return "conference_ready"
    if ctx.get("auction_id"):
        if agent_role == "buyer":
            return "collecting_bids"
        return "collecting_bids" if "initiate_bidding" in tool_names else "waiting_for_confirmation"
    if ctx.get("lot_id"):
        return "contacting_buyers"
    if ctx.get("crop_slug") and ctx.get("quantity_kg") and (ctx.get("village") or ctx.get("location")):
        return "waiting_for_confirmation"
    return "listening"


async def run_agent_turn_with_tools(
    user_message: str,
    session: VoiceSession,
    db: Session,
    actor: Profile | None,
) -> dict[str, Any]:
    """Execute a genuine multi-turn Gemini conversation with real structured tool calling."""
    if not settings.gemini_configured:
        return {
            "mode": "missing_credentials",
            "reply": "",
            "error": "GOOGLE_API_KEY is not configured on the backend. Add it to backend/.env or voice-agent/.env.",
            "tool_calls": [],
            "extracted": session.extracted_payload or {},
            "stage": "connection_failed",
        }

    ctx = dict(session.extracted_payload or {})
    system_text = _system_instruction_for_role(session.agent_role, session.language, ctx)

    # Rebuild multi-turn memory from DB transcript (last 16 messages)
    contents: list[dict[str, Any]] = []
    for entry in (session.transcript or [])[-16:]:
        role = "user" if entry.get("speaker") == "user" else "model"
        txt = (entry.get("text") or "").strip()
        if txt:
            contents.append({"role": role, "parts": [{"text": txt}]})
    contents.append({"role": "user", "parts": [{"text": user_message}]})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    executed_tools: list[dict[str, Any]] = []
    ws_events: list[dict[str, Any]] = []
    final_reply = ""

    async with httpx.AsyncClient(timeout=28.0) as client:
        for _step in range(4):
            resp = await client.post(
                url,
                params={"key": settings.google_api_key},
                json={
                    "system_instruction": {"parts": [{"text": system_text}]},
                    "contents": contents,
                    "tools": [{"functionDeclarations": GEMINI_FUNCTION_DECLARATIONS}],
                    "generationConfig": {"temperature": 0.25, "maxOutputTokens": 450},
                },
            )
            if resp.status_code != 200:
                logger.warning("Gemini tool loop HTTP %s: %s", resp.status_code, resp.text[:300])
                return {
                    "mode": "error",
                    "reply": "",
                    "error": f"LLM returned HTTP {resp.status_code}. Check GOOGLE_API_KEY and model '{settings.gemini_model}'.",
                    "tool_calls": executed_tools,
                    "extracted": session.extracted_payload or {},
                    "stage": "connection_failed",
                }
            data = resp.json()
            candidate = (data.get("candidates") or [{}])[0]
            content = candidate.get("content") or {}
            parts = content.get("parts") or []
            if not parts:
                break

            fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not fn_calls:
                final_reply = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                break

            # Append model turn (preserving thoughtSignature if returned by Gemini 3.x)
            contents.append({"role": "model", "parts": parts})
            fn_responses: list[dict[str, Any]] = []
            for fc in fn_calls:
                fname = fc.get("name", "")
                fargs = fc.get("args") or {}
                result_obj, evts = execute_agent_tool(fname, fargs, db, session, actor)
                executed_tools.append({"name": fname, "args": fargs, "result": result_obj})
                ws_events.extend(evts)
                fn_responses.append({
                    "functionResponse": {
                        "name": fname,
                        "response": {"result": result_obj},
                    }
                })
            contents.append({"role": "user", "parts": fn_responses})
            # Refresh system state snapshot for subsequent tool reasoning
            system_text = _system_instruction_for_role(session.agent_role, session.language, session.extracted_payload or {})

    if not final_reply:
        final_reply = (
            "వివరాలను సేవ్ చేశాను. ఇంకేదైనా మార్చాలా లేదా కొనుగోలుదారుల వేలం ప్రారంభించమంటారా?"
            if session.language == "te"
            else "I have updated those details. Would you like to change anything or proceed to matching buyers?"
        )

    # Persist transcript, workflow stage, summary & last_activity in DB
    transcript = list(session.transcript or [])
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    transcript.append({"speaker": "user", "text": user_message, "ts": now_iso})
    transcript.append({
        "speaker": "ai",
        "text": final_reply,
        "tools": [t["name"] for t in executed_tools],
        "ts": now_iso,
    })
    session.transcript = transcript
    session.provider_mode = f"live:{settings.gemini_model}"
    tool_names = [t["name"] for t in executed_tools]
    stage = _derive_stage(session.agent_role, session.extracted_payload or {}, tool_names)
    session.workflow_stage = stage
    ep = session.extracted_payload or {}
    if ep.get("auction_id"):
        session.active_auction_id = ep["auction_id"]
    if ep.get("farmer_id"):
        session.farmer_id = ep["farmer_id"]
    summary_bits = []
    if ep.get("crop_name"):
        summary_bits.append(f"Crop: {ep.get('variety_name') or ep['crop_name']}")
    if ep.get("quantity_kg"):
        summary_bits.append(f"Qty: {ep['quantity_kg']} kg")
    if ep.get("village"):
        summary_bits.append(f"Location: {ep['village']}")
    if ep.get("expected_price_per_kg"):
        summary_bits.append(f"Expected: ₹{ep['expected_price_per_kg']}/kg")
    if ep.get("auction_code"):
        summary_bits.append(f"Auction: {ep['auction_code']}")
    session.conversation_summary = " | ".join(summary_bits)
    db.commit()
    db.refresh(session)

    return {
        "mode": "live",
        "model": settings.gemini_model,
        "reply": final_reply,
        "tool_calls": executed_tools,
        "extracted": session.extracted_payload or {},
        "stage": stage,
        "ws_events": ws_events,
    }


# Backwards-compatibility shim for existing /api/voice/demo/turn tests
async def generate_voice_demo_turn(agent_role: str, language: str, user_message: str, extracted_context: dict[str, Any]) -> dict[str, Any]:
    return {
        "reply": user_message,
        "mode": "live" if settings.gemini_configured else "missing_credentials",
        "extracted": extracted_context,
        "ready_to_confirm": all(k in extracted_context for k in ("crop_slug", "quantity_kg", "village")),
    }
