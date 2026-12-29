"""Automated Pytest suite for RythuSaarathi backend."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-secret-key-rythusaarathi-2026"
os.environ["DATABASE_URL"] = f"sqlite:///{(Path(__file__).parent / 'test_rs.db').as_posix()}"
os.environ["TELEPHONY_WEBHOOK_SECRET"] = "test-webhook-secret"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import Base, engine
from app.main import app
from app.seed import DEMO_PASSWORD, seed_database
from app.utils.domain import calculate_bid_totals, convert_to_kg, validate_auction_transition, validate_deal_transition


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        seed_database(db, force=True)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)
    db_file = Path(__file__).parent / "test_rs.db"
    if db_file.exists():
        try:
            db_file.unlink()
        except OSError:
            pass


def _login(client: TestClient, identifier: str) -> str:
    resp = client.post("/api/auth/login", json={"identifier": identifier, "password": DEMO_PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_weight_conversion():
    assert convert_to_kg(20, "quintal") == Decimal("2000.00")
    assert convert_to_kg(2.5, "tonne") == Decimal("2500.00")
    assert convert_to_kg(750, "kg") == Decimal("750.00")
    with pytest.raises(Exception):
        convert_to_kg(10, "bags")
    with pytest.raises(Exception):
        convert_to_kg(-5, "kg")


def test_decimal_net_price_calculation():
    # Exact prompt example for 2,000 kg Teja chilli
    ga, na = calculate_bid_totals(162, 2000, 2000, 0)
    gb, nb = calculate_bid_totals(170, 2000, 12000, 0)
    gc, nc = calculate_bid_totals(158, 2000, 0, 0)
    assert (ga, na) == (Decimal("324000.00"), Decimal("322000.00"))
    assert (gb, nb) == (Decimal("340000.00"), Decimal("328000.00"))
    assert (gc, nc) == (Decimal("316000.00"), Decimal("316000.00"))
    assert nb > na > nc


def test_state_machine_guards():
    validate_auction_transition("OPEN", "COLLECTING_BIDS")
    validate_auction_transition("AWAITING_FARMER_SELECTION", "BUYER_SELECTED")
    with pytest.raises(Exception):
        validate_auction_transition("CLOSED", "OPEN")
    validate_deal_transition("CONDITIONALLY_CONFIRMED", "INSPECTION_PENDING")
    with pytest.raises(Exception):
        validate_deal_transition("COMPLETED", "AWAITING_CONFIRMATION")


def test_seeded_hero_auction_ranking(client: TestClient):
    farmer_tok = _login(client, "farmer@rythusaarathi.demo")
    auctions = client.get("/api/auctions", headers=_auth(farmer_tok)).json()
    hero = next(a for a in auctions if a["auction_code"] == "AUC-2026-TEJA01")
    rankings = client.get(f"/api/auctions/{hero['id']}/rankings", headers=_auth(farmer_tok)).json()
    assert len(rankings) == 3
    assert rankings[0]["net_amount"] == 328000.0
    assert rankings[1]["net_amount"] == 322000.0
    assert rankings[2]["net_amount"] == 316000.0

    # Competing buyer cannot see rival bids (strict confidential isolation)
    buyer_tok = _login(client, "buyer@rythusaarathi.demo")
    buyer_ranks = client.get(f"/api/auctions/{hero['id']}/rankings", headers=_auth(buyer_tok)).json()
    assert len(buyer_ranks) == 1
    assert buyer_ranks[0]["offered_price_per_kg"] == 162.0


def test_rbac_unauthorized_access(client: TestClient):
    farmer_tok = _login(client, "farmer@rythusaarathi.demo")
    # Farmer cannot access admin analytics or verify buyers
    assert client.get("/api/admin/analytics", headers=_auth(farmer_tok)).status_code == 403
    assert client.get("/api/farmers", headers=_auth(farmer_tok)).status_code == 403
    # Unauthenticated cannot list deals
    assert client.get("/api/deals").status_code == 401


def test_full_end_to_end_auction_to_completion(client: TestClient):
    farmer_tok = _login(client, "farmer2@rythusaarathi.demo")
    b1_tok = _login(client, "buyer@rythusaarathi.demo")
    b2_tok = _login(client, "buyer2@rythusaarathi.demo")
    b3_tok = _login(client, "buyer3@rythusaarathi.demo")
    unverified_tok = _login(client, "buyer9@rythusaarathi.demo")

    # 1. Farmer creates 20 quintal (= 2,000 kg) Teja chilli lot
    lot_resp = client.post(
        "/api/lots",
        headers=_auth(farmer_tok),
        json={
            "crop_slug": "chilli",
            "variety_name": "Teja (S17)",
            "input_quantity": 20,
            "input_unit": "quintal",
            "village": "Mangalagiri",
            "district": "Guntur",
            "pickup_location": "Mangalagiri Cold Storage Gate 1",
            "expected_price_per_kg": 160,
        },
    )
    assert lot_resp.status_code == 201, lot_resp.text
    lot = lot_resp.json()
    assert lot["quantity_kg"] == 2000.0

    # 2. Confirm lot & open auction (auto-matches 3 verified opted-in buyers)
    assert client.post(f"/api/lots/{lot['id']}/confirm", headers=_auth(farmer_tok)).status_code == 200
    auc_resp = client.post(
        "/api/auctions",
        headers=_auth(farmer_tok),
        json={"lot_id": lot["id"], "duration_hours": 24, "max_buyers": 3, "auto_match": True},
    )
    assert auc_resp.status_code == 201, auc_resp.text
    auc = auc_resp.json()
    assert auc["participants_count"] == 3
    assert auc["status"] == "COLLECTING_BIDS"

    # 3. Unverified buyer blocked
    unv_bid = client.post(
        f"/api/auctions/{auc['id']}/bids",
        headers=_auth(unverified_tok),
        json={"offered_price_per_kg": 180, "transport_deduction": 0},
    )
    assert unv_bid.status_code == 403

    # 4. Partial-lot bid rejected & negative price rejected
    assert client.post(f"/api/auctions/{auc['id']}/bids", headers=_auth(b1_tok), json={"offered_price_per_kg": -10}).status_code == 422
    assert client.post(f"/api/auctions/{auc['id']}/bids", headers=_auth(b1_tok), json={"offered_price_per_kg": 165, "quantity_kg": 500}).status_code == 422

    # 5. Three genuine bids submitted
    bid1 = client.post(f"/api/auctions/{auc['id']}/bids", headers=_auth(b1_tok), json={"offered_price_per_kg": 162, "transport_deduction": 2000})
    bid2 = client.post(f"/api/auctions/{auc['id']}/bids", headers=_auth(b2_tok), json={"offered_price_per_kg": 170, "transport_deduction": 12000})
    bid3 = client.post(f"/api/auctions/{auc['id']}/bids", headers=_auth(b3_tok), json={"offered_price_per_kg": 158, "transport_deduction": 0})
    assert bid1.status_code == 201 and bid2.status_code == 201 and bid3.status_code == 201

    # Duplicate active bid in same round prevented
    dup = client.post(f"/api/auctions/{auc['id']}/bids", headers=_auth(b1_tok), json={"offered_price_per_kg": 164, "transport_deduction": 2000})
    assert dup.status_code == 409

    # 6. Verify ranking order by NET earnings
    ranks = client.get(f"/api/auctions/{auc['id']}/rankings", headers=_auth(farmer_tok)).json()
    assert ranks[0]["bid_id"] == bid2.json()["id"]
    assert ranks[0]["net_amount"] == 328000.0

    # 7. Farmer selects winning bid; duplicate selection conflicts!
    sel1 = client.post(f"/api/auctions/{auc['id']}/select", headers=_auth(farmer_tok), json={"bid_id": bid2.json()["id"]})
    assert sel1.status_code == 200
    deal = sel1.json()["deal"]
    assert deal["status"] == "AWAITING_CONFIRMATION"
    sel_conflict = client.post(f"/api/auctions/{auc['id']}/select", headers=_auth(farmer_tok), json={"bid_id": bid1.json()["id"]})
    assert sel_conflict.status_code == 409

    # 8. Dual independent confirmation -> CONDITIONALLY_CONFIRMED + token + PDF
    assert client.post(f"/api/deals/{deal['id']}/confirm", headers=_auth(farmer_tok), json={"acknowledged_inspection_condition": True}).json()["status"] == "AWAITING_CONFIRMATION"
    conf2 = client.post(f"/api/deals/{deal['id']}/confirm", headers=_auth(b2_tok), json={"acknowledged_inspection_condition": True})
    assert conf2.status_code == 200
    assert conf2.json()["status"] == "CONDITIONALLY_CONFIRMED"

    pdf_resp = client.get(f"/api/deals/{deal['id']}/token.pdf", headers=_auth(farmer_tok))
    assert pdf_resp.status_code == 200 and pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content[:4] == b"%PDF"

    # Public verify masks phone numbers
    ver = client.get(f"/api/deals/verify/{deal['deal_token_code']}").json()
    assert ver["farmer"]["phone_masked"].startswith("*")

    # 9. Inspection accepted -> PRODUCE_ACCEPTED
    ins = client.post(
        f"/api/deals/{deal['id']}/inspection",
        headers=_auth(b2_tok),
        json={"result": "accepted", "measured_moisture_pct": 10.6, "dryness_rating": "Excellent"},
    )
    assert ins.status_code == 201 and ins.json()["status"] == "PRODUCE_ACCEPTED"

    # 10. Payment confirmed with ref -> COMPLETED
    pay = client.post(
        f"/api/deals/{deal['id']}/payments",
        headers=_auth(b2_tok),
        json={"amount": 328000, "payment_method": "RTGS", "reference_id": "TEST-RTGS-12345", "status": "confirmed"},
    )
    assert pay.status_code == 201 and pay.json()["status"] == "COMPLETED"


def test_telephony_webhook_signature_and_idempotency(client: TestClient):
    payload = {"event_id": "evt-unique-001", "event_type": "call_answered", "call_sid": "SIM-DEMO-CALL-01", "call_status": "in_progress"}
    raw = json.dumps(payload).encode("utf-8")

    # Bad signature rejected
    bad = client.post("/api/telephony/webhook/exotel", content=raw, headers={"X-Webhook-Signature": "bad"})
    assert bad.status_code == 401

    sig = hmac.new(b"test-webhook-secret", raw, hashlib.sha256).hexdigest()
    first = client.post("/api/telephony/webhook/exotel", content=raw, headers={"X-Webhook-Signature": sig})
    assert first.status_code == 200 and first.json()["status"] == "processed"

    dup = client.post("/api/telephony/webhook/exotel", content=raw, headers={"X-Webhook-Signature": sig})
    assert dup.status_code == 200 and dup.json()["status"] == "duplicate_ignored"


def test_voice_demo_turn_and_admin_export(client: TestClient):
    turn = client.post(
        "/api/voice/demo/turn",
        json={"agent_role": "farmer", "language": "te", "message": "నా దగ్గర 20 quintals Teja chilli Tenali లో ఉంది"},
    )
    assert turn.status_code == 200
    data = turn.json()
    assert data["extracted"]["quantity_kg"] == 2000.0
    assert data["extracted"]["village"] == "Tenali"

    admin_tok = _login(client, "admin@rythusaarathi.demo")
    csv_resp = client.get("/api/admin/export/deals.csv", headers=_auth(admin_tok))
    assert csv_resp.status_code == 200
    assert "RS-2026-DEMO01" in csv_resp.text
