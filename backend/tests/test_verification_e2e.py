"""Comprehensive E2E test for Farmer Verification (by FPO Officer) & GST-Based Buyer Verification (by Admin).

Runs strictly on an isolated SQLite DB + temp private_uploads dir (never touches live rythusaarathi.db).
"""

import os
import tempfile
from pathlib import Path

TMP_DIR = Path(tempfile.mkdtemp(prefix="rythubid_verif_"))
TEST_DB = TMP_DIR / "test_verif.db"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["REQUIRE_BUYER_VERIFICATION"] = "true"
os.environ["REQUIRE_FARMER_VERIFICATION"] = "true"
os.environ["ENABLE_DEMO_SEED"] = "false"
os.environ["INCLUDE_DEMO_BUYERS_IN_MATCHING"] = "false"

from fastapi.testclient import TestClient

from app.config import settings
settings.private_docs_dir = TMP_DIR / "private_uploads"

from app.main import app
from app.database import SessionLocal
from app.models import Profile, Role, VoiceSession
from app.security.auth import hash_password
from app.services.agent_tools import execute_agent_tool
from app.services.gst_validator import compute_gstin_checksum

VALID_PDF = b"%PDF-1.4\n% DEMO DOCUMENT - NOT AN OFFICIAL CERTIFICATE\n%%EOF"
VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _hdr(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def _register(client: TestClient, payload: dict) -> dict:
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code in (200, 201), f"register failed {r.status_code}: {r.text}"
    return r.json()


def _make_admin(client: TestClient) -> str:
    db = SessionLocal()
    try:
        role = db.scalar(db.query(Role).filter(Role.name == "admin").statement) if False else None
        from sqlalchemy import select
        role = db.scalar(select(Role).where(Role.name == "admin"))
        adm = Profile(
            role_id=role.id,
            full_name="Platform Admin",
            phone="9999000001",
            email="admin@rythubid.test",
            password_hash=hash_password("AdminPass123!"),
            is_active=True,
            is_demo=False,
        )
        db.add(adm)
        db.commit()
    finally:
        db.close()
    r = client.post("/api/auth/login", json={"identifier": "9999000001", "password": "AdminPass123!"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _valid_gstin(prefix14: str = "37ABCDE1234F1Z") -> str:
    return prefix14 + compute_gstin_checksum(prefix14)


def test_farmer_and_buyer_verification_e2e():
    with TestClient(app) as client:
        admin_tok = _make_admin(client)

        # 1. Register FPO A and unrelated FPO B
        fpo_a = _register(client, {
            "full_name": "Officer A", "phone": "9100000001", "password": "Password123!",
            "role": "fpo_coordinator", "district": "Guntur", "fpo_name": "FPO Alpha",
        })
        fpo_a_tok = fpo_a["access_token"]
        fpo_a_id = fpo_a["user"]["coordinator"]["id"]

        fpo_b = _register(client, {
            "full_name": "Officer B", "phone": "9100000002", "password": "Password123!",
            "role": "fpo_coordinator", "district": "Krishna", "fpo_name": "FPO Beta",
        })
        fpo_b_tok = fpo_b["access_token"]

        # 2. Register Farmer under FPO A -> automatically PENDING_VERIFICATION (never auto-verified!)
        farmer = _register(client, {
            "full_name": "Test Farmer", "phone": "9200000001", "password": "Password123!",
            "role": "farmer", "village": "Tenali", "mandal": "Tenali", "district": "Guntur",
            "coordinator_id": fpo_a_id, "farmer_category": "tenant_farmer",
            "crops_cultivated": ["Red Chilli", "Paddy"], "land_area_acres": 4.0,
            "is_demo_application": True,
        })
        f_tok = farmer["access_token"]
        assert farmer["user"]["farmer"]["verification_status"] == "PENDING_VERIFICATION"

        # Appears automatically in FPO A, NOT in FPO B!
        fa_list = client.get("/api/fpo/verifications", headers=_hdr(fpo_a_tok)).json()
        fb_list = client.get("/api/fpo/verifications", headers=_hdr(fpo_b_tok)).json()
        assert fa_list["counts"]["pending"] == 1
        assert fb_list["counts"]["total"] == 0
        fvr_id = fa_list["applications"][0]["id"]

        # 3. Upload valid synthetic PDF evidence + reject spoofed magic bytes
        bad_up = client.post(
            "/api/verification/farmer/documents",
            data={"document_type": "TENANCY_LEASE", "is_demo_document": "true"},
            files={"file": ("fake.pdf", b"not-a-real-pdf", "application/pdf")},
            headers=_hdr(f_tok),
        )
        assert bad_up.status_code == 422

        doc_up = client.post(
            "/api/verification/farmer/documents",
            data={"document_type": "TENANCY_LEASE", "is_demo_document": "true"},
            files={"file": ("demo_lease.pdf", VALID_PDF, "application/pdf")},
            headers=_hdr(f_tok),
        )
        assert doc_up.status_code == 201, doc_up.text
        doc_id = doc_up.json()["id"]

        # Private doc access RBAC: FPO A & Farmer & Admin = 200; FPO B & unauth = 403/401
        assert client.get(f"/api/verification/documents/{doc_id}", headers=_hdr(fpo_a_tok)).status_code == 200
        assert client.get(f"/api/verification/documents/{doc_id}", headers=_hdr(f_tok)).status_code == 200
        assert client.get(f"/api/verification/documents/{doc_id}", headers=_hdr(admin_tok)).status_code == 200
        assert client.get(f"/api/verification/documents/{doc_id}", headers=_hdr(fpo_b_tok)).status_code == 403
        assert client.get(f"/api/verification/documents/{doc_id}").status_code == 401

        # 4. Unverified Farmer blocked from marketplace selling & FPO contribution
        lot = client.post("/api/lots", json={
            "crop_slug": "chilli", "variety_name": "Teja (S17)", "input_quantity": 1000,
            "input_unit": "kg", "village": "Tenali", "district": "Guntur",
            "pickup_location": "Tenali", "declared_quality": "Grade A", "expected_price_per_kg": 165,
        }, headers=_hdr(f_tok)).json()
        assert client.post("/api/proposals", json={"lot_id": lot["id"], "buyer_ids": ["dummy"]}, headers=_hdr(f_tok)).status_code == 403
        assert client.post("/api/fpo/contributions", json={
            "fpo_id": fpo_a_id, "crop_name": "Red Chilli", "quantity": 500, "unit": "kg", "explicit_authorisation": True,
        }, headers=_hdr(f_tok)).status_code == 403

        # AI agent tool awareness & enforcement
        db = SessionLocal()
        try:
            fp = db.get(Profile, farmer["user"]["id"])
            vs_f = VoiceSession(session_code="VS-VF-1", profile_id=fp.id, farmer_id=farmer["user"]["farmer"]["id"], agent_role="farmer", provider_mode="live", status="active", extracted_payload={"lot_id": lot["id"]})
            db.add(vs_f)
            db.commit()
            st_res, _ = execute_agent_tool("get_farmer_verification_status", {}, db, vs_f, fp)
            assert st_res["verification_status"] == "PENDING_VERIFICATION"
            assert st_res["can_sell_or_send_proposals"] is False
            blk_res, _ = execute_agent_tool("send_crop_proposal", {"lot_id": lot["id"], "buyer_ids": ["x"]}, db, vs_f, fp)
            assert blk_res.get("blocked_by_verification") is True
        finally:
            db.close()

        # 5. Cross-FPO Officer B CANNOT approve/reject Farmer under FPO A!
        assert client.post(f"/api/fpo/verifications/{fvr_id}/review", json={"action": "approve"}, headers=_hdr(fpo_b_tok)).status_code == 403

        # 6. Request Additional Info (requires reason) -> Resubmit -> Reject (requires reason) -> Resubmit -> Approve!
        assert client.post(f"/api/fpo/verifications/{fvr_id}/review", json={"action": "request_info"}, headers=_hdr(fpo_a_tok)).status_code == 422
        ri = client.post(f"/api/fpo/verifications/{fvr_id}/review", json={"action": "request_info", "reason": "Upload clearer lease page"}, headers=_hdr(fpo_a_tok))
        assert ri.status_code == 200 and ri.json()["status"] == "ADDITIONAL_INFORMATION_REQUIRED"

        resub = client.post("/api/verification/farmer/submit", json={"fpo_id": fpo_a_id, "farmer_category": "tenant_farmer", "crops_cultivated": ["Red Chilli"], "is_demo_application": True}, headers=_hdr(f_tok))
        assert resub.status_code == 201 and resub.json()["status"] == "PENDING_VERIFICATION"

        rj = client.post(f"/api/fpo/verifications/{fvr_id}/review", json={"action": "reject", "reason": "Missing date on lease"}, headers=_hdr(fpo_a_tok))
        assert rj.status_code == 200 and rj.json()["status"] == "REJECTED"

        resub2 = client.post("/api/verification/farmer/submit", json={"fpo_id": fpo_a_id, "farmer_category": "tenant_farmer", "crops_cultivated": ["Red Chilli"], "is_demo_application": True}, headers=_hdr(f_tok))
        assert resub2.status_code == 201 and resub2.json()["status"] == "PENDING_VERIFICATION"

        ap = client.post(f"/api/fpo/verifications/{fvr_id}/review", json={
            "action": "approve", "documents_reviewed": True, "farming_activity_confirmed": True,
            "fpo_membership_confirmed": True, "field_verification_performed": False,
        }, headers=_hdr(fpo_a_tok))
        assert ap.status_code == 200 and ap.json()["status"] == "VERIFIED"
        assert client.get("/api/verification/farmer/me", headers=_hdr(f_tok)).json()["is_verified"] is True

        # Now farmer CAN contribute to FPO!
        cc = client.post("/api/fpo/contributions", json={
            "fpo_id": fpo_a_id, "crop_name": "Red Chilli", "variety_name": "Teja (S17)", "quantity": 500, "unit": "kg", "explicit_authorisation": True,
        }, headers=_hdr(f_tok))
        assert cc.status_code == 201, cc.text

        # ================= BUYER GST VERIFICATION =================
        # 7. Invalid GSTIN format -> 422; bad checksum (non-demo) -> 422
        assert client.post("/api/auth/register", json={
            "full_name": "Bad Buyer", "phone": "9300000001", "password": "Password123!",
            "role": "buyer", "business_name": "Bad Corp", "gst_number": "INVALIDGST",
        }).status_code == 422

        good_gst = _valid_gstin("37ABCDE1234F1Z")
        wrong_check = "37ABCDE1234F1Z" + ("0" if good_gst[-1] != "0" else "1")
        assert client.post("/api/auth/register", json={
            "full_name": "Bad Check", "phone": "9300000002", "password": "Password123!",
            "role": "buyer", "business_name": "Bad Check Corp", "gst_number": wrong_check, "is_demo_application": False,
        }).status_code == 422

        # 8. Register Buyer with valid GSTIN -> starts PENDING_VERIFICATION (NEVER auto-approved!)
        buyer = _register(client, {
            "full_name": "Demo Buyer", "phone": "9300000003", "password": "Password123!",
            "role": "buyer", "business_name": "Spice Traders Test", "legal_business_name": "Spice Traders Test Pvt Ltd",
            "district": "Guntur", "village": "Guntur", "gst_number": good_gst,
            "preferred_crop": "Red Chilli", "preferred_crop_subtype": "dried_red",
            "preferred_varieties": ["Teja (S17)"], "required_quantity": 5000, "required_quantity_unit": "kg",
            "max_price_per_kg": 180, "is_demo_application": True,
        })
        b_tok = buyer["access_token"]
        b_id = buyer["user"]["buyer"]["id"]
        assert buyer["user"]["buyer"]["verification_status"] == "PENDING_VERIFICATION"

        # Duplicate GSTIN -> 409
        dup = client.post("/api/auth/register", json={
            "full_name": "Dup Buyer", "phone": "9300000004", "password": "Password123!",
            "role": "buyer", "business_name": "Dup Traders", "gst_number": good_gst, "is_demo_application": True,
        })
        assert dup.status_code == 409

        # Upload GST certificate PNG -> MUST STILL BE PENDING_VERIFICATION!
        gst_doc = client.post(
            "/api/verification/buyer/documents",
            data={"document_type": "GST_CERTIFICATE", "is_demo_document": "true"},
            files={"file": ("demo_gst.png", VALID_PNG, "image/png")},
            headers=_hdr(b_tok),
        )
        assert gst_doc.status_code == 201
        gst_doc_id = gst_doc.json()["id"]
        assert client.get("/api/verification/buyer/me", headers=_hdr(b_tok)).json()["verification_status"] == "PENDING_VERIFICATION"
        # Unrelated FPO cannot access Buyer's private GST certificate!
        assert client.get(f"/api/verification/documents/{gst_doc_id}", headers=_hdr(fpo_a_tok)).status_code == 403

        # 9. Unverified Buyer MUST NOT appear in Farmer recommendations!
        recs_before = client.get(f"/api/lots/{lot['id']}/recommendations", headers=_hdr(f_tok)).json()
        assert len(recs_before["recommended_buyers"]) == 0
        assert any(e["reason_code"] == "verification_required" for e in recs_before["diagnostics"]["excluded_buyers"])

        # Proposal & auction exist so we can test unverified bid blocking
        prop_res = client.post("/api/proposals", json={"lot_id": lot["id"], "buyer_ids": [b_id]}, headers=_hdr(f_tok))
        assert prop_res.status_code == 201
        auc_id = prop_res.json()["auction_id"]
        assert client.post(f"/api/auctions/{auc_id}/bids", json={
            "offered_price_per_kg": 170, "quantity_kg": 1000, "transport_responsibility": "buyer",
            "transport_deduction": 0, "other_deductions": 0, "payment_method": "RTGS", "payment_deadline_hours": 48,
            "offer_validity_hours": 24, "inspection_conditions": "Standard check",
        }, headers=_hdr(b_tok)).status_code == 403

        # Non-admin CANNOT approve buyer
        bvr_list = client.get("/api/admin/verifications/buyers", headers=_hdr(admin_tok)).json()
        assert bvr_list["counts"]["pending"] == 1
        bvr_id = bvr_list["applications"][0]["id"]
        assert client.post(f"/api/admin/verifications/buyers/{bvr_id}/review", json={"action": "approve"}, headers=_hdr(fpo_a_tok)).status_code == 403

        # 10. Admin records demo GST check (honestly official_gst_checked=False!) -> approves Buyer -> VERIFIED
        gc = client.post(f"/api/admin/verifications/buyers/{bvr_id}/gst-check", json={
            "method": "demo_not_official", "observed_legal_name": "Spice Traders Test Pvt Ltd",
        }, headers=_hdr(admin_tok))
        assert gc.status_code == 200
        assert gc.json()["official_gst_checked"] is False
        assert gc.json()["official_gst_status"] == "DEMO_NOT_OFFICIALLY_CHECKED"

        b_ap = client.post(f"/api/admin/verifications/buyers/{bvr_id}/review", json={
            "action": "approve", "certificate_reviewed": True, "business_name_match": True,
        }, headers=_hdr(admin_tok))
        assert b_ap.status_code == 200 and b_ap.json()["status"] == "VERIFIED"

        # 11. Approved Buyer now APPEARS in Farmer recommendations & CAN submit a bid!
        recs_after = client.get(f"/api/lots/{lot['id']}/recommendations", headers=_hdr(f_tok)).json()
        assert len(recs_after["recommended_buyers"]) == 1
        assert recs_after["recommended_buyers"][0]["buyer_id"] == b_id

        bid_ok = client.post(f"/api/auctions/{auc_id}/bids", json={
            "offered_price_per_kg": 170, "quantity_kg": 1000, "transport_responsibility": "buyer",
            "transport_deduction": 0, "other_deductions": 0, "payment_method": "RTGS", "payment_deadline_hours": 48,
            "offer_validity_hours": 24, "inspection_conditions": "Standard check",
        }, headers=_hdr(b_tok))
        assert bid_ok.status_code in (200, 201), bid_ok.text

        # 12. Admin SUSPENDS Buyer -> immediately excluded from new recommendations & blocked from new bids!
        sus = client.post(f"/api/admin/verifications/buyers/{bvr_id}/review", json={
            "action": "suspend", "reason": "Compliance review hold",
        }, headers=_hdr(admin_tok))
        assert sus.status_code == 200 and sus.json()["status"] == "SUSPENDED"
        recs_sus = client.get(f"/api/lots/{lot['id']}/recommendations", headers=_hdr(f_tok)).json()
        assert len(recs_sus["recommended_buyers"]) == 0
        assert any(e["reason_code"] == "account_suspended" for e in recs_sus["diagnostics"]["excluded_buyers"])
