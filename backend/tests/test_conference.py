"""Integration tests for Call Requests & 3-Way AI Voice Conference."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SECRET_KEY", "test-secret-key-rythusaarathi-2026")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(Path(__file__).parent / 'test_rs.db').as_posix()}")
os.environ.setdefault("TELEPHONY_WEBHOOK_SECRET", "test-webhook-secret")

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine, init_db
from app.main import app
from app.models import Auction, Bid, Buyer, Farmer
from app.seed import seed_database


def _login(client: TestClient, identifier: str, password: str = "DemoUser@2026") -> dict[str, str]:
    r = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _setup_seed():
    Base.metadata.create_all(bind=engine)
    init_db()
    with SessionLocal() as db:
        seed_database(db)
        auc = db.query(Auction).first()
        bid = db.query(Bid).filter(Bid.auction_id == auc.id).first()
        farmer = db.query(Farmer).filter(Farmer.id == auc.farmer_id).first()
        buyer = db.query(Buyer).filter(Buyer.id == bid.buyer_id).first()
        return auc.id, bid.id, farmer.id, buyer.id


def test_call_request_accept_idempotency_and_shared_room():
    auc_id, bid_id, farmer_id, buyer_id = _setup_seed()
    with TestClient(app) as client:
        f_hdr = _login(client, "farmer@rythusaarathi.demo")
        b_hdr = _login(client, "buyer@rythusaarathi.demo")

        # Create Farmer -> Buyer call request
        r1 = client.post(
            "/api/call-requests",
            headers=f_hdr,
            json={"auction_id": auc_id, "buyer_id": buyer_id, "bid_id": bid_id, "initiated_by_role": "farmer", "note": "Let's negotiate price"},
        )
        assert r1.status_code == 201, r1.text
        cr_id = r1.json()["call_request"]["id"]

        # Duplicate pending request returns duplicate=True with same ID
        r_dup = client.post(
            "/api/call-requests",
            headers=f_hdr,
            json={"auction_id": auc_id, "buyer_id": buyer_id, "bid_id": bid_id, "initiated_by_role": "farmer"},
        )
        assert r_dup.status_code == 201
        assert r_dup.json()["duplicate"] is True
        assert r_dup.json()["call_request"]["id"] == cr_id

        # Accept twice — MUST return the exact SAME unique conference_id (no duplicate rooms!)
        acc1 = client.post(
            f"/api/call-requests/{cr_id}/respond",
            headers=b_hdr,
            json={"action": "accept", "conference_mode": "single_laptop_demo", "language": "te"},
        )
        assert acc1.status_code == 200, acc1.text
        conf_id = acc1.json()["conference"]["id"]
        assert conf_id
        assert len(acc1.json()["conference"]["messages"]) >= 1  # Opening AI broker intro persisted!

        acc2 = client.post(
            f"/api/call-requests/{cr_id}/respond",
            headers=b_hdr,
            json={"action": "accept", "conference_mode": "single_laptop_demo"},
        )
        assert acc2.status_code == 200
        assert acc2.json()["already_accepted"] is True
        assert acc2.json()["conference"]["id"] == conf_id

        # Verify shared lookup by code & persistence across reopen
        code = acc1.json()["conference"]["conference_code"]
        fetched = client.get(f"/api/conferences/{code}")
        assert fetched.status_code == 200
        assert fetched.json()["id"] == conf_id


def test_single_laptop_demo_transcript_dedup_term_invalidation_and_dual_confirm():
    auc_id, bid_id, farmer_id, buyer_id = _setup_seed()
    with TestClient(app) as client:
        # Create or retrieve unique conference
        cr = client.post(
            "/api/conferences",
            json={
                "auction_id": auc_id,
                "bid_id": bid_id,
                "farmer_id": farmer_id,
                "buyer_id": buyer_id,
                "conference_mode": "single_laptop_demo",
                "language": "en",
            },
        )
        assert cr.status_code == 201, cr.text
        conf_id = cr.json()["conference"]["id"]

        # Post role-tagged Farmer message with client_message_id
        m1 = client.post(
            f"/api/conferences/{conf_id}/messages",
            json={
                "speaker_role": "farmer",
                "transcript": "Can you offer 168 per kg?",
                "client_message_id": f"dedup-{conf_id}-1",
                "input_source": "demo_mic",
                "with_tts": False,
            },
        )
        assert m1.status_code == 200, m1.text
        assert m1.json()["message"]["speaker_role"] == "farmer"

        # Duplicate client_message_id must NOT insert duplicate transcript row
        m1_dup = client.post(
            f"/api/conferences/{conf_id}/messages",
            json={
                "speaker_role": "farmer",
                "transcript": "Can you offer 168 per kg?",
                "client_message_id": f"dedup-{conf_id}-1",
                "with_tts": False,
            },
        )
        assert m1_dup.status_code == 200
        assert m1_dup.json()["duplicate"] is True

        # Post Buyer message
        m2 = client.post(
            f"/api/conferences/{conf_id}/messages",
            json={
                "speaker_role": "buyer",
                "transcript": "Okay, 168 if moisture passes inspection.",
                "client_message_id": f"dedup-{conf_id}-2",
                "input_source": "demo_mic",
                "with_tts": False,
            },
        )
        assert m2.status_code == 200
        assert m2.json()["message"]["speaker_role"] == "buyer"

        # Update proposed terms explicitly -> deterministic Decimal net math
        t_upd = client.post(
            f"/api/conferences/{conf_id}/terms",
            json={
                "price_per_kg": 168,
                "quantity_kg": 2000,
                "transport_deduction": 2000,
                "other_deductions": 0,
                "proposed_by_role": "buyer",
            },
        )
        assert t_upd.status_code == 200, t_upd.text
        terms = t_upd.json()["conference"]["proposed_terms"]
        assert terms["gross_amount"] == 336000.0
        assert terms["net_amount"] == 334000.0

        # Mismatched speaker_role in Single Laptop Demo Mode MUST be rejected
        bad_c = client.post(
            f"/api/conferences/{conf_id}/confirm",
            json={"party": "buyer", "speaker_role": "farmer", "acknowledged_inspection_condition": True},
        )
        assert bad_c.status_code == 422

        # Farmer confirms first
        fc = client.post(
            f"/api/conferences/{conf_id}/confirm",
            json={"party": "farmer", "speaker_role": "farmer", "acknowledged_inspection_condition": True},
        )
        assert fc.status_code == 200
        assert fc.json()["farmer_confirmed_at"] is not None
        assert fc.json()["buyer_confirmed_at"] is None
        assert fc.json()["status"] == "awaiting_confirmation"

        # Terms change after Farmer confirmation -> MUST invalidate prior confirmation!
        t_chg = client.post(
            f"/api/conferences/{conf_id}/terms",
            json={"price_per_kg": 169, "proposed_by_role": "farmer"},
        )
        assert t_chg.status_code == 200
        assert t_chg.json()["invalidated_confirmations"] is True
        assert t_chg.json()["conference"]["farmer_confirmed_at"] is None
        assert t_chg.json()["conference"]["proposed_terms"]["net_amount"] == 336000.0  # 169*2000 - 2000

        # Now both confirm separately -> generates conditional deal token!
        fc2 = client.post(
            f"/api/conferences/{conf_id}/confirm",
            json={"party": "farmer", "speaker_role": "farmer", "acknowledged_inspection_condition": True},
        )
        assert fc2.status_code == 200
        bc2 = client.post(
            f"/api/conferences/{conf_id}/confirm",
            json={"party": "buyer", "speaker_role": "buyer", "acknowledged_inspection_condition": True},
        )
        assert bc2.status_code == 200, bc2.text
        final = bc2.json()
        assert final["status"] == "confirmed"
        assert final["agreed_terms"]["mutually_confirmed_price_per_kg"] == 169.0
        assert final["deal"] is not None
        assert final["deal"]["status"] == "CONDITIONALLY_CONFIRMED"
        assert final["deal"]["deal_token_code"].startswith("RS-")

        # Refresh / reopen preserves transcript, terms, and deal token
        reopen = client.get(f"/api/conferences/{conf_id}")
        assert reopen.status_code == 200
        assert reopen.json()["deal"]["deal_token_code"] == final["deal"]["deal_token_code"]
        assert any(m["speaker_role"] == "farmer" for m in reopen.json()["messages"])
        assert any(m["speaker_role"] == "buyer" for m in reopen.json()["messages"])

        # Switch to REAL mode and verify strict auth prevents unauthenticated confirm
        mode_sw = client.post(f"/api/conferences/{conf_id}/mode", json={"conference_mode": "real"})
        assert mode_sw.status_code == 200
        unauth = client.post(
            f"/api/conferences/{conf_id}/confirm",
            json={"party": "farmer", "acknowledged_inspection_condition": True},
        )
        assert unauth.status_code == 401

        # Buyer CANNOT confirm as Farmer in real mode
        b_hdr = _login(client, "buyer@rythusaarathi.demo")
        forbidden = client.post(
            f"/api/conferences/{conf_id}/confirm",
            headers=b_hdr,
            json={"party": "farmer", "acknowledged_inspection_condition": True},
        )
        assert forbidden.status_code == 403

        # End conference preserves transcript and blocks new messages
        ended = client.post(f"/api/conferences/{conf_id}/end", json={"reason": "QA complete"})
        assert ended.status_code == 200
        assert ended.json()["status"] == "ended"
        after = client.post(
            f"/api/conferences/{conf_id}/messages",
            json={"speaker_role": "farmer", "transcript": "late msg", "with_tts": False},
        )
        assert after.status_code == 409


def test_call_request_reject_and_missing_conference_404():
    auc_id, bid_id, farmer_id, buyer_id = _setup_seed()
    with TestClient(app) as client:
        b_hdr = _login(client, "buyer@rythusaarathi.demo")
        # Buyer -> Farmer request
        r = client.post(
            "/api/call-requests",
            headers=b_hdr,
            json={"auction_id": auc_id, "farmer_id": farmer_id, "buyer_id": buyer_id, "initiated_by_role": "buyer", "note": "Reverse request"},
        )
        assert r.status_code == 201
        cr_id = r.json()["call_request"]["id"]
        rej = client.post(f"/api/call-requests/{cr_id}/respond", json={"action": "reject", "note": "Busy right now"})
        assert rej.status_code == 200
        assert rej.json()["call_request"]["status"] == "rejected"
        assert rej.json()["conference"] is None

        miss = client.get("/api/conferences/DOES-NOT-EXIST-999")
        assert miss.status_code == 404
