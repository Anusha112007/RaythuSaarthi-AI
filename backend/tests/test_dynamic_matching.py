"""End-to-end tests for dynamic registered Buyer <-> Farmer matching,
multilingual canonical crop/subtype matching, cross-account proposals,
bids, diagnostics, and 3-way call handoff using BRAND-NEW registered accounts.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SECRET_KEY", "test-secret-key-rythusaarathi-2026")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(Path(__file__).parent / 'test_rs.db').as_posix()}")
os.environ.setdefault("TELEPHONY_WEBHOOK_SECRET", "test-webhook-secret")

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine, init_db
from app.main import app
from app.seed import seed_database


def _ensure_seed():
    Base.metadata.create_all(bind=engine)
    init_db()
    with SessionLocal() as db:
        seed_database(db)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_buyer(client: TestClient, suffix: str, crop: str, subtype: str, qty: float, unit: str, max_price: float, varieties: list[str], area: str = "Guntur"):
    r = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Test Buyer {suffix}",
            "phone": f"91{secrets.randbelow(89999999) + 10000000}",
            "email": f"buyer-{suffix}-{secrets.token_hex(3)}@test.local",
            "password": "TestPassword@2026",
            "role": "buyer",
            "preferred_language": "te",
            "village": "Tenali",
            "district": "Guntur",
            "business_name": f"RegBuyer {suffix}",
            "preferred_crop": crop,
            "preferred_crop_subtype": subtype,
            "preferred_varieties": varieties,
            "required_quantity": qty,
            "required_quantity_unit": unit,
            "max_price_per_kg": max_price,
            "procurement_area": area,
            "is_available": True,
            "call_opt_in": True,
            "consent_granted": True,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_dynamic_registered_accounts_full_lifecycle():
    _ensure_seed()
    with TestClient(app) as client:
        # Step 1: Register brand-new COMPATIBLE Teja Red Chilli buyer (5,000 kg, max ₹175/kg, Guntur)
        b_teja = _register_buyer(client, "TejaA", "తేజ మిర్చి", "dried_red", 5, "tonne", 175, ["Teja (S17)"], "Guntur, Tenali")
        b_teja_tok = b_teja["access_token"]
        b_teja_id = b_teja["user"]["buyer"]["id"]
        assert b_teja["user"]["buyer"]["profile_completed"] is True

        # Also verify purchasing profile persisted via GET
        prof = client.get("/api/buyers/me/purchasing-profile", headers=_auth(b_teja_tok))
        assert prof.status_code == 200
        assert prof.json()["preferences"][0]["crop_slug"] == "chilli"
        assert prof.json()["preferences"][0]["crop_subtype"] == "dried_red"
        assert prof.json()["preferences"][0]["remaining_capacity_kg"] == 5000.0

        # Register INCOMPATIBLE buyers: Paddy & Fresh Green Chilli
        b_paddy = _register_buyer(client, "PaddyC", "వరి", "any", 10, "tonne", 30, ["BPT"], "Guntur")
        b_green = _register_buyer(client, "GreenChilliD", "పచ్చి మిర్చి", "fresh_green", 5, "tonne", 90, [], "Guntur")
        b_paddy_id = b_paddy["user"]["buyer"]["id"]
        b_green_id = b_green["user"]["buyer"]["id"]

        # Step 2: Register brand-new Farmer account & create 20 quintals (2,000 kg) Teja Red Chilli lot at ₹160/kg
        f_reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Test Farmer New",
                "phone": f"92{secrets.randbelow(89999999) + 10000000}",
                "email": f"farmer-{secrets.token_hex(3)}@test.local",
                "password": "TestPassword@2026",
                "role": "farmer",
                "preferred_language": "te",
                "village": "Guntur",
                "district": "Guntur",
                "consent_granted": True,
            },
        )
        assert f_reg.status_code == 201, f_reg.text
        f_tok = f_reg.json()["access_token"]

        lot_res = client.post(
            "/api/lots",
            headers=_auth(f_tok),
            json={
                "crop_slug": "chilli",
                "variety_name": "Teja (S17)",
                "input_quantity": 20,
                "input_unit": "quintal",
                "village": "Guntur",
                "district": "Guntur",
                "pickup_location": "Guntur Mirchi Yard",
                "expected_price_per_kg": 160,
            },
        )
        assert lot_res.status_code == 201, lot_res.text
        lot_id = lot_res.json()["id"]
        assert lot_res.json()["quantity_kg"] == 2000.0
        assert client.post(f"/api/lots/{lot_id}/confirm", headers=_auth(f_tok)).status_code == 200

        # Step 3: Dynamic Recommendations MUST include newly registered Teja buyer, EXCLUDE Paddy & Green Chilli with exact reasons!
        rec_res = client.get(f"/api/recommendations?lot_id={lot_id}", headers=_auth(f_tok))
        assert rec_res.status_code == 200, rec_res.text
        rec_data = rec_res.json()
        rec_ids = [b["buyer_id"] for b in rec_data["recommended_buyers"]]
        assert b_teja_id in rec_ids
        assert b_paddy_id not in rec_ids
        assert b_green_id not in rec_ids

        excluded_map = {e["buyer_id"]: e["reason_code"] for e in rec_data["diagnostics"]["excluded_buyers"]}
        assert excluded_map[b_paddy_id] == "crop_mismatch"
        assert excluded_map[b_green_id] == "crop_subtype_mismatch"

        # Step 4: Send real Proposal from Farmer to the newly registered Buyer
        prop_res = client.post(
            "/api/proposals",
            headers=_auth(f_tok),
            json={"lot_id": lot_id, "buyer_ids": [b_teja_id], "message": "Sending 2000 kg Teja proposal"},
        )
        assert prop_res.status_code == 201, prop_res.text
        auction_id = prop_res.json()["auction_id"]
        assert prop_res.json()["sent_count"] == 1

        # Step 5: Open separately registered Buyer account & verify incoming Farmer proposal is persisted!
        inc = client.get("/api/buyers/me/proposals", headers=_auth(b_teja_tok))
        assert inc.status_code == 200
        assert any(p["lot_id"] == lot_id and p["status"] == "sent" for p in inc.json()["proposals"])

        # Step 6: Approve new Buyer via Admin (RBAC stays strictly enforced!) and submit genuine ₹168/kg bid
        admin_tok = client.post("/api/auth/login", json={"identifier": "admin@rythusaarathi.demo", "password": "DemoUser@2026"}).json()["access_token"]
        # Submit verification doc then approve
        ver = client.post(
            "/api/buyers/me/verification",
            headers=_auth(b_teja_tok),
            json={"document_type": "GST", "document_number": "37TESTGST0001Z1"},
        )
        assert ver.status_code == 201
        ver_id = ver.json()["id"]
        app_res = client.post(
            f"/api/admin/buyers/{b_teja_id}/verify",
            headers=_auth(admin_tok),
            json={"status": "approved", "review_notes": "Verified for E2E test"},
        )
        assert app_res.status_code == 200

        bid_res = client.post(
            f"/api/auctions/{auction_id}/bids",
            headers=_auth(b_teja_tok),
            json={"offered_price_per_kg": 168, "transport_deduction": 0, "other_deductions": 0},
        )
        assert bid_res.status_code == 201, bid_res.text
        assert bid_res.json()["net_amount"] == 336000.0

        # Proposal status automatically synced to bid_submitted!
        inc_after = client.get("/api/buyers/me/proposals", headers=_auth(b_teja_tok)).json()["proposals"]
        assert any(p["lot_id"] == lot_id and p["status"] == "bid_submitted" for p in inc_after)

        # Step 7: Original Farmer sees the real bid in their own account
        ranks = client.get(f"/api/auctions/{auction_id}/rankings", headers=_auth(f_tok)).json()
        assert len(ranks) == 1
        assert ranks[0]["buyer_id"] == b_teja_id
        assert ranks[0]["offered_price_per_kg"] == 168.0
        assert ranks[0]["net_amount"] == 336000.0

        # Step 8: Farmer sends call request -> Buyer accepts -> SAME shared conference_id!
        cr = client.post(
            "/api/call-requests",
            headers=_auth(f_tok),
            json={"auction_id": auction_id, "buyer_id": b_teja_id, "bid_id": bid_res.json()["id"], "initiated_by_role": "farmer"},
        )
        assert cr.status_code == 201
        acc = client.post(
            f"/api/call-requests/{cr.json()['call_request']['id']}/respond",
            headers=_auth(b_teja_tok),
            json={"action": "accept", "conference_mode": "single_laptop_demo"},
        )
        assert acc.status_code == 200
        conf_id = acc.json()["conference"]["id"]
        assert conf_id

        # Step 10: Register a SECOND compatible buyer AFTER the test — immediately discoverable!
        b_teja_2 = _register_buyer(client, "TejaB", "Red Chilli", "dried_red", 3000, "kg", 170, ["Teja (S17)"], "Guntur")
        b_teja_2_id = b_teja_2["user"]["buyer"]["id"]
        rec2 = client.get(f"/api/recommendations?lot_id={lot_id}", headers=_auth(f_tok)).json()
        rec2_ids = [b["buyer_id"] for b in rec2["recommended_buyers"]]
        assert b_teja_id in rec2_ids and b_teja_2_id in rec2_ids
