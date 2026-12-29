"""Consistent role-safe JSON serializers for RythuSaarathi backend."""

from __future__ import annotations

from typing import Any

from app.models import Auction, Bid, Buyer, CropLot, Deal, Profile
from app.utils.domain import mask_phone


def serialize_profile(p: Profile) -> dict[str, Any]:
    role_name = p.role.name if p.role else "farmer"
    data: dict[str, Any] = {
        "id": p.id,
        "full_name": p.full_name,
        "phone": p.phone,
        "email": p.email,
        "role": role_name,
        "preferred_language": p.preferred_language,
        "is_active": p.is_active,
        "is_demo": p.is_demo,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
    if p.farmer:
        data["farmer"] = {
            "id": p.farmer.id,
            "village": p.farmer.village,
            "mandal": p.farmer.mandal,
            "district": p.farmer.district,
            "state": p.farmer.state,
            "default_pickup_location": p.farmer.default_pickup_location,
            "land_area_acres": float(p.farmer.land_area_acres) if p.farmer.land_area_acres is not None else None,
            "farmer_category": getattr(p.farmer, "farmer_category", "owner_cultivator") or "owner_cultivator",
            "crops_cultivated": getattr(p.farmer, "crops_cultivated", []) or [],
            "verification_status": getattr(p.farmer, "verification_status", "NOT_SUBMITTED") or "NOT_SUBMITTED",
            "verified_at": p.farmer.verified_at.isoformat() if getattr(p.farmer, "verified_at", None) else None,
            "verification_notes": getattr(p.farmer, "verification_notes", "") or "",
            "coordinator_id": p.farmer.coordinator_id,
            "consent_status": p.farmer.consent_status,
        }
    if p.buyer:
        data["buyer"] = serialize_buyer(p.buyer, include_private=True)
    if p.coordinator:
        data["coordinator"] = {
            "id": p.coordinator.id,
            "fpo_name": p.coordinator.fpo_name,
            "district": p.coordinator.district,
            "assigned_villages": p.coordinator.assigned_villages,
        }
    return data


def serialize_buyer(b: Buyer, include_private: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": b.id,
        "profile_id": b.profile_id,
        "business_name": b.business_name,
        "business_type": b.business_type,
        "city": b.city,
        "district": b.district,
        "state": b.state,
        "verification_status": b.verification_status,
        "verification_notes": getattr(b, "verification_notes", "") or "",
        "business_category": getattr(b, "business_category", "gst_registered_commercial") or "gst_registered_commercial",
        "legal_business_name": getattr(b, "legal_business_name", "") or b.business_name,
        "business_address": getattr(b, "business_address", "") or "",
        "verified_at": b.verified_at.isoformat() if getattr(b, "verified_at", None) else None,
        "call_opt_in": b.call_opt_in,
        "is_available": b.is_available,
        "profile_completed": bool(getattr(b, "profile_completed", False) and len(b.preferences or []) > 0),
        "procurement_area": getattr(b, "procurement_area", "") or b.district,
        "quality_requirement": getattr(b, "quality_requirement", "") or "Standard physical quality check",
        "transport_preference": getattr(b, "transport_preference", "") or "buyer_pickup",
        "payment_preference": getattr(b, "payment_preference", "") or "Bank Transfer / NEFT",
        "reliability_score": float(b.reliability_score),
        "completed_deals_count": b.completed_deals_count,
        "cancelled_deals_count": b.cancelled_deals_count,
        "on_time_payments_count": b.on_time_payments_count,
        "late_payments_count": b.late_payments_count,
        "preferences": [
            {
                "id": pr.id,
                "crop_name": pr.crop_name,
                "crop_slug": getattr(pr, "crop_slug", "") or "",
                "crop_subtype": getattr(pr, "crop_subtype", "any") or "any",
                "preferred_varieties": pr.preferred_varieties,
                "preferred_districts": pr.preferred_districts,
                "required_qty_kg": float(pr.required_qty_kg) if getattr(pr, "required_qty_kg", None) is not None else None,
                "min_qty_kg": float(pr.min_qty_kg),
                "max_qty_kg": float(pr.max_qty_kg),
                "remaining_capacity_kg": float(pr.remaining_capacity_kg) if getattr(pr, "remaining_capacity_kg", None) is not None else None,
                "min_price_per_kg": float(pr.min_price_per_kg) if getattr(pr, "min_price_per_kg", None) is not None else None,
                "max_price_per_kg": float(pr.max_price_per_kg) if getattr(pr, "max_price_per_kg", None) is not None else None,
                "quality_requirement": getattr(pr, "quality_requirement", "") or "",
                "transport_preference": getattr(pr, "transport_preference", "") or "",
                "preferred_payment_hours": pr.preferred_payment_hours,
            }
            for pr in (b.preferences or [])
        ],
    }
    if include_private:
        out["gst_number"] = b.gst_number
        out["mandi_license"] = b.mandi_license
        out["phone"] = b.profile.phone if b.profile else None
        out["email"] = b.profile.email if b.profile else None
        out["verifications"] = [
            {
                "id": v.id,
                "document_type": v.document_type,
                "document_number": v.document_number,
                "status": v.status,
                "review_notes": v.review_notes,
                "reviewed_at": v.reviewed_at.isoformat() if v.reviewed_at else None,
            }
            for v in (b.verifications or [])
        ]
    else:
        out["phone_masked"] = mask_phone(b.profile.phone if b.profile else "")
    return out


def serialize_lot(lot: CropLot, include_farmer_contact: bool = False) -> dict[str, Any]:
    return {
        "id": lot.id,
        "farmer_id": lot.farmer_id,
        "farmer_name": lot.farmer.profile.full_name if lot.farmer and lot.farmer.profile else "Farmer",
        "farmer_phone": lot.farmer.profile.phone if (include_farmer_contact and lot.farmer and lot.farmer.profile) else mask_phone(lot.farmer.profile.phone if lot.farmer and lot.farmer.profile else ""),
        "crop_id": lot.crop_id,
        "crop_slug": lot.crop.slug if lot.crop else "",
        "crop_name_en": lot.crop.name_en if lot.crop else "",
        "crop_name_te": lot.crop.name_te if lot.crop else "",
        "crop_image_url": lot.crop.image_url if lot.crop else None,
        "variety_name": lot.variety_name,
        "input_quantity": float(lot.input_quantity),
        "input_unit": lot.input_unit,
        "quantity_kg": float(lot.quantity_kg),
        "village": lot.village,
        "district": lot.district,
        "pickup_location": lot.pickup_location,
        "harvest_date": lot.harvest_date.isoformat() if lot.harvest_date else None,
        "declared_quality": lot.declared_quality,
        "quality_disclaimer": "Farmer-declared quality — not lab-certified",
        "dryness_status": lot.dryness_status,
        "visible_defects": lot.visible_defects,
        "storage_conditions": lot.storage_conditions,
        "declared_moisture_pct": float(lot.declared_moisture_pct) if lot.declared_moisture_pct is not None else None,
        "quality_notes": lot.quality_notes,
        "expected_price_per_kg": float(lot.expected_price_per_kg) if lot.expected_price_per_kg is not None else None,
        "preferred_payment_timing": lot.preferred_payment_timing,
        "available_from": lot.available_from.isoformat() if lot.available_from else None,
        "available_until": lot.available_until.isoformat() if lot.available_until else None,
        "status": lot.status,
        "is_demo": lot.is_demo,
        "images": [
            {"id": img.id, "file_url": img.file_url, "caption": img.caption, "source_role": img.source_role}
            for img in (lot.images or [])
        ],
        "created_at": lot.created_at.isoformat() if lot.created_at else None,
    }


def serialize_bid(b: Bid) -> dict[str, Any]:
    return {
        "id": b.id,
        "auction_id": b.auction_id,
        "buyer_id": b.buyer_id,
        "buyer_name": b.buyer.business_name if b.buyer else "Verified Buyer",
        "buyer_reliability_score": float(b.buyer.reliability_score) if b.buyer else 80.0,
        "round_number": b.round_number,
        "offered_price_per_kg": float(b.offered_price_per_kg),
        "quantity_kg": float(b.quantity_kg),
        "transport_responsibility": b.transport_responsibility,
        "transport_deduction": float(b.transport_deduction),
        "other_deductions": float(b.other_deductions),
        "gross_amount": float(b.gross_amount),
        "net_amount": float(b.net_amount),
        "payment_method": b.payment_method,
        "payment_deadline_hours": b.payment_deadline_hours,
        "inspection_conditions": b.inspection_conditions,
        "expires_at": b.expires_at.isoformat(),
        "status": b.status,
        "source_channel": b.source_channel,
        "revisions_count": len(b.revisions or []),
        "created_at": b.created_at.isoformat(),
    }


def serialize_auction(a: Auction, include_farmer_contact: bool = False) -> dict[str, Any]:
    return {
        "id": a.id,
        "auction_code": a.auction_code,
        "lot_id": a.lot_id,
        "farmer_id": a.farmer_id,
        "lot": serialize_lot(a.lot, include_farmer_contact=include_farmer_contact),
        "status": a.status,
        "auction_round": a.auction_round,
        "max_buyers": a.max_buyers,
        "selected_bid_id": a.selected_bid_id,
        "version": a.version,
        "deadline_at": a.deadline_at.isoformat(),
        "closed_at": a.closed_at.isoformat() if a.closed_at else None,
        "cancel_reason": a.cancel_reason,
        "participants_count": len(a.participants or []),
        "active_bids_count": sum(1 for b in (a.bids or []) if b.status in ("active", "selected")),
        "is_demo": a.is_demo,
        "participants": [
            {
                "id": p.id,
                "buyer_id": p.buyer_id,
                "buyer_name": p.buyer.business_name if p.buyer else "Buyer",
                "city": p.buyer.city if p.buyer else "",
                "reliability_score": float(p.buyer.reliability_score) if p.buyer else 80.0,
                "match_score": float(p.match_score),
                "match_reasons": p.match_reasons,
                "invitation_status": p.invitation_status,
                "call_status": p.call_status,
            }
            for p in (a.participants or [])
        ],
        "created_at": a.created_at.isoformat(),
    }


def serialize_deal(d: Deal, include_contacts: bool = False) -> dict[str, Any]:
    return {
        "id": d.id,
        "deal_token_code": d.deal_token_code,
        "auction_id": d.auction_id,
        "lot_id": d.lot_id,
        "bid_id": d.bid_id,
        "farmer_id": d.farmer_id,
        "buyer_id": d.buyer_id,
        "status": d.status,
        "farmer_name": d.farmer.profile.full_name if d.farmer and d.farmer.profile else "",
        "farmer_location": f"{d.farmer.village}, {d.farmer.district}" if d.farmer else "",
        "farmer_phone": d.farmer.profile.phone if (include_contacts and d.farmer and d.farmer.profile) else mask_phone(d.farmer.profile.phone if d.farmer and d.farmer.profile else ""),
        "buyer_name": d.buyer.business_name if d.buyer else "",
        "buyer_location": f"{d.buyer.city}, {d.buyer.district}" if d.buyer else "",
        "buyer_reliability_score": float(d.buyer.reliability_score) if d.buyer else 80.0,
        "crop_name_en": d.lot.crop.name_en if d.lot and d.lot.crop else "",
        "variety_name": d.lot.variety_name if d.lot else "",
        "agreed_quantity_kg": float(d.agreed_quantity_kg),
        "agreed_price_per_kg": float(d.agreed_price_per_kg),
        "gross_amount": float(d.gross_amount),
        "transport_deduction": float(d.transport_deduction),
        "other_deductions": float(d.other_deductions),
        "net_amount": float(d.net_amount),
        "payment_method": d.payment_method,
        "payment_deadline_at": d.payment_deadline_at.isoformat(),
        "pickup_location": d.pickup_location,
        "pickup_scheduled_at": d.pickup_scheduled_at.isoformat() if d.pickup_scheduled_at else None,
        "inspection_conditions": d.inspection_conditions,
        "farmer_confirmed_at": d.farmer_confirmed_at.isoformat() if d.farmer_confirmed_at else None,
        "buyer_confirmed_at": d.buyer_confirmed_at.isoformat() if d.buyer_confirmed_at else None,
        "renegotiation_farmer_approved": d.renegotiation_farmer_approved,
        "renegotiation_buyer_approved": d.renegotiation_buyer_approved,
        "proposed_revised_price": float(d.proposed_revised_price) if d.proposed_revised_price is not None else None,
        "proposed_revised_qty": float(d.proposed_revised_qty) if d.proposed_revised_qty is not None else None,
        "is_demo": d.is_demo,
        "inspections": [
            {
                "id": ins.id,
                "result": ins.result,
                "measured_moisture_pct": float(ins.measured_moisture_pct) if ins.measured_moisture_pct is not None else None,
                "dryness_rating": ins.dryness_rating,
                "visible_defects": ins.visible_defects,
                "storage_verified": ins.storage_verified,
                "revised_quantity_kg": float(ins.revised_quantity_kg) if ins.revised_quantity_kg is not None else None,
                "revised_price_per_kg": float(ins.revised_price_per_kg) if ins.revised_price_per_kg is not None else None,
                "notes": ins.notes,
                "inspected_at": ins.inspected_at.isoformat(),
            }
            for ins in (d.inspections or [])
        ],
        "payments": [
            {
                "id": pay.id,
                "amount": float(pay.amount),
                "payment_method": pay.payment_method,
                "reference_id": pay.reference_id,
                "status": pay.status,
                "evidence_note": pay.evidence_note,
                "paid_at": pay.paid_at.isoformat() if pay.paid_at else None,
                "created_at": pay.created_at.isoformat(),
            }
            for pay in (d.payments or [])
        ],
        "revisions": [
            {
                "id": rev.id,
                "previous_status": rev.previous_status,
                "new_status": rev.new_status,
                "note": rev.note,
                "created_at": rev.created_at.isoformat(),
            }
            for rev in sorted((d.revisions or []), key=lambda r: r.created_at)
        ],
        "created_at": d.created_at.isoformat(),
    }
