"""Idempotent demo dataset seeder for RythuSaarathi.
All accounts use fictional identities and reserved non-real phone numbers (99990XXXXX).
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Auction,
    AuctionParticipant,
    Bid,
    Buyer,
    BuyerPreference,
    BuyerVerification,
    CallRecord,
    Complaint,
    ConsentRecord,
    Crop,
    CropLot,
    CropVariety,
    Deal,
    DealRevision,
    Farmer,
    FPOCoordinator,
    Inspection,
    MarketPrice,
    Notification,
    PaymentRecord,
    Profile,
    Rating,
    Role,
)
from app.security.auth import hash_password
from app.services.auction_engine import log_audit
from app.utils.domain import calculate_bid_totals, compute_buyer_reliability, utc_now


DEMO_PASSWORD = "DemoUser@2026"


def seed_database(db: Session, force: bool = False) -> bool:
    """Seed database if empty (or when force=True after reset). Returns True if seeded."""
    if not force and db.scalar(select(Role.id).limit(1)) is not None:
        return False

    now = utc_now()
    today = date.today()
    pw_hash = hash_password(DEMO_PASSWORD)

    # 1. Roles
    roles: dict[str, Role] = {}
    for name, desc in [
        ("farmer", "Agricultural producer selling produce via voice or dashboard"),
        ("buyer", "Verified agricultural buyer placing competitive bids"),
        ("admin", "Platform administrator overseeing verification, auctions, and disputes"),
        ("fpo_coordinator", "FPO field coordinator assisting farmers with consent"),
    ]:
        r = Role(name=name, description=desc)
        db.add(r)
        roles[name] = r
    db.flush()

    # 2. Crops (6 categories) & Varieties
    crop_defs = [
        ("chilli", "Red Chilli", "మిర్చి", "Spices", "quintal", "Guntur dry red chillies for domestic & export spice trade", "/images/guntur-chilli.jpg", [("Teja (S17)", "తేజ (S17)"), ("Guntur Sannam (334)", "గుంటూరు సన్నం (334)"), ("Byadgi", "బ్యాడిగి")]),
        ("turmeric", "Turmeric", "పసుపు", "Spices", "quintal", "Sun-dried high-curcumin turmeric fingers and bulbs", "/images/market-inspection.jpg", [("Duggirala", "దుగ్గిరాల"), ("Salem", "సేలం")]),
        ("cotton", "Cotton", "పత్తి", "Fiber", "quintal", "Clean long-staple raw cotton bales", "/images/hero-farmer.jpg", [("Bunny Bt", "బన్నీ Bt"), ("MCU-5", "MCU-5")]),
        ("paddy", "Paddy", "వరి", "Grains", "quintal", "Fine-grain irrigated paddy lots", "/images/hero-farmer.jpg", [("BPT-5204", "BPT-5204"), ("Sona Masoori", "సోనా మసూరి")]),
        ("maize", "Maize", "మొక్కజొన్న", "Grains", "quintal", "Sun-dried yellow maize for feed and starch mills", "/images/market-inspection.jpg", [("Hybrid Yellow", "హైబ్రిడ్ పసుపు")]),
        ("black-gram", "Black Gram", "మినుములు", "Pulses", "quintal", "Machine-cleaned urad pulses", "/images/guntur-chilli.jpg", [("LBG-752", "LBG-752"), ("T-9", "T-9")]),
    ]
    crops: dict[str, Crop] = {}
    for slug, en, te, cat, unit, desc, img, vars_list in crop_defs:
        c = Crop(slug=slug, name_en=en, name_te=te, category=cat, default_unit=unit, description=desc, image_url=img)
        db.add(c)
        db.flush()
        for v_en, v_te in vars_list:
            db.add(CropVariety(crop_id=c.id, name_en=v_en, name_te=v_te, region_focus="Guntur"))
        crops[slug] = c
    db.flush()

    # 3. Admin & Coordinator
    admin_profile = Profile(
        role_id=roles["admin"].id,
        full_name="Ananya Rao (Demo Admin)",
        phone="9999000001",
        email="admin@rythusaarathi.demo",
        password_hash=pw_hash,
        preferred_language="en",
        is_demo=True,
    )
    coord_profile = Profile(
        role_id=roles["fpo_coordinator"].id,
        full_name="Srinivasulu Reddy (FPO Demo)",
        phone="9999000002",
        email="fpo@rythusaarathi.demo",
        password_hash=pw_hash,
        preferred_language="te",
        is_demo=True,
    )
    db.add_all([admin_profile, coord_profile])
    db.flush()

    coordinator = FPOCoordinator(
        profile_id=coord_profile.id,
        fpo_name="Amaravati Chilli Farmers Producer Org (Demo)",
        registration_number="FPO-AP-GNT-0104",
        district="Guntur",
        assigned_villages=["Tenali", "Mangalagiri", "Prathipadu", "Narasaraopet"],
    )
    db.add(coordinator)
    db.flush()

    # 4. Five Fictional Farmers
    farmer_defs = [
        ("Venkata Rao Kolli", "9999010001", "farmer@rythusaarathi.demo", "Tenali", "Tenali", "Guntur", "te", "Near Tenali Market Yard Gate 2", Decimal("4.5")),
        ("Lakshmi Narayana", "9999010002", "farmer2@rythusaarathi.demo", "Mangalagiri", "Mangalagiri", "Guntur", "te", "Mangalagiri Cold Storage Road", Decimal("6.0")),
        ("Padma Devi Gummadi", "9999010003", "farmer3@rythusaarathi.demo", "Prathipadu", "Prathipadu", "Guntur", "te", "Prathipadu Panchayat Godown", Decimal("3.2")),
        ("Subba Rao Muppala", "9999010004", "farmer4@rythusaarathi.demo", "Narasaraopet", "Narasaraopet", "Palnadu", "te", "Narasaraopet NH-544 Weighbridge", Decimal("8.0")),
        ("Koteswara Rao", "9999010005", "farmer5@rythusaarathi.demo", "Sattenapalli", "Sattenapalli", "Palnadu", "te", "Sattenapalli Yard Shed 4", Decimal("5.0")),
    ]
    farmers: list[Farmer] = []
    for name, phone, email, village, mandal, dist, lang, pickup, acres in farmer_defs:
        p = Profile(role_id=roles["farmer"].id, full_name=name, phone=phone, email=email, password_hash=pw_hash, preferred_language=lang, is_demo=True)
        db.add(p)
        db.flush()
        f = Farmer(
            profile_id=p.id,
            coordinator_id=coordinator.id,
            village=village,
            mandal=mandal,
            district=dist,
            state="Andhra Pradesh",
            default_pickup_location=pickup,
            land_area_acres=acres,
            upi_id_masked="****@upi",
            consent_status=True,
        )
        db.add(f)
        db.flush()
        db.add(ConsentRecord(profile_id=p.id, consent_type="automated_voice_calls", granted=True, channel="web", evidence_note="Demo seed consent"))
        farmers.append(f)

    # 5. Ten Fictional Buyers (8 approved & opted-in, 2 pending verification)
    buyer_defs = [
        ("Sri Lakshmi Spices Exports", "9999020001", "buyer@rythusaarathi.demo", "Exporter", "Guntur", "Guntur", "approved", True, 18, 1, 17, 1, ["chilli"], ["Teja (S17)", "Guntur Sannam (334)"], ["Guntur", "Palnadu"], 500, 20000, 24),
        ("Deccan Chilli Traders", "9999020002", "buyer2@rythusaarathi.demo", "Wholesale Trader", "Vijayawada", "NTR", "approved", True, 14, 1, 13, 1, ["chilli", "turmeric"], ["Teja (S17)", "Byadgi"], ["Guntur", "NTR", "Palnadu"], 500, 15000, 48),
        ("Amaravati Agro Foods", "9999020003", "buyer3@rythusaarathi.demo", "Processor", "Guntur", "Guntur", "approved", True, 22, 0, 21, 1, ["chilli", "turmeric"], ["Teja (S17)", "Guntur Sannam (334)"], ["Guntur", "Prakasam"], 300, 25000, 24),
        ("Krishna Delta Spices", "9999020004", "buyer4@rythusaarathi.demo", "Trader", "Tenali", "Guntur", "approved", True, 9, 1, 8, 1, ["chilli", "paddy"], ["Teja (S17)"], ["Guntur"], 200, 10000, 36),
        ("Palnadu Cotton & Grains", "9999020005", "buyer5@rythusaarathi.demo", "Mill", "Narasaraopet", "Palnadu", "approved", True, 12, 0, 12, 0, ["cotton", "maize", "paddy"], [], ["Palnadu", "Guntur"], 500, 30000, 48),
        ("Godavari Turmeric Mills", "9999020006", "buyer6@rythusaarathi.demo", "Processor", "Duggirala", "Guntur", "approved", True, 11, 1, 10, 1, ["turmeric", "black-gram"], ["Duggirala", "Salem"], ["Guntur", "NTR"], 300, 18000, 48),
        ("Coastal Spice Ventures", "9999020007", "buyer7@rythusaarathi.demo", "Exporter", "Ongole", "Prakasam", "approved", True, 7, 1, 6, 1, ["chilli"], ["Byadgi", "Guntur Sannam (334)"], ["Prakasam", "Guntur"], 1000, 40000, 72),
        ("Vijaya Pulse Merchants", "9999020008", "buyer8@rythusaarathi.demo", "Wholesale Trader", "Guntur", "Guntur", "approved", False, 6, 0, 6, 0, ["black-gram", "maize"], [], ["Guntur", "Palnadu"], 200, 12000, 48),
        ("Nagarjuna Spice Hub", "9999020009", "buyer9@rythusaarathi.demo", "Trader", "Guntur", "Guntur", "pending", True, 0, 0, 0, 0, ["chilli"], ["Teja (S17)"], ["Guntur"], 500, 10000, 48),
        ("Prakasam Agri Imports", "9999020010", "buyer10@rythusaarathi.demo", "Exporter", "Chirala", "Bapatla", "pending", True, 0, 0, 0, 0, ["chilli", "turmeric"], ["Teja (S17)"], ["Guntur", "Bapatla"], 1000, 20000, 72),
    ]
    buyers: list[Buyer] = []
    for idx, (bname, phone, email, btype, city, dist, vstatus, optin, comp, canc, ontime, late, c_list, v_list, d_list, min_q, max_q, pay_hrs) in enumerate(buyer_defs, start=1):
        p = Profile(role_id=roles["buyer"].id, full_name=f"{bname} Representative", phone=phone, email=email, password_hash=pw_hash, preferred_language="en", is_demo=True)
        db.add(p)
        db.flush()
        rel = compute_buyer_reliability(comp, canc, ontime, late)
        b = Buyer(
            profile_id=p.id,
            business_name=bname,
            business_type=btype,
            gst_number=f"37AABCD{1000+idx}F1Z5",
            mandi_license=f"APMC-GNT-{2020+idx}",
            city=city,
            district=dist,
            state="Andhra Pradesh",
            verification_status=vstatus,
            call_opt_in=optin,
            is_available=True,
            reliability_score=rel,
            completed_deals_count=comp,
            cancelled_deals_count=canc,
            on_time_payments_count=ontime,
            late_payments_count=late,
        )
        db.add(b)
        db.flush()
        for cname in c_list:
            db.add(BuyerPreference(
                buyer_id=b.id,
                crop_name=cname,
                preferred_varieties=v_list,
                preferred_districts=d_list,
                min_qty_kg=Decimal(str(min_q)),
                max_qty_kg=Decimal(str(max_q)),
                preferred_payment_hours=pay_hrs,
            ))
        db.add(BuyerVerification(
            buyer_id=b.id,
            document_type="APMC Mandi License & GST",
            document_number=f"APMC-GNT-{2020+idx}",
            status=vstatus,
            reviewer_id=admin_profile.id if vstatus == "approved" else None,
            review_notes="Verified demo buyer" if vstatus == "approved" else "Awaiting admin review",
            reviewed_at=now - timedelta(days=10) if vstatus == "approved" else None,
        ))
        if optin:
            db.add(ConsentRecord(profile_id=p.id, consent_type="automated_voice_calls", granted=True, channel="web", evidence_note="Demo buyer opt-in"))
        buyers.append(b)
    db.flush()

    # 6. Crop Lots (Hero Demo: 2,000 kg Teja Chilli from Tenali!)
    lot_hero = CropLot(
        farmer_id=farmers[0].id,
        coordinator_id=coordinator.id,
        crop_id=crops["chilli"].id,
        variety_name="Teja (S17)",
        input_quantity=Decimal("20"),
        input_unit="quintal",
        quantity_kg=Decimal("2000.00"),
        village="Tenali",
        district="Guntur",
        pickup_location="Near Tenali Market Yard Gate 2, Guntur",
        harvest_date=today - timedelta(days=12),
        declared_quality="Grade A",
        dryness_status="Sun-dried",
        visible_defects="Minimal stem break, deep red pods",
        storage_conditions="Dry jute bags on raised pallets",
        declared_moisture_pct=Decimal("10.5"),
        quality_notes="Uniform colour, farmer-declared — pending physical buyer inspection.",
        expected_price_per_kg=Decimal("162.00"),
        preferred_payment_timing="Within 24–48 hours",
        available_from=today,
        available_until=today + timedelta(days=7),
        status="in_auction",
        is_demo=True,
    )
    lot_2 = CropLot(
        farmer_id=farmers[1].id,
        coordinator_id=coordinator.id,
        crop_id=crops["chilli"].id,
        variety_name="Guntur Sannam (334)",
        input_quantity=Decimal("15"),
        input_unit="quintal",
        quantity_kg=Decimal("1500.00"),
        village="Mangalagiri",
        district="Guntur",
        pickup_location="Mangalagiri Cold Storage Road",
        harvest_date=today - timedelta(days=20),
        declared_quality="Grade A",
        dryness_status="Sun-dried",
        expected_price_per_kg=Decimal("155.00"),
        preferred_payment_timing="Within 48 hours",
        status="sold",
        is_demo=True,
    )
    lot_3 = CropLot(
        farmer_id=farmers[2].id,
        coordinator_id=coordinator.id,
        crop_id=crops["turmeric"].id,
        variety_name="Duggirala",
        input_quantity=Decimal("12"),
        input_unit="quintal",
        quantity_kg=Decimal("1200.00"),
        village="Prathipadu",
        district="Guntur",
        pickup_location="Prathipadu Panchayat Godown",
        harvest_date=today - timedelta(days=15),
        declared_quality="Standard",
        dryness_status="Boiled & Sun-dried",
        expected_price_per_kg=Decimal("128.00"),
        preferred_payment_timing="Within 48 hours",
        status="in_auction",
        is_demo=True,
    )
    lot_4 = CropLot(
        farmer_id=farmers[3].id,
        coordinator_id=coordinator.id,
        crop_id=crops["cotton"].id,
        variety_name="Bunny Bt",
        input_quantity=Decimal("3"),
        input_unit="tonne",
        quantity_kg=Decimal("3000.00"),
        village="Narasaraopet",
        district="Palnadu",
        pickup_location="Narasaraopet NH-544 Weighbridge",
        harvest_date=today - timedelta(days=8),
        declared_quality="Grade A",
        dryness_status="Low moisture",
        expected_price_per_kg=Decimal("71.00"),
        preferred_payment_timing="Same day RTGS",
        status="confirmed",
        is_demo=True,
    )
    db.add_all([lot_hero, lot_2, lot_3, lot_4])
    db.flush()

    # 7. Active Hero Auction: 2,000 kg Teja Chilli with 3 exact competing bids
    # Buyer A: ₹162/kg, ₹2,000 transport -> ₹3,22,000 net
    # Buyer B: ₹170/kg, ₹12,000 transport -> ₹3,28,000 net (#1 net!)
    # Buyer C: ₹158/kg, ₹0 transport -> ₹3,16,000 net
    auction_hero = Auction(
        auction_code="AUC-2026-TEJA01",
        lot_id=lot_hero.id,
        farmer_id=farmers[0].id,
        status="AWAITING_FARMER_SELECTION",
        auction_round=1,
        max_buyers=3,
        deadline_at=now + timedelta(hours=18),
        is_demo=True,
    )
    auction_turmeric = Auction(
        auction_code="AUC-2026-TURM02",
        lot_id=lot_3.id,
        farmer_id=farmers[2].id,
        status="COLLECTING_BIDS",
        auction_round=1,
        max_buyers=3,
        deadline_at=now + timedelta(hours=30),
        is_demo=True,
    )
    auction_done = Auction(
        auction_code="AUC-2026-SANN03",
        lot_id=lot_2.id,
        farmer_id=farmers[1].id,
        status="CLOSED",
        auction_round=1,
        max_buyers=3,
        deadline_at=now - timedelta(days=2),
        closed_at=now - timedelta(days=2),
        is_demo=True,
    )
    db.add_all([auction_hero, auction_turmeric, auction_done])
    db.flush()

    # Participants & exact 3 bids for hero auction
    hero_specs = [
        (buyers[0], Decimal("162.00"), Decimal("2000.00"), "shared", "NEFT / Bank Transfer", 24, "94.5", "voice_simulation"),
        (buyers[1], Decimal("170.00"), Decimal("12000.00"), "farmer", "RTGS", 48, "89.2", "voice_simulation"),
        (buyers[2], Decimal("158.00"), Decimal("0.00"), "buyer", "UPI / IMPS", 12, "96.0", "web"),
    ]
    for buyer, price, trans, resp, method, pay_hrs, score, chan in hero_specs:
        gross, net = calculate_bid_totals(price, Decimal("2000.00"), trans, Decimal("0"))
        db.add(AuctionParticipant(
            auction_id=auction_hero.id,
            buyer_id=buyer.id,
            match_score=Decimal(score),
            match_reasons=["Verified & opted-in", "Buys Red Chilli", "Teja (S17) match", "Guntur corridor"],
            invitation_status="bid_submitted",
            call_status="completed_simulated",
        ))
        db.add(Bid(
            auction_id=auction_hero.id,
            buyer_id=buyer.id,
            round_number=1,
            offered_price_per_kg=price,
            quantity_kg=Decimal("2000.00"),
            transport_responsibility=resp,
            transport_deduction=trans,
            other_deductions=Decimal("0.00"),
            gross_amount=gross,
            net_amount=net,
            payment_method=method,
            payment_deadline_hours=pay_hrs,
            inspection_conditions="Physical moisture & stem check at Tenali yard",
            expires_at=now + timedelta(hours=16),
            status="active",
            source_channel=chan,
        ))

    # Turmeric auction with 1 bid so far
    db.add(AuctionParticipant(auction_id=auction_turmeric.id, buyer_id=buyers[5].id, match_score=Decimal("91.0"), match_reasons=["Turmeric specialist", "Duggirala match"], invitation_status="bid_submitted", call_status="completed_simulated"))
    db.add(AuctionParticipant(auction_id=auction_turmeric.id, buyer_id=buyers[2].id, match_score=Decimal("87.5"), match_reasons=["Processor in Guntur"], invitation_status="contacted", call_status="simulated_ringing"))
    g_t, n_t = calculate_bid_totals(Decimal("132.00"), Decimal("1200.00"), Decimal("1500.00"), Decimal("0"))
    db.add(Bid(
        auction_id=auction_turmeric.id,
        buyer_id=buyers[5].id,
        round_number=1,
        offered_price_per_kg=Decimal("132.00"),
        quantity_kg=Decimal("1200.00"),
        transport_responsibility="shared",
        transport_deduction=Decimal("1500.00"),
        other_deductions=Decimal("0.00"),
        gross_amount=g_t,
        net_amount=n_t,
        payment_method="Bank Transfer / NEFT",
        payment_deadline_hours=48,
        expires_at=now + timedelta(hours=24),
        status="active",
        source_channel="web",
    ))

    # Completed auction + Deal + Inspection + Payment + Rating
    g_d, n_d = calculate_bid_totals(Decimal("159.00"), Decimal("1500.00"), Decimal("2000.00"), Decimal("500.00"))
    done_bid = Bid(
        auction_id=auction_done.id,
        buyer_id=buyers[0].id,
        round_number=1,
        offered_price_per_kg=Decimal("159.00"),
        quantity_kg=Decimal("1500.00"),
        transport_responsibility="shared",
        transport_deduction=Decimal("2000.00"),
        other_deductions=Decimal("500.00"),
        gross_amount=g_d,
        net_amount=n_d,
        payment_method="RTGS",
        payment_deadline_hours=24,
        expires_at=now - timedelta(days=2),
        status="selected",
        source_channel="voice_simulation",
    )
    db.add(done_bid)
    db.flush()
    auction_done.selected_bid_id = done_bid.id

    done_deal = Deal(
        deal_token_code="RS-2026-DEMO01",
        auction_id=auction_done.id,
        lot_id=lot_2.id,
        bid_id=done_bid.id,
        farmer_id=farmers[1].id,
        buyer_id=buyers[0].id,
        status="COMPLETED",
        agreed_quantity_kg=Decimal("1500.00"),
        agreed_price_per_kg=Decimal("159.00"),
        gross_amount=g_d,
        transport_deduction=Decimal("2000.00"),
        other_deductions=Decimal("500.00"),
        net_amount=n_d,
        payment_method="RTGS",
        payment_deadline_at=now - timedelta(days=1),
        pickup_location=lot_2.pickup_location,
        pickup_scheduled_at=now - timedelta(days=1, hours=12),
        inspection_conditions="Moisture under 12%, uniform sun-dried colour",
        farmer_confirmed_at=now - timedelta(days=2),
        buyer_confirmed_at=now - timedelta(days=2),
        is_demo=True,
    )
    db.add(done_deal)
    db.flush()
    db.add(DealRevision(deal_id=done_deal.id, previous_status="AWAITING_CONFIRMATION", new_status="COMPLETED", note="Demo completed trade with inspection and RTGS confirmation", changed_by=admin_profile.id))
    db.add(Inspection(deal_id=done_deal.id, inspector_id=coord_profile.id, result="accepted", measured_moisture_pct=Decimal("10.8"), dryness_rating="Excellent", visible_defects="Minor stem breaks (<2%)", storage_verified="Clean dry jute bags", notes="Passed physical quality inspection at Mangalagiri yard."))
    db.add(PaymentRecord(deal_id=done_deal.id, recorded_by=buyers[0].profile_id, amount=n_d, payment_method="RTGS", reference_id="DEMO-RTGS-8841209", status="confirmed", evidence_note="Demo settlement confirmation record", paid_at=now - timedelta(days=1)))
    db.add(Rating(deal_id=done_deal.id, rater_id=farmers[1].profile_id, ratee_id=buyers[0].profile_id, score=5, comment="Transparent weighing and fast payment (demo record)."))

    # 8. Simulated Voice Calls
    for idx, (buyer, status_c, dur) in enumerate([(buyers[0], "completed", 142), (buyers[1], "completed", 168), (buyers[2], "completed", 119)], start=1):
        db.add(CallRecord(
            provider="simulation",
            provider_call_sid=f"SIM-DEMO-CALL-0{idx}",
            direction="outbound",
            participant_profile_id=buyer.profile_id,
            participant_role="buyer",
            auction_id=auction_hero.id,
            status=status_c,
            duration_seconds=dur,
            is_simulated=True,
            metadata_json={"language": "te-IN", "notice": "Simulated call record for demo"},
        ))

    # 9. Sample Complaint & Notifications
    db.add(Complaint(
        reporter_id=farmers[3].profile_id,
        category="Weighment Clarification",
        subject="Demo query: tare weight deduction standard",
        description="Requesting confirmation on maximum allowed jute sack tare weight per quintal during pickup.",
        status="open",
    ))
    db.add(Notification(
        profile_id=farmers[0].profile_id,
        title="3 Competing Bids Ready!",
        message="Your 2,000 kg Teja Chilli auction (AUC-2026-TEJA01) received 3 offers up to ₹3,28,000 net. Compare and choose your preferred buyer.",
        category="auction_update",
        related_entity_type="auction",
        related_entity_id=auction_hero.id,
    ))
    db.add(Notification(
        profile_id=admin_profile.id,
        title="2 Buyers Awaiting Verification",
        message="Nagarjuna Spice Hub and Prakasam Agri Imports submitted APMC documents for approval.",
        category="verification",
    ))

    # 10. Sample Market Prices (14-day series clearly flagged is_sample_data=True)
    price_baselines = [
        ("Red Chilli", "Teja (S17)", "Guntur Mirchi Yard", "Guntur", 152, 174, 163),
        ("Red Chilli", "Guntur Sannam (334)", "Guntur Mirchi Yard", "Guntur", 142, 162, 153),
        ("Red Chilli", "Byadgi", "Warangal Market", "Warangal", 160, 188, 176),
        ("Turmeric", "Duggirala", "Duggirala Yard", "Guntur", 118, 138, 129),
        ("Cotton", "Bunny Bt", "Narasaraopet Market", "Palnadu", 65, 74, 70),
        ("Paddy", "Sona Masoori", "Tenali Yard", "Guntur", 22, 26, 24),
        ("Black Gram", "LBG-752", "Guntur Yard", "Guntur", 76, 86, 82),
    ]
    for crop_n, variety_n, market_n, dist_n, mn, mx, md in price_baselines:
        for d_off in range(13, -1, -1):
            obs = today - timedelta(days=d_off)
            wave = ((d_off % 5) - 2) * 1.5
            db.add(MarketPrice(
                crop_name=crop_n,
                variety=variety_n,
                market_name=market_n,
                district=dist_n,
                state="Telangana" if dist_n == "Warangal" else "Andhra Pradesh",
                min_price_per_kg=Decimal(str(round(mn + wave, 2))),
                max_price_per_kg=Decimal(str(round(mx + wave, 2))),
                modal_price_per_kg=Decimal(str(round(md + wave, 2))),
                observation_date=obs,
                data_source="Sample Indicative Dataset (Demo — Not Live Agmarknet)",
                is_sample_data=True,
                fetched_at=now,
            ))

    log_audit(db, "system.seed_demo", "database", None, admin_profile, {"farmers": 5, "buyers": 10, "auctions": 3})
    db.commit()
    return True
