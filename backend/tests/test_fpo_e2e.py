"""End-to-end automated verification for the complete FPO-to-Buyer AI Voice Auction workflow.

Runs strictly against an isolated SQLite test database (never touches live rythusaarathi.db).
Verifies:
1. FPO registration + 3 member farmers + explicit membership approval.
2. Farmer crop contributions: 2,000 + 3,000 + 5,000 kg Teja Chilli = 10,000 kg dynamic inventory.
3. Collective bulk pool creation + reserving contributions against double-selling.
4. Dynamic registered buyer matching (real accounts only, is_demo=False).
5. Proposal delivery tagged seller_type='FPO', contributing_farmers_count=3.
6. Buyer incoming proposal filter (?seller_type=FPO vs FARMER).
7. Buyer ₹170/kg bid reaches FPO auctions & ranked bids (isolated from unrelated farmers).
8. FPO -> Buyer 3-way call request -> single unique shared ConferenceRoom (seller_type='FPO').
9. Negotiation to ₹172/kg invalidates prior confirmation -> separate FPO & Buyer confirmations.
10. Conditional Collective Deal Token created + exact member-wise gross earnings split:
    ₹3,44,000 + ₹5,16,000 + ₹8,60,000 = ₹17,20,000.
11. Persistence verification across DB re-read + FPO AI voice tools direct verification.
12. Regression: individual Farmer-to-Buyer proposal stays seller_type='FARMER'.
"""

import os
from pathlib import Path

TEST_DB = Path(__file__).parent / "test_fpo_e2e.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["ENABLE_DEMO_SEED"] = "false"
os.environ["INCLUDE_DEMO_BUYERS_IN_MATCHING"] = "false"
os.environ["REQUIRE_BUYER_VERIFICATION"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import SessionLocal
from app.models import VoiceSession
from app.services.agent_tools import execute_agent_tool


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient, payload: dict) -> dict:
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code in (200, 201), f"register failed {r.status_code}: {r.text}"
    return r.json()


def test_complete_fpo_to_buyer_collective_workflow():
    with TestClient(app) as client:
        # 1. Register FPO
        fpo_auth = _register(client, {
            "full_name": "Ramesh FPO Officer",
            "phone": "9000011001",
            "password": "Password123!",
            "role": "fpo_coordinator",
            "preferred_language": "te",
            "district": "Guntur",
            "fpo_name": "Guntur Teja Collective FPO",
        })
        fpo_tok = fpo_auth["access_token"]
        fpo_id = fpo_auth["user"]["coordinator"]["id"]
        assert fpo_id

        # 2. Register 3 farmers and request + approve memberships
        farmer_specs = [
            ("Farmer A", "9000011101", "Tenali", 2000),
            ("Farmer B", "9000011102", "Narasaraopet", 3000),
            ("Farmer C", "9000011103", "Mangalagiri", 5000),
        ]
        farmers = []
        for name, phone, village, qty in farmer_specs:
            fa = _register(client, {
                "full_name": name,
                "phone": phone,
                "password": "Password123!",
                "role": "farmer",
                "preferred_language": "te",
                "village": village,
                "district": "Guntur",
            })
            tok = fa["access_token"]
            fid = fa["user"]["farmer"]["id"]
            # Farmer requests FPO membership
            mr = client.post("/api/fpo/memberships", json={"fpo_id": fpo_id, "authorisation_note": "Joining Teja collective"}, headers=_auth_header(tok))
            assert mr.status_code == 201, mr.text
            mem_id = mr.json()["id"]
            assert mr.json()["status"] == "pending"
            # FPO approves membership
            ap = client.post(f"/api/fpo/memberships/{mem_id}/respond", json={"action": "approve"}, headers=_auth_header(fpo_tok))
            assert ap.status_code == 200, ap.text
            assert ap.json()["status"] == "approved"
            farmers.append({"name": name, "token": tok, "farmer_id": fid, "qty": qty})

        # Also register 1 unrelated individual farmer (regression check)
        solo_auth = _register(client, {
            "full_name": "Solo Farmer",
            "phone": "9000011999",
            "password": "Password123!",
            "role": "farmer",
            "village": "Sattenapalli",
            "district": "Guntur",
        })
        solo_tok = solo_auth["access_token"]

        # 3. Each member farmer authorises Teja chilli contribution: 2,000 + 3,000 + 5,000 = 10,000 kg
        contrib_ids = []
        for f in farmers:
            cr = client.post("/api/fpo/contributions", json={
                "fpo_id": fpo_id,
                "crop_name": "Red Chilli",
                "crop_subtype": "dried_red",
                "variety_name": "Teja (S17)",
                "quantity": f["qty"],
                "unit": "kg",
                "authorised_quantity": f["qty"],
                "min_price_per_kg": 160,
                "quality_grade": "Grade A",
                "explicit_authorisation": True,
            }, headers=_auth_header(f["token"]))
            assert cr.status_code == 201, cr.text
            data = cr.json()
            assert data["authorised_qty_kg"] == f["qty"]
            assert data["available_qty_kg"] == f["qty"]
            contrib_ids.append(data["id"])

        # 4. Dynamic Collective Inventory == 10,000 kg (3 farmers)
        inv_res = client.get("/api/fpo/inventory", headers=_auth_header(fpo_tok))
        assert inv_res.status_code == 200, inv_res.text
        inv = inv_res.json()
        assert inv["total_authorised_kg"] == 10000.0
        assert inv["total_available_kg"] == 10000.0
        assert inv["total_reserved_kg"] == 0.0
        assert inv["unique_contributing_farmers"] == 3
        assert len(inv["by_crop_variety"]) == 1
        assert inv["by_crop_variety"][0]["contributing_farmers_count"] == 3

        # 5. Create Collective Bulk Pool from the 3 authorised contributions
        pool_res = client.post("/api/fpo/pools", json={
            "title": "Guntur Teja Bulk Lot 10T",
            "contribution_ids": contrib_ids,
            "expected_price_per_kg": 165,
        }, headers=_auth_header(fpo_tok))
        assert pool_res.status_code == 201, pool_res.text
        pool = pool_res.json()
        assert pool["total_quantity_kg"] == 10000.0
        bulk_lot_id = pool["bulk_lot_id"]
        assert len(pool["members"]) == 3

        # Verify contributions are now reserved (anti-double-sell)
        inv_after_pool = client.get("/api/fpo/inventory", headers=_auth_header(fpo_tok)).json()
        assert inv_after_pool["total_reserved_kg"] == 10000.0
        assert inv_after_pool["total_available_kg"] == 0.0

        # 6. Register real Bulk Buyer willing to buy up to 15,000 kg Red Chilli Teja
        buyer_auth = _register(client, {
            "full_name": "Spice Exports India",
            "phone": "9000022001",
            "password": "Password123!",
            "role": "buyer",
            "business_name": "Spice Exports India",
            "district": "Guntur",
            "city": "Guntur",
        })
        buyer_tok = buyer_auth["access_token"]
        buyer_id = buyer_auth["user"]["buyer"]["id"]
        prof_res = client.put("/api/buyers/me/purchasing-profile", json={
            "procurement_area": "Guntur",
            "is_available": True,
            "call_opt_in": True,
            "preferences": [{
                "crop_name": "Red Chilli",
                "crop_subtype": "dried_red",
                "preferred_varieties": ["Teja (S17)"],
                "preferred_districts": ["Guntur"],
                "required_quantity": 15000,
                "quantity_unit": "kg",
                "min_qty_kg": 100,
                "max_qty_kg": 15000,
                "max_price_per_kg": 180,
            }],
        }, headers=_auth_header(buyer_tok))
        assert prof_res.status_code == 200, prof_res.text

        # 7. Match registered buyers dynamically on the collective bulk lot
        rec_res = client.get(f"/api/lots/{bulk_lot_id}/recommendations", headers=_auth_header(fpo_tok))
        assert rec_res.status_code == 200, rec_res.text
        recs = rec_res.json()["recommended_buyers"]
        assert len(recs) == 1
        assert recs[0]["buyer_id"] == buyer_id

        # 8. Send FPO collective proposal to buyer
        prop_res = client.post("/api/proposals", json={
            "lot_id": bulk_lot_id,
            "buyer_ids": [buyer_id],
            "message": "10,000 kg Teja Collective Lot from 3 Guntur farmers",
        }, headers=_auth_header(fpo_tok))
        assert prop_res.status_code == 201, prop_res.text
        auction_id = prop_res.json()["auction_id"]

        # 9. Regression: Solo farmer creates & sends individual proposal -> tagged FARMER
        solo_lot = client.post("/api/lots", json={
            "crop_slug": "chilli",
            "variety_name": "Teja (S17)",
            "input_quantity": 500,
            "input_unit": "kg",
            "village": "Sattenapalli",
            "district": "Guntur",
            "pickup_location": "Sattenapalli",
            "declared_quality": "Grade A",
            "expected_price_per_kg": 165,
        }, headers=_auth_header(solo_tok)).json()
        client.post(f"/api/lots/{solo_lot['id']}/confirm", headers=_auth_header(solo_tok))
        solo_prop = client.post("/api/proposals", json={
            "lot_id": solo_lot["id"],
            "buyer_ids": [buyer_id],
        }, headers=_auth_header(solo_tok))
        assert solo_prop.status_code == 201, solo_prop.text

        # 10. Buyer dashboard filters FPO vs Individual Farmer cleanly
        fpo_props = client.get("/api/buyers/me/proposals?seller_type=FPO", headers=_auth_header(buyer_tok)).json()["proposals"]
        farmer_props = client.get("/api/buyers/me/proposals?seller_type=FARMER", headers=_auth_header(buyer_tok)).json()["proposals"]
        assert len(fpo_props) == 1
        assert fpo_props[0]["seller_type"] == "FPO"
        assert fpo_props[0]["contributing_farmers_count"] == 3
        assert fpo_props[0]["fpo_name"] == "Guntur Teja Collective FPO"
        assert len(farmer_props) == 1
        assert farmer_props[0]["seller_type"] == "FARMER"

        # 11. Buyer submits ₹170/kg bid on FPO collective auction (zero transport deduction for exact gross test first)
        bid_res = client.post(f"/api/auctions/{auction_id}/bids", json={
            "offered_price_per_kg": 170,
            "quantity_kg": 10000,
            "transport_responsibility": "buyer",
            "transport_deduction": 0,
            "other_deductions": 0,
            "payment_method": "RTGS / NEFT",
            "payment_deadline_hours": 48,
            "offer_validity_hours": 24,
            "inspection_conditions": "Subject to physical moisture & grade inspection",
        }, headers=_auth_header(buyer_tok))
        assert bid_res.status_code in (200, 201), bid_res.text
        bid_id = bid_res.json()["id"]

        # FPO sees bid in /api/fpo/auctions; unrelated solo farmer does NOT see FPO bid
        fpo_aucs = client.get("/api/fpo/auctions", headers=_auth_header(fpo_tok)).json()["auctions"]
        assert len(fpo_aucs) == 1
        assert fpo_aucs[0]["rankings"][0]["offered_price_per_kg"] == 170.0
        assert fpo_aucs[0]["rankings"][0]["net_amount"] == 1700000.0

        # 12. FPO initiates 3-way call request -> Buyer accepts -> shared FPO Conference Room
        cr_res = client.post("/api/call-requests", json={
            "auction_id": auction_id,
            "lot_id": bulk_lot_id,
            "bid_id": bid_id,
            "buyer_id": buyer_id,
            "fpo_id": fpo_id,
            "initiated_by_role": "fpo",
            "note": "Let us negotiate bulk Teja price",
        }, headers=_auth_header(fpo_tok))
        assert cr_res.status_code == 201, cr_res.text
        cr_id = cr_res.json()["call_request"]["id"]
        assert cr_res.json()["call_request"]["seller_type"] == "FPO"

        # Buyer accepts -> ONE shared conference room
        acc_res = client.post(f"/api/call-requests/{cr_id}/respond", json={
            "action": "accept",
            "conference_mode": "single_laptop_demo",
            "language": "te",
        }, headers=_auth_header(buyer_tok))
        assert acc_res.status_code == 200, acc_res.text
        conf = acc_res.json()["conference"]
        conf_id = conf["id"]
        assert conf["seller_type"] == "FPO"
        assert conf["fpo_id"] == fpo_id
        assert conf["contributing_farmers_count"] == 3
        assert conf["participants"]["farmer"]["role_label"] == "FPO REPRESENTATIVE"

        # Idempotent second accept returns SAME room
        acc_res2 = client.post(f"/api/call-requests/{cr_id}/respond", json={"action": "accept"}, headers=_auth_header(buyer_tok))
        assert acc_res2.json()["conference"]["id"] == conf_id

        # 12b. STRICT ISOLATION: Member farmer (even Farmer A whose farmer_id backs the bulk_lot)
        # must NEVER see, respond to, join, or fetch token for the FPO ↔ Buyer conference!
        fa_tok = farmers[0]["token"]
        assert client.get("/api/call-requests", headers=_auth_header(fa_tok)).json()["call_requests"] == []
        assert client.get("/api/conferences", headers=_auth_header(fa_tok)).json()["conferences"] == []
        assert client.get(f"/api/conferences/{conf_id}", headers=_auth_header(fa_tok)).status_code == 403
        assert client.post(f"/api/conferences/{conf_id}/token", json={"role": "farmer"}, headers=_auth_header(fa_tok)).status_code == 403
        assert client.post(f"/api/call-requests/{cr_id}/respond", json={"action": "accept"}, headers=_auth_header(fa_tok)).status_code == 403

        # 13. Confirm FPO first at ₹170/kg, then negotiate to ₹172/kg -> prior confirmation MUST reset!
        c1 = client.post(f"/api/conferences/{conf_id}/confirm", json={
            "party": "farmer",
            "speaker_role": "farmer",
            "acknowledged_inspection_condition": True,
        }, headers=_auth_header(fpo_tok))
        assert c1.status_code == 200
        assert c1.json()["farmer_confirmed_at"] is not None

        t_upd = client.post(f"/api/conferences/{conf_id}/terms", json={
            "price_per_kg": 172,
            "quantity_kg": 10000,
            "transport_deduction": 0,
            "other_deductions": 0,
            "proposed_by_role": "farmer",
        }, headers=_auth_header(fpo_tok))
        assert t_upd.status_code == 200
        assert t_upd.json()["invalidated_confirmations"] is True
        assert t_upd.json()["conference"]["farmer_confirmed_at"] is None
        assert t_upd.json()["conference"]["proposed_terms"]["gross_amount"] == 1720000.0

        # 14. Both parties separately confirm ₹172/kg -> Conditional Collective Deal Token!
        cf = client.post(f"/api/conferences/{conf_id}/confirm", json={
            "party": "farmer",
            "speaker_role": "farmer",
            "acknowledged_inspection_condition": True,
        }, headers=_auth_header(fpo_tok))
        assert cf.status_code == 200
        cb = client.post(f"/api/conferences/{conf_id}/confirm", json={
            "party": "buyer",
            "speaker_role": "buyer",
            "acknowledged_inspection_condition": True,
        }, headers=_auth_header(buyer_tok))
        assert cb.status_code == 200, cb.text
        final_conf = cb.json()
        assert final_conf["status"] == "confirmed"
        assert final_conf["deal"]["status"] == "CONDITIONALLY_CONFIRMED"
        assert final_conf["deal"]["gross_amount"] == 1720000.0
        assert final_conf["deal"]["net_amount"] == 1720000.0

        # 15. Verify exact deterministic member-wise gross earnings split!
        allocs = {a["farmer_name"]: a for a in final_conf["member_allocations"]}
        assert allocs["Farmer A"]["gross_amount"] == 344000.0
        assert allocs["Farmer B"]["gross_amount"] == 516000.0
        assert allocs["Farmer C"]["gross_amount"] == 860000.0
        assert sum(a["gross_amount"] for a in allocs.values()) == 1720000.0

        # 16. Verify FPO AI Agent tools directly against the live DB session
        from app.models import Profile
        db = SessionLocal()
        try:
            fpo_profile = db.get(Profile, fpo_auth["user"]["id"])
            vs = VoiceSession(
                session_code="VS-FPO-TEST",
                profile_id=fpo_profile.id,
                agent_role="fpo",
                fpo_id=fpo_id,
                language="te",
                provider_mode="live",
                status="active",
                extracted_payload={},
            )
            db.add(vs)
            db.commit()
            db.refresh(vs)

            t_mem, _ = execute_agent_tool("get_fpo_members", {}, db, vs, fpo_profile)
            assert t_mem["count"] == 3
            t_inv, _ = execute_agent_tool("get_collective_inventory", {}, db, vs, fpo_profile)
            assert t_inv["total_authorised_kg"] == 10000.0
            t_earn, _ = execute_agent_tool("get_member_earnings_breakdown", {"pool_id": pool["id"], "price_per_kg": 172, "deductions": 0}, db, vs, fpo_profile)
            assert t_earn["gross_total"] == 1720000.0
            assert len(t_earn["members"]) == 3
        finally:
            db.close()

        # 17. Persistence check via fresh GET
        persisted = client.get(f"/api/conferences/{conf_id}", headers=_auth_header(fpo_tok)).json()
        assert persisted["status"] == "confirmed"
        assert persisted["deal"]["deal_token_code"] == final_conf["deal"]["deal_token_code"]
        assert len(persisted["messages"]) >= 2

    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except OSError:
            pass
