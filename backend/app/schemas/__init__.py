"""Pydantic v2 schemas for RythuSaarathi API requests and responses."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


# --- Auth ---
class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=8, max_length=20)
    email: str | None = Field(default=None, max_length=200)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["farmer", "buyer", "fpo_coordinator"] = "farmer"
    preferred_language: Literal["te", "en", "hi", "ta", "kn"] = "te"
    # Optional role-specific fields
    village: str = "Tenali"
    mandal: str = ""
    district: str = "Guntur"
    state: str = "Andhra Pradesh"
    business_name: str | None = None
    legal_business_name: str | None = None
    business_type: str = "Trader"
    business_category: Literal["gst_registered_commercial", "processor", "exporter", "other"] = "gst_registered_commercial"
    business_address: str | None = None
    gst_number: str | None = None
    fpo_name: str | None = None
    coordinator_id: str | None = None
    verification_fpo_id: str | None = None
    farmer_category: Literal["owner_cultivator", "tenant_farmer", "sharecropper", "other"] = "owner_cultivator"
    crops_cultivated: list[str] | None = None
    land_area_acres: Decimal | None = Field(default=None, gt=0)
    farming_location: str | None = None
    is_demo_application: bool = False
    consent_granted: bool = True
    # Optional buyer purchasing profile collected at registration time
    preferred_crop: str | None = None
    preferred_crop_subtype: str | None = None
    preferred_varieties: list[str] | None = None
    required_quantity: Decimal | None = Field(default=None, gt=0)
    required_quantity_unit: Literal["kg", "quintal", "tonne"] = "kg"
    max_price_per_kg: Decimal | None = Field(default=None, gt=0)
    procurement_area: str | None = None
    quality_requirement: str | None = None
    transport_preference: str | None = None
    payment_preference: str | None = None
    is_available: bool = True
    call_opt_in: bool = True


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=4, max_length=200, description="Phone number or email")
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


# --- Farmers ---
class FarmerCreateByCoordinator(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=8, max_length=20)
    preferred_language: Literal["te", "en", "hi", "ta", "kn"] = "te"
    village: str = Field(min_length=2, max_length=120)
    mandal: str = ""
    district: str = "Guntur"
    state: str = "Andhra Pradesh"
    default_pickup_location: str = ""
    land_area_acres: Decimal | None = Field(default=None, gt=0)
    consent_granted: bool = True
    consent_note: str = "Verbal consent recorded by FPO coordinator"


class FarmerUpdate(BaseModel):
    preferred_language: Literal["te", "en", "hi", "ta", "kn"] | None = None
    village: str | None = None
    mandal: str | None = None
    district: str | None = None
    default_pickup_location: str | None = None
    land_area_acres: Decimal | None = None


# --- Buyers ---
class BuyerPreferenceInput(BaseModel):
    crop_name: str = Field(min_length=2, max_length=100)
    preferred_varieties: list[str] = Field(default_factory=list)
    preferred_districts: list[str] = Field(default_factory=list)
    min_qty_kg: Decimal = Field(default=Decimal("100"), ge=0)
    max_qty_kg: Decimal = Field(default=Decimal("50000"), gt=0)
    preferred_payment_hours: int = Field(default=48, gt=0, le=720)
    max_transport_radius_km: int = Field(default=150, gt=0, le=2000)

    @field_validator("max_qty_kg")
    @classmethod
    def check_bounds(cls, v: Decimal, info):
        mn = info.data.get("min_qty_kg")
        if mn is not None and v < mn:
            raise ValueError("max_qty_kg must be >= min_qty_kg")
        return v


class BuyerSettingsUpdate(BaseModel):
    call_opt_in: bool | None = None
    is_available: bool | None = None
    city: str | None = None
    district: str | None = None
    gst_number: str | None = None
    mandi_license: str | None = None
    preferences: list[BuyerPreferenceInput] | None = None


class BuyerVerificationSubmit(BaseModel):
    document_type: str = Field(min_length=2, max_length=60)
    document_number: str = Field(min_length=3, max_length=120)
    document_url: str | None = None


class BuyerVerificationReview(BaseModel):
    status: Literal["approved", "rejected"]
    review_notes: str = ""


# --- Crop Lots ---
class CropLotCreate(BaseModel):
    farmer_id: str | None = None  # optional for coordinator/admin
    crop_slug: str = "chilli"
    variety_name: str = Field(min_length=1, max_length=100)
    input_quantity: Decimal = Field(gt=0)
    input_unit: Literal["kg", "quintal", "tonne"] = "quintal"
    village: str = Field(min_length=2, max_length=120)
    district: str = Field(min_length=2, max_length=100)
    pickup_location: str = Field(min_length=3, max_length=500)
    harvest_date: date | None = None
    declared_quality: str = "Grade A"
    dryness_status: str = "Sun-dried"
    visible_defects: str = "None reported"
    storage_conditions: str = "Dry jute bags"
    declared_moisture_pct: Decimal | None = Field(default=None, ge=0, le=100)
    quality_notes: str = ""
    expected_price_per_kg: Decimal | None = Field(default=None, gt=0)
    preferred_payment_timing: str = "Within 48 hours"
    available_from: date | None = None
    available_until: date | None = None


class CropLotUpdate(BaseModel):
    variety_name: str | None = None
    input_quantity: Decimal | None = Field(default=None, gt=0)
    input_unit: Literal["kg", "quintal", "tonne"] | None = None
    village: str | None = None
    district: str | None = None
    pickup_location: str | None = None
    declared_quality: str | None = None
    dryness_status: str | None = None
    visible_defects: str | None = None
    storage_conditions: str | None = None
    declared_moisture_pct: Decimal | None = Field(default=None, ge=0, le=100)
    quality_notes: str | None = None
    expected_price_per_kg: Decimal | None = Field(default=None, gt=0)
    preferred_payment_timing: str | None = None


# --- Auctions & Bids ---
class AuctionCreate(BaseModel):
    lot_id: str
    duration_hours: int = Field(default=24, ge=1, le=168)
    max_buyers: int = Field(default=3, ge=1, le=20)
    auto_match: bool = True


class AuctionAdvance(BaseModel):
    target_status: str
    reason: str = ""


class AuctionCancel(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class BidCreate(BaseModel):
    offered_price_per_kg: Decimal = Field(gt=0)
    quantity_kg: Decimal | None = Field(default=None, gt=0)
    transport_responsibility: Literal["buyer", "farmer", "shared"] = "buyer"
    transport_deduction: Decimal = Field(default=Decimal("0"), ge=0)
    other_deductions: Decimal = Field(default=Decimal("0"), ge=0)
    payment_method: str = Field(default="Bank Transfer / NEFT", min_length=2, max_length=60)
    payment_deadline_hours: int = Field(default=48, ge=1, le=720)
    offer_expiry_hours: int = Field(default=12, ge=1, le=168)
    inspection_conditions: str = "Standard physical quality check at pickup"
    source_channel: str = "web"
    idempotency_key: str | None = None


class BidUpdate(BaseModel):
    offered_price_per_kg: Decimal = Field(gt=0)
    transport_deduction: Decimal = Field(default=Decimal("0"), ge=0)
    other_deductions: Decimal = Field(default=Decimal("0"), ge=0)
    payment_method: str | None = None
    payment_deadline_hours: int | None = Field(default=None, ge=1, le=720)
    inspection_conditions: str | None = None
    reason: str = "Revised competitive offer"


class FarmerSelectBid(BaseModel):
    bid_id: str | None = None
    reject_all: bool = False
    reason: str = ""


# --- Deals, Inspection, Payment, Rating ---
class DealConfirmRequest(BaseModel):
    party: Literal["farmer", "buyer"] | None = None  # inferred from auth user if omitted
    acknowledged_inspection_condition: bool = True
    confirmation_note: str = ""


class InspectionCreate(BaseModel):
    result: Literal["accepted", "renegotiate", "rejected"]
    measured_moisture_pct: Decimal | None = Field(default=None, ge=0, le=100)
    dryness_rating: str = "Good"
    visible_defects: str = "None"
    storage_verified: str = "Dry jute bags"
    revised_quantity_kg: Decimal | None = Field(default=None, gt=0)
    revised_price_per_kg: Decimal | None = Field(default=None, gt=0)
    notes: str = ""


class RenegotiationApproval(BaseModel):
    approve: bool = True
    note: str = ""


class PickupScheduleRequest(BaseModel):
    pickup_scheduled_at: datetime
    pickup_location: str | None = None
    note: str = ""


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    payment_method: str = "Bank Transfer / NEFT"
    reference_id: str | None = None
    status: Literal["pending", "confirmed", "delayed", "disputed"] = "confirmed"
    evidence_note: str = ""


class RatingCreate(BaseModel):
    score: int = Field(ge=1, le=5)
    comment: str = ""


class ComplaintCreate(BaseModel):
    deal_id: str | None = None
    category: str = Field(min_length=2, max_length=60)
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=2000)


class ComplaintUpdate(BaseModel):
    status: Literal["open", "investigating", "resolved", "closed"]
    resolution_notes: str = ""


# --- Voice & Telephony ---
class VoiceTokenRequest(BaseModel):
    agent_role: Literal["farmer", "buyer", "deal"] = "farmer"
    language: Literal["te", "en"] = "te"
    auction_id: str | None = None
    deal_id: str | None = None


class VoiceDemoTurnRequest(BaseModel):
    session_id: str | None = None
    agent_role: Literal["farmer", "buyer", "deal"] = "farmer"
    language: Literal["te", "en"] = "te"
    message: str = Field(min_length=1, max_length=2000)
    context: dict[str, Any] = Field(default_factory=dict)


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language_code: str = "te-IN"


class SimulateCallRequest(BaseModel):
    auction_id: str | None = None
    deal_id: str | None = None
    participant_role: Literal["farmer", "buyer", "conference"] = "buyer"
    participant_profile_id: str | None = None
    notes: str = "Simulated outbound voice session"
