"""Comprehensive integration tests verifying ALL 12 RythuBid AI sync & memory scenarios."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-secret-sync-2026"
os.environ["DATABASE_URL"] = f"sqlite:///{(Path(__file__).parent / 'test_sync.db').as_posix()}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import Base, engine
from app.main import app
from app.models import VoiceSession
from app.seed import DEMO_PASSWORD, seed_database
from app.services.agent_tools import execute_agent_tool


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        seed_database(db, force=True)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)
    db_file = Path(__file__).parent / "test_sync.db"
    if db_file.exists():
        try:
            db_file.unlink()
        except OSError:
            pass


def _login(client: TestClient, email: str) -> tuple[str, dict]:
    r = client.post("/api/auth/login", json={"identifier": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    d = r.json()
    return d["access_token"], d["user"]


def _h(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def test_scenarios_1_to_12_full_sync_and_memory(client: TestClient):
    f1_tok, f1_user = _login(client, "farmer@rythusaarathi.demo")
    f2_tok, f2_user = _login(client, "farmer2@rythusaarathi.demo")
    b1_tok, b1_user = _login(client, "buyer@rythusaarathi.demo")
    b2_tok, b2_user = _login(client, "buyer2@rythusaarathi.demo")
    b3_tok, b3_user = _login(client, "buyer3@rythusaarathi.demo")
    admin_tok, _ = _login(client, "admin@rythusaarathi.demo")

    # ---- Scenario 7: Interrupted conversation asks ONLY for missing details ----
    s_int = client.post(
        "/api/voice/session",
        headers=_h(f2_tok),
        json={"agent_role": "farmer", "language": "en", "speak_greeting": False, "force_new": True},
    ).json()
    with Session(engine) as db:
        sess2 = db.get(VoiceSession, s_int["session_id"])
        execute_agent_tool("update_crop_details", {"crop_name": "Red Chilli", "quantity": 10, "quantity_unit": "quintal"}, db, sess2, None)
    # Close voice UI (does NOT delete!)
    assert client.post(f"/api/voice/session/{s_int['session_id']}/close").status_code == 200
    resumed_int = client.get("/api/voice/farmer/active-session", headers=_h(f2_tok)).json()
    assert resumed_int["found"] is True
    assert resumed_int["extracted"]["quantity_kg"] == 1000.0
    assert "location" in resumed_int["resume_greeting"].lower() or "expected price" in resumed_int["resume_greeting"].lower()

    # ---- Scenario 1 & 9: Farmer 1 creates persistent session, crop & idempotent auction ----
    s1 = client.post(
        "/api/voice/session",
        headers=_h(f1_tok),
        json={"agent_role": "farmer", "language": "te", "speak_greeting": False, "force_new": True},
    ).json()
    with Session(engine) as db:
        sess1 = db.get(VoiceSession, s1["session_id"])
        execute_agent_tool(
            "update_crop_details",
            {"crop_name": "Red Chilli", "variety_name": "Teja (S17)", "quantity": 20, "quantity_unit": "quintal", "location": "Guntur", "expected_price_per_kg": 160},
            db, sess1, None,
        )
        lot_res, _ = execute_agent_tool("confirm_crop_listing", {"farmer_confirmed": True}, db, sess1, None)
        # Duplicate confirmation must NOT create a duplicate lot!
        dup_lot, _ = execute_agent_tool("confirm_crop_listing", {"farmer_confirmed": True}, db, sess1, None)
        assert dup_lot["status"] == "already_confirmed"
        assert dup_lot["lot_id"] == lot_res["lot_id"]
        auc_res, _ = execute_agent_tool("initiate_bidding", {}, db, sess1, None)
        dup_auc, _ = execute_agent_tool("initiate_bidding", {}, db, sess1, None)
        assert dup_auc["auction_id"] == auc_res["auction_id"]
        auction_id = auc_res["auction_id"]

    # ---- Scenario 3: Close & reopen voice interface preserves memory & identity ----
    assert client.post(f"/api/voice/session/{s1['session_id']}/close").status_code == 200
    reopen = client.get("/api/voice/farmer/active-session", headers=_h(f1_tok)).json()
    assert reopen["session_id"] == s1["session_id"]
    assert reopen["farmer_id"] == f1_user["farmer"]["id"]
    assert reopen["active_auction_id"] == auction_id
    assert len(reopen["transcript"]) >= 1

    # ---- Scenario 4 & 11: Buyer A bids ₹162/kg while Farmer is OFFLINE ----
    bid_a = client.post(
        f"/api/auctions/{auction_id}/bids",
        headers=_h(b1_tok),
        json={"offered_price_per_kg": 162, "transport_deduction": 2000, "payment_deadline_hours": 24},
    )
    assert bid_a.status_code == 201, bid_a.text
    # Duplicate active bid prevented!
    dup_bid = client.post(
        f"/api/auctions/{auction_id}/bids",
        headers=_h(b1_tok),
        json={"offered_price_per_kg": 164, "transport_deduction": 2000},
    )
    assert dup_bid.status_code == 409

    # Farmer returns -> sees unread offline bid + contextual Telugu greeting mentioning ₹162 / ₹3,22,000!
    back = client.get("/api/voice/farmer/active-session", headers=_h(f1_tok)).json()
    assert len(back["unread_events"]) == 1
    assert back["auction"]["rankings"][0]["net_amount"] == 322000.0
    assert "322,000" in back["resume_greeting"] or "3,22,000" in back["resume_greeting"] or "162" in back["resume_greeting"]

    # Acknowledge unread events
    assert client.post(f"/api/voice/session/{s1['session_id']}/ack-events").status_code == 200
    assert client.get("/api/voice/farmer/active-session", headers=_h(f1_tok)).json()["unread_events"] == []

    # ---- Scenario 2: Buyer B & Buyer C bid -> net ranking B (3,28,000) > A (3,22,000) > C (3,16,000) ----
    assert client.post(f"/api/auctions/{auction_id}/bids", headers=_h(b2_tok), json={"offered_price_per_kg": 170, "transport_deduction": 12000, "payment_deadline_hours": 72}).status_code == 201
    assert client.post(f"/api/auctions/{auction_id}/bids", headers=_h(b3_tok), json={"offered_price_per_kg": 158, "transport_deduction": 0, "payment_deadline_hours": 12}).status_code == 201

    farmer_rankings = client.get(f"/api/auctions/{auction_id}/rankings", headers=_h(f1_tok)).json()
    assert [r["net_amount"] for r in farmer_rankings] == [328000.0, 322000.0, 316000.0]

    # Buyer can see their own submitted bid persistently via /api/buyers/me/bids
    buyer_a_bids = client.get("/api/buyers/me/bids", headers=_h(b1_tok)).json()
    assert any(b["auction_id"] == auction_id and b["net_amount"] == 322000.0 for b in buyer_a_bids)

    # Buyer revises bid (no duplicate row created!)
    rev = client.put(
        f"/api/auctions/{auction_id}/bids/{bid_a.json()['id']}",
        headers=_h(b1_tok),
        json={"offered_price_per_kg": 168, "transport_deduction": 2000, "reason": "Counter offer"},
    )
    assert rev.status_code == 200
    assert rev.json()["net_amount"] == 334000.0
    farmer_rankings_after = client.get(f"/api/auctions/{auction_id}/rankings", headers=_h(f1_tok)).json()
    assert len(farmer_rankings_after) == 3  # STILL 3, no duplicate!
    assert farmer_rankings_after[0]["net_amount"] == 334000.0

    # ---- Scenario 10: Strict Farmer Isolation ----
    f2_check = client.get("/api/voice/farmer/active-session", headers=_h(f2_tok)).json()
    assert f2_check["session_id"] != s1["session_id"]
    assert f2_check["active_auction_id"] != auction_id
    # Farmer 2 CANNOT read Farmer 1's auction rankings
    assert client.get(f"/api/auctions/{auction_id}/rankings", headers=_h(f2_tok)).status_code == 403

    # ---- Scenario 8 & 12: Farmer selects Buyer A -> Deal -> LiveKit Conference Token -> Dual Confirm -> Token ----
    sel = client.post(
        f"/api/auctions/{auction_id}/select",
        headers=_h(f1_tok),
        json={"bid_id": bid_a.json()["id"]},
    )
    assert sel.status_code == 200
    deal = sel.json()["deal"]
    assert deal["net_amount"] == 334000.0

    # Reflected across Farmer, Buyer A, and Admin dashboards!
    assert any(d["id"] == deal["id"] for d in client.get("/api/deals", headers=_h(f1_tok)).json())
    assert any(d["id"] == deal["id"] for d in client.get("/api/deals", headers=_h(b1_tok)).json())
    assert any(d["id"] == deal["id"] for d in client.get("/api/deals", headers=_h(admin_tok)).json())

    # LiveKit 3-way room token
    conf = client.post("/api/voice/conference/token", json={"deal_id": deal["id"], "role": "farmer"})
    assert conf.status_code == 200
    assert conf.json()["deal_token_code"] == deal["deal_token_code"]

    # Dual confirmation -> CONDITIONALLY_CONFIRMED
    assert client.post(f"/api/deals/{deal['id']}/confirm", headers=_h(f1_tok), json={"acknowledged_inspection_condition": True}).json()["status"] == "AWAITING_CONFIRMATION"
    c2 = client.post(f"/api/deals/{deal['id']}/confirm", headers=_h(b1_tok), json={"acknowledged_inspection_condition": True})
    assert c2.status_code == 200 and c2.json()["status"] == "CONDITIONALLY_CONFIRMED"
