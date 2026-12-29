"""Tests for RythuBid AI 16 real backend agent tools, session memory, and WAV TTS wrapper."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-secret-rythubid-2026"
os.environ["DATABASE_URL"] = f"sqlite:///{(Path(__file__).parent / 'test_rb.db').as_posix()}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from sqlalchemy.orm import Session

from app.database import Base, engine
from app.integrations.voice_ai import _pcm16_to_wav_bytes
from app.models import VoiceSession
from app.seed import seed_database
from app.services.agent_tools import execute_agent_tool


@pytest.fixture(scope="module")
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as s:
        seed_database(s, force=True)
        yield s
    Base.metadata.drop_all(bind=engine)
    db_file = Path(__file__).parent / "test_rb.db"
    if db_file.exists():
        try:
            db_file.unlink()
        except OSError:
            pass


def test_pcm16_to_wav_header():
    wav = _pcm16_to_wav_bytes(b"\x00\x00" * 240, sample_rate=24000)
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"


def test_all_16_agent_tools_end_to_end(db: Session):
    sess = VoiceSession(
        session_code="RB-TEST-001",
        agent_role="farmer",
        language="te",
        channel="demo_voice",
        extracted_payload={},
        transcript=[],
    )
    db.add(sess)
    db.commit()

    # 1. Session info & update crop details (with correction!)
    r, _ = execute_agent_tool("create_farmer_session", {"farmer_name": "Ramesh Test", "language": "te"}, db, sess, None)
    assert r["status"] == "session_updated"

    r, _ = execute_agent_tool("update_crop_details", {"crop_name": "Teja Chilli", "variety_name": "Teja (S17)", "quantity": 10, "quantity_unit": "quintal", "location": "Tenali"}, db, sess, None)
    assert r["extracted"]["quantity_kg"] == 1000.0

    # Farmer corrects quantity from 10 to 20 quintals!
    r, _ = execute_agent_tool("update_crop_details", {"quantity": 20, "quantity_unit": "quintal", "expected_price_per_kg": 160, "quality_description": "Sun-dried Grade A"}, db, sess, None)
    assert r["extracted"]["quantity_kg"] == 2000.0

    # 2. Confirm listing blocked without explicit confirmation
    r, _ = execute_agent_tool("confirm_crop_listing", {"farmer_confirmed": False}, db, sess, None)
    assert r["status"] == "awaiting_confirmation"

    # Confirm listing with explicit consent
    r, _ = execute_agent_tool("confirm_crop_listing", {"farmer_confirmed": True}, db, sess, None)
    assert r["status"] == "listing_created"
    assert r["quantity_kg"] == 2000.0

    # 3. Match 3 buyers automatically
    matches, _ = execute_agent_tool("find_matching_buyers", {}, db, sess, None)
    assert matches["matched_count"] == 3
    buyers = matches["buyers"]

    # 4. Open auction & invite matched buyers
    auc, _ = execute_agent_tool("initiate_bidding", {}, db, sess, None)
    assert auc["status"] == "auction_opened"
    assert auc["matched_buyers_count"] == 3

    # 5. Deterministic net earnings tool (Buyer B: ₹170/kg - ₹12,000 = ₹3,28,000)
    calc, _ = execute_agent_tool("calculate_net_earnings", {"price_per_kg": 170, "quantity_kg": 2000, "transport_deduction": 12000}, db, sess, None)
    assert calc["gross_amount"] == 340000.0
    assert calc["net_amount"] == 328000.0

    # 6. Submit 3 genuine independent buyer bids
    b1, _ = execute_agent_tool("submit_buyer_bid", {"buyer_id": buyers[0]["buyer_id"], "offered_price_per_kg": 162, "transport_deduction": 2000, "payment_deadline_hours": 24}, db, sess, None)
    b2, _ = execute_agent_tool("submit_buyer_bid", {"buyer_id": buyers[1]["buyer_id"], "offered_price_per_kg": 170, "transport_deduction": 12000, "payment_deadline_hours": 72}, db, sess, None)
    b3, _ = execute_agent_tool("submit_buyer_bid", {"buyer_id": buyers[2]["buyer_id"], "offered_price_per_kg": 158, "transport_deduction": 0, "payment_deadline_hours": 12}, db, sess, None)
    assert b1["net_amount"] == 322000.0
    assert b2["net_amount"] == 328000.0
    assert b3["net_amount"] == 316000.0

    # 7. Rank bids & check counter-offer round
    ranked, _ = execute_agent_tool("rank_bids", {}, db, sess, None)
    assert ranked["rankings"][0]["net_amount"] == 328000.0
    co, _ = execute_agent_tool("request_counter_offer", {"message_to_buyers": "Best net is ₹3,28,000. Improve offer?"}, db, sess, None)
    assert co["status"] == "COUNTER_BIDDING" and co["round"] == 2

    # 8. Farmer selects Rank #1 & initiates 3-way conference
    sel, _ = execute_agent_tool("confirm_farmer_selection", {"rank_number": 1}, db, sess, None)
    assert sel["status"] == "BUYER_SELECTED"
    conf, _ = execute_agent_tool("initiate_conference", {}, db, sess, None)
    assert conf["room"].startswith("rythubid-deal-")

    # 9. Dual independent agreement & conditional token
    a1, _ = execute_agent_tool("confirm_buyer_agreement", {"party": "farmer", "acknowledged_inspection_condition": True}, db, sess, None)
    assert a1["status"] == "AWAITING_CONFIRMATION"
    a2, _ = execute_agent_tool("confirm_buyer_agreement", {"party": "buyer", "acknowledged_inspection_condition": True}, db, sess, None)
    assert a2["status"] == "CONDITIONALLY_CONFIRMED"
    tok, _ = execute_agent_tool("generate_deal_token", {}, db, sess, None)
    assert tok["financials"]["expected_net_amount"] == 328000.0

    # 10. Physical inspection update
    ins, _ = execute_agent_tool("update_inspection_status", {"result": "accepted", "measured_moisture_pct": 10.4, "notes": "Passed yard check"}, db, sess, None)
    assert ins["status"] == "PRODUCE_ACCEPTED"

    # 11. Cancel check on fresh auction status
    st, _ = execute_agent_tool("get_auction_status", {}, db, sess, None)
    assert st["deal_token_code"] == tok["deal_token_code"]
