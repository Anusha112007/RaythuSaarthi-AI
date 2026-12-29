"""Dynamic Multilingual Crop Normalization & Registered Buyer Matching Engine.

Queries ALL registered buyers in the database (never restricted to seeded/demo buyers),
normalizes Telugu/English/transliterated crop names + subtypes (e.g., dried red chilli vs
fresh green chilli), separates mandatory eligibility from preference-based ranking, and
returns full transparent diagnostics (matched buyers + excluded buyers with exact reasons).
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Auction, Buyer, BuyerPreference, CropLot, Profile, Proposal


# Canonical multilingual crop map: (keywords) -> (slug, name_en, name_te, default_subtype)
_CROP_SYNONYMS: list[tuple[tuple[str, ...], str, str, str, str]] = [
    (("green chilli", "green chili", "pachi mirchi", "పచ్చి మిర్చి", "fresh chilli", "fresh green"), "chilli", "Green Chilli", "పచ్చి మిర్చి", "fresh_green"),
    (("red chilli", "red chili", "dry chilli", "dried chilli", "endu mirchi", "ఎండు మిర్చి", "teja", "sannam", "byadgi", "mirchi", "chilli", "chili", "మిర్చి", "తేజ"), "chilli", "Red Chilli", "ఎండు మిర్చి", "dried_red"),
    (("turmeric", "pasupu", "పసుపు", "haldi"), "turmeric", "Turmeric", "పసుపు", "any"),
    (("cotton", "patti", "పత్తి", "kapas"), "cotton", "Cotton", "పత్తి", "any"),
    (("paddy", "rice", "vari", "వరి", "ధాన్యం"), "paddy", "Paddy", "వరి", "any"),
    (("maize", "corn", "mokkajonna", "మొక్కజొన్న"), "maize", "Maize", "మొక్కజొన్న", "any"),
    (("black gram", "urad", "minumulu", "మినుములు", "black-gram"), "black-gram", "Black Gram", "మినుములు", "any"),
    (("groundnut", "peanut", "verusenaga", "వేరుశెనగ"), "groundnut", "Groundnut", "వేరుశెనగ", "any"),
    (("tomato", "tamata", "టమాటా", "టమాటో"), "tomato", "Tomato", "టమాటా", "any"),
    (("onion", "ullipaya", "ఉల్లిపాయ", "ఉల్లి"), "onion", "Onion", "ఉల్లిపాయ", "any"),
    (("mango", "mamidi", "మామిడి"), "mango", "Mango", "మామిడి", "any"),
    (("banana", "arati", "అరటి"), "banana", "Banana", "అరటి", "any"),
]


def normalize_crop_canonical(
    crop_name: str | None = None,
    crop_slug: str | None = None,
    variety_name: str | None = None,
    subtype_hint: str | None = None,
) -> dict[str, str]:
    """Return canonical {slug, name_en, name_te, subtype} across Telugu, English & transliteration."""
    combined = " ".join(
        x for x in (crop_slug or "", crop_name or "", variety_name or "") if x
    ).strip().lower()

    for keywords, slug, name_en, name_te, default_sub in _CROP_SYNONYMS:
        if any(kw in combined for kw in keywords):
            sub = (subtype_hint or "").strip().lower() or default_sub
            # Explicit subtype overrides if user said green vs red
            if slug == "chilli":
                if any(k in combined for k in ("green", "pachi", "పచ్చి", "fresh")):
                    sub = "fresh_green"
                elif any(k in combined for k in ("red", "dry", "dried", "endu", "ఎండు", "teja", "sannam", "byadgi", "తేజ")):
                    sub = "dried_red"
            return {"slug": slug, "name_en": name_en, "name_te": name_te, "subtype": sub}

    label = (crop_name or crop_slug or "Produce").strip().title()
    slug = re.sub(r"[^a-z0-9]+", "-", (crop_slug or label).lower()).strip("-") or "produce"
    return {"slug": slug, "name_en": label, "name_te": label, "subtype": (subtype_hint or "any").strip().lower()}


def normalize_variety_token(variety: str | None) -> str:
    raw = (variety or "").strip().lower()
    if any(k in raw for k in ("teja", "తేజ", "s17", "s-17")):
        return "teja"
    if any(k in raw for k in ("sannam", "334", "సన్నం")):
        return "sannam"
    if any(k in raw for k in ("byadgi", "బ్యాడ్గి")):
        return "byadgi"
    if any(k in raw for k in ("all", "any", "అన్నీ")):
        return "all"
    return re.sub(r"[^a-z0-9\u0C00-\u0C7F]+", " ", raw).strip()


def _location_tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    low = text.strip().lower()
    aliases = {
        "గుంటూరు": "guntur",
        "తెనాలి": "tenali",
        "మంగళగిరి": "mangalagiri",
        "విశాఖపట్నం": "visakhapatnam",
        "వైజాగ్": "visakhapatnam",
        "విజయవాడ": "vijayawada",
        "కృష్ణా": "krishna",
        "ప్రకాశం": "prakasam",
        "నెల్లూరు": "nellore",
        "కర్నూలు": "kurnool",
        "హైదరాబాద్": "hyderabad",
    }
    toks = {t for t in re.split(r"[,;/\s]+", low) if len(t) >= 3}
    for te_k, en_v in aliases.items():
        if te_k in low:
            toks.add(en_v)
    return toks


def _buyer_effective_capacity(pref: BuyerPreference) -> Decimal:
    if pref.remaining_capacity_kg is not None:
        return Decimal(str(pref.remaining_capacity_kg))
    if pref.required_qty_kg is not None:
        return Decimal(str(pref.required_qty_kg))
    return Decimal(str(pref.max_qty_kg or 50000))


def _evaluate_buyer_for_lot(
    buyer: Buyer,
    lot: CropLot,
    canon_lot: dict[str, str],
    lot_variety_tok: str,
    lot_qty_kg: Decimal,
    lot_expected: Decimal | None,
    lot_loc_tokens: set[str],
    proposal_by_buyer: dict[str, Proposal],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return (match_entry, None) if compatible, else (None, exclusion_entry)."""
    base_info = {
        "buyer_id": buyer.id,
        "business_name": buyer.business_name,
        "buyer_name": buyer.profile.full_name if buyer.profile else buyer.business_name,
        "city": buyer.city,
        "district": buyer.district,
        "state": buyer.state,
        "verification_status": buyer.verification_status,
        "call_opt_in": bool(buyer.call_opt_in),
        "is_available": bool(buyer.is_available),
        "is_demo": bool(buyer.profile.is_demo) if buyer.profile else False,
        "reliability_score": float(buyer.reliability_score or 80),
        "completed_deals_count": int(buyer.completed_deals_count or 0),
    }

    if not buyer.is_available:
        return None, {**base_info, "reason_code": "buyer_unavailable", "reason": "Buyer marked themselves unavailable."}

    prefs = list(buyer.preferences or [])
    if not prefs:
        return None, {**base_info, "reason_code": "profile_incomplete", "reason": "Buyer has not completed purchasing requirements yet."}

    # Evaluate each preference & keep the best matching one
    best_pref: BuyerPreference | None = None
    best_score = -1.0
    best_reasons: list[str] = []
    last_reject_code = "crop_mismatch"
    last_reject_msg = f"Buyer purchasing requirements do not include {canon_lot['name_en']}."

    for pref in prefs:
        p_canon = normalize_crop_canonical(
            crop_name=pref.crop_name,
            crop_slug=pref.crop_slug or None,
            subtype_hint=pref.crop_subtype if pref.crop_subtype and pref.crop_subtype != "any" else None,
        )
        # 1. Canonical crop match
        if p_canon["slug"] != canon_lot["slug"]:
            continue

        # 2. Subtype guard (fresh green chilli != dried red chilli!)
        p_sub = (pref.crop_subtype if pref.crop_subtype and pref.crop_subtype != "any" else p_canon["subtype"] or "any").lower()
        l_sub = (lot.crop_subtype if lot.crop_subtype and lot.crop_subtype != "any" else canon_lot["subtype"] or "any").lower()
        if p_sub not in ("any", "") and l_sub not in ("any", "") and p_sub != l_sub:
            last_reject_code = "crop_subtype_mismatch"
            last_reject_msg = f"Subtype mismatch: farmer has {l_sub.replace('_', ' ')}, buyer buys {p_sub.replace('_', ' ')}."
            continue

        # 3. Variety compatibility
        raw_vars = [str(v) for v in (pref.preferred_varieties or []) if v]
        norm_vars = [normalize_variety_token(v) for v in raw_vars]
        score = 35.0
        reasons = [f"Compatible crop: {canon_lot['name_en']}"]
        if not norm_vars or "all" in norm_vars or lot_variety_tok in norm_vars or any(
            lot_variety_tok and (lot_variety_tok in nv or nv in lot_variety_tok) for nv in norm_vars
        ):
            score += 15.0
            reasons.append(f"Compatible variety: {lot.variety_name}")
        else:
            # Strict variety mismatch only if buyer explicitly restricted to other varieties
            last_reject_code = "variety_mismatch"
            last_reject_msg = f"Buyer accepts {', '.join(raw_vars)}, but listing is {lot.variety_name}."
            continue

        # 4. Quantity & purchase capacity compatibility
        eff_cap = _buyer_effective_capacity(pref)
        if eff_cap < lot_qty_kg and not lot.allow_partial:
            last_reject_code = "insufficient_capacity"
            last_reject_msg = f"Buyer remaining capacity ({float(eff_cap):,.0f} kg) is below lot quantity ({float(lot_qty_kg):,.0f} kg)."
            continue
        # Soft check on min_qty_kg: never silently block a real registered buyer on a small lot if buyer didn't specify a strict high floor
        min_q = Decimal(str(pref.min_qty_kg or 0))
        small_lot_note = None
        if min_q > Decimal("50") and lot_qty_kg < min_q and not lot.allow_partial:
            last_reject_code = "below_min_quantity"
            last_reject_msg = f"Lot quantity ({float(lot_qty_kg):,.0f} kg) is below buyer minimum ({float(min_q):,.0f} kg)."
            continue
        if min_q > Decimal("0") and lot_qty_kg < min_q:
            small_lot_note = f"Small lot ({float(lot_qty_kg):,.0f} kg vs typical {float(min_q):,.0f} kg) — confirm pickup terms"

        score += 20.0
        reasons.append(f"Sufficient purchase capacity ({float(eff_cap):,.0f} kg)")
        if small_lot_note:
            reasons.append(small_lot_note)

        # 5. Price / budget compatibility (never reject unless strict max_price is far below expected)
        max_price = Decimal(str(pref.max_price_per_kg)) if pref.max_price_per_kg is not None else None
        if max_price is not None and lot_expected is not None:
            if max_price < (lot_expected * Decimal("0.85")):
                last_reject_code = "strict_budget_incompatible"
                last_reject_msg = f"Buyer max budget (₹{float(max_price):,.0f}/kg) is strictly below farmer expected price (₹{float(lot_expected):,.0f}/kg)."
                continue
            if max_price >= lot_expected:
                score += 12.0
                reasons.append(f"Compatible price expectation (up to ₹{float(max_price):,.0f}/kg)")
            else:
                score += 6.0
                reasons.append(f"Close price range (up to ₹{float(max_price):,.0f}/kg)")
        elif max_price is not None:
            score += 8.0
            reasons.append(f"Budget specified: up to ₹{float(max_price):,.0f}/kg")

        # 6. Region / procurement location bonus (never hard-exclude optional location)
        buyer_loc_toks = _location_tokens(f"{buyer.city} {buyer.district} {buyer.procurement_area} {' '.join(pref.preferred_districts or [])}")
        overlap = lot_loc_tokens & buyer_loc_toks
        if overlap:
            score += 13.0
            reasons.append(f"Suitable procurement area ({', '.join(sorted(t.title() for t in overlap))})")
        elif (buyer.state or "").strip().lower() == (lot.farmer.state if lot.farmer else "andhra pradesh").strip().lower():
            score += 6.0
            reasons.append(f"Same state ({buyer.state})")

        # 7. Verification & reliability bonus
        if (buyer.verification_status or "").upper() in ("VERIFIED", "APPROVED"):
            score += 5.0
            reasons.append("Admin-verified buyer")
        else:
            reasons.append("Registered buyer (pending admin verification for bidding)")

        if score > best_score:
            best_score = score
            best_pref = pref
            best_reasons = reasons

    if best_pref is None:
        return None, {**base_info, "reason_code": last_reject_code, "reason": last_reject_msg}

    existing_prop = proposal_by_buyer.get(buyer.id)
    eff_cap = _buyer_effective_capacity(best_pref)
    return {
        **base_info,
        "match_score": round(min(100.0, best_score), 2),
        "match_reasons": best_reasons,
        "can_bid_immediately": (buyer.verification_status or "").upper() in ("VERIFIED", "APPROVED"),
        "required_crop": best_pref.crop_name,
        "crop_slug": best_pref.crop_slug or canon_lot["slug"],
        "crop_subtype": best_pref.crop_subtype or canon_lot["subtype"],
        "accepted_varieties": best_pref.preferred_varieties or ["All varieties"],
        "required_qty_kg": float(best_pref.required_qty_kg) if best_pref.required_qty_kg is not None else None,
        "purchase_capacity_kg": float(eff_cap),
        "min_qty_kg": float(best_pref.min_qty_kg or 0),
        "min_price_per_kg": float(best_pref.min_price_per_kg) if best_pref.min_price_per_kg is not None else None,
        "max_price_per_kg": float(best_pref.max_price_per_kg) if best_pref.max_price_per_kg is not None else None,
        "procurement_area": buyer.procurement_area or ", ".join(best_pref.preferred_districts or []) or buyer.district,
        "transport_preference": best_pref.transport_preference or buyer.transport_preference or "buyer_pickup",
        "payment_preference": buyer.payment_preference or f"Within {best_pref.preferred_payment_hours}h",
        "preferred_payment_hours": int(best_pref.preferred_payment_hours or 48),
        "quality_requirement": best_pref.quality_requirement or buyer.quality_requirement,
        "proposal_status": existing_prop.status if existing_prop else None,
        "proposal_id": existing_prop.id if existing_prop else None,
        "auction_id": existing_prop.auction_id if existing_prop else None,
        "buyer": buyer,
    }, None


def match_registered_buyers_detailed(
    db: Session,
    lot: CropLot,
    *,
    only_approved: bool = False,
    include_demo: bool | None = None,
    max_results: int = 25,
) -> dict[str, Any]:
    """Query ONLY real registered buyers (is_demo == False) by default and return
    matched buyers + full exclusion diagnostics. Never accesses dummy/demo buyers
    unless explicitly requested via include_demo=True or INCLUDE_DEMO_BUYERS_IN_MATCHING=true.
    """
    from app.config import settings
    allow_demo = settings.include_demo_buyers_in_matching if include_demo is None else include_demo
    q = select(Buyer).join(Profile, Buyer.profile_id == Profile.id)
    if not allow_demo:
        q = q.where(Profile.is_demo.is_(False))
    all_buyers = db.scalars(q).all()
    canon_lot = normalize_crop_canonical(
        crop_name=lot.crop.name_en if lot.crop else "",
        crop_slug=lot.crop.slug if lot.crop else "",
        variety_name=lot.variety_name,
        subtype_hint=lot.crop_subtype if lot.crop_subtype and lot.crop_subtype != "any" else None,
    )
    lot_variety_tok = normalize_variety_token(lot.variety_name)
    lot_qty_kg = Decimal(str(lot.quantity_kg))
    lot_expected = Decimal(str(lot.expected_price_per_kg)) if lot.expected_price_per_kg is not None else None
    lot_loc_tokens = _location_tokens(f"{lot.village} {lot.district} {lot.pickup_location}")

    existing_props = db.scalars(select(Proposal).where(Proposal.lot_id == lot.id)).all()
    prop_map = {p.buyer_id: p for p in existing_props}

    matched: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    completed_profiles = 0

    enforce_verified = only_approved or settings.require_buyer_verification
    for buyer in all_buyers:
        if buyer.preferences and len(buyer.preferences) > 0:
            completed_profiles += 1
        b_status = (buyer.verification_status or "NOT_SUBMITTED").upper()
        if enforce_verified and b_status != "VERIFIED":
            reason_code = "account_suspended" if b_status == "SUSPENDED" else "verification_required"
            reason_msg = (
                "Buyer account is suspended and cannot participate in marketplace matching."
                if b_status == "SUSPENDED"
                else f"Buyer verification status is {b_status}. Only VERIFIED buyers appear in recommendations."
            )
            excluded.append({
                "buyer_id": buyer.id,
                "business_name": buyer.business_name,
                "verification_status": buyer.verification_status,
                "reason_code": reason_code,
                "reason": reason_msg,
            })
            continue
        m_entry, e_entry = _evaluate_buyer_for_lot(
            buyer, lot, canon_lot, lot_variety_tok, lot_qty_kg, lot_expected, lot_loc_tokens, prop_map
        )
        if m_entry is not None:
            matched.append(m_entry)
        elif e_entry is not None:
            excluded.append(e_entry)

    # Sort deterministically: approved first if same tier, highest match score, non-demo newly registered accounts ranked equally by real score!
    matched.sort(key=lambda m: (
        -m["match_score"],
        0 if (m["verification_status"] or "").upper() in ("VERIFIED", "APPROVED") else 1,
        -m["reliability_score"],
        m["business_name"],
    ))

    # Strip ORM object for JSON serialization convenience in diagnostics
    public_matched = [{k: v for k, v in m.items() if k != "buyer"} for m in matched[:max_results]]

    open_auction = db.scalar(
        select(Auction).where(
            Auction.lot_id == lot.id,
            Auction.status.in_(["OPEN", "COLLECTING_BIDS", "COUNTER_BIDDING", "AWAITING_FARMER_SELECTION"]),
        )
    )

    return {
        "farmer_id": lot.farmer_id,
        "lot_id": lot.id,
        "auction_id": open_auction.id if open_auction else None,
        "auction_code": open_auction.auction_code if open_auction else None,
        "lot_summary": {
            "crop_name": lot.crop.name_en if lot.crop else canon_lot["name_en"],
            "canonical_crop_slug": canon_lot["slug"],
            "crop_subtype": canon_lot["subtype"],
            "variety_name": lot.variety_name,
            "quantity_kg": float(lot_qty_kg),
            "expected_price_per_kg": float(lot_expected) if lot_expected is not None else None,
            "village": lot.village,
            "district": lot.district,
            "allow_partial": bool(lot.allow_partial),
        },
        "diagnostics": {
            "total_registered_buyers": len(all_buyers),
            "buyers_with_completed_profiles": completed_profiles,
            "eligible_buyers_count": len(matched),
            "recommended_buyer_ids": [m["buyer_id"] for m in public_matched],
            "excluded_buyers": excluded,
            "no_match_reason": (
                None if matched else (
                    "no_registered_buyers" if len(all_buyers) == 0
                    else "all_profiles_incomplete" if completed_profiles == 0
                    else excluded[0]["reason_code"] if excluded
                    else "no_compatible_buyers"
                )
            ),
        },
        "recommended_buyers": public_matched,
        "_matched_with_orm": matched[:max_results],
    }
