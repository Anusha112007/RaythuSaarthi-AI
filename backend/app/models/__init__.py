"""SQLAlchemy 2.0 models for all 28 RythuSaarathi tables.
Compatible with both SQLite (local dev) and PostgreSQL (Supabase production).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.domain import utc_now


def _uuid() -> str:
    return str(uuid.uuid4())


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="te")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    role: Mapped[Role] = relationship("Role", lazy="joined")
    farmer: Mapped["Farmer | None"] = relationship("Farmer", back_populates="profile", foreign_keys="Farmer.profile_id", uselist=False)
    buyer: Mapped["Buyer | None"] = relationship("Buyer", back_populates="profile", foreign_keys="Buyer.profile_id", uselist=False)
    coordinator: Mapped["FPOCoordinator | None"] = relationship("FPOCoordinator", back_populates="profile", uselist=False)


class FPOCoordinator(Base):
    __tablename__ = "fpo_coordinators"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), unique=True, nullable=False)
    fpo_name: Mapped[str] = mapped_column(String(200), nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    district: Mapped[str] = mapped_column(String(100), default="Guntur")
    state: Mapped[str] = mapped_column(String(100), default="Andhra Pradesh")
    assigned_villages: Mapped[list] = mapped_column(JSON, default=list)
    verification_permission: Mapped[bool] = mapped_column(Boolean, default=True)
    member_mgmt_permission: Mapped[bool] = mapped_column(Boolean, default=True)
    inventory_permission: Mapped[bool] = mapped_column(Boolean, default=True)
    negotiation_permission: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    profile: Mapped[Profile] = relationship("Profile", back_populates="coordinator", lazy="joined")


class Farmer(Base):
    __tablename__ = "farmers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), unique=True, nullable=False)
    coordinator_id: Mapped[str | None] = mapped_column(ForeignKey("fpo_coordinators.id", ondelete="SET NULL"), nullable=True)
    village: Mapped[str] = mapped_column(String(120), nullable=False)
    mandal: Mapped[str] = mapped_column(String(120), default="")
    district: Mapped[str] = mapped_column(String(100), default="Guntur", index=True)
    state: Mapped[str] = mapped_column(String(100), default="Andhra Pradesh")
    default_pickup_location: Mapped[str] = mapped_column(Text, default="")
    land_area_acres: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    farmer_category: Mapped[str] = mapped_column(String(40), default="owner_cultivator")  # owner_cultivator|tenant_farmer|sharecropper|other
    crops_cultivated: Mapped[list] = mapped_column(JSON, default=list)
    verification_status: Mapped[str] = mapped_column(String(40), default="NOT_SUBMITTED", index=True)
    verified_by_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str] = mapped_column(Text, default="")
    upi_id_masked: Mapped[str | None] = mapped_column(String(120), nullable=True)
    consent_status: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    profile: Mapped[Profile] = relationship("Profile", back_populates="farmer", foreign_keys=[profile_id], lazy="joined")


class Buyer(Base):
    __tablename__ = "buyers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), unique=True, nullable=False)
    business_name: Mapped[str] = mapped_column(String(200), nullable=False)
    legal_business_name: Mapped[str] = mapped_column(String(200), default="")
    business_type: Mapped[str] = mapped_column(String(80), default="Trader")
    business_category: Mapped[str] = mapped_column(String(60), default="gst_registered_commercial")
    business_address: Mapped[str] = mapped_column(Text, default="")
    gst_number: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    mandi_license: Mapped[str | None] = mapped_column(String(80), nullable=True)
    city: Mapped[str] = mapped_column(String(120), default="Guntur")
    district: Mapped[str] = mapped_column(String(100), default="Guntur", index=True)
    state: Mapped[str] = mapped_column(String(100), default="Andhra Pradesh")
    verification_status: Mapped[str] = mapped_column(String(40), default="NOT_SUBMITTED", index=True)
    verified_by_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str] = mapped_column(Text, default="")
    call_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    profile_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    procurement_area: Mapped[str] = mapped_column(String(200), default="")
    quality_requirement: Mapped[str] = mapped_column(String(200), default="Standard physical quality check")
    transport_preference: Mapped[str] = mapped_column(String(80), default="buyer_pickup")
    payment_preference: Mapped[str] = mapped_column(String(80), default="Bank Transfer / NEFT")
    reliability_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("80.00"))
    completed_deals_count: Mapped[int] = mapped_column(Integer, default=0)
    cancelled_deals_count: Mapped[int] = mapped_column(Integer, default=0)
    on_time_payments_count: Mapped[int] = mapped_column(Integer, default=0)
    late_payments_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    profile: Mapped[Profile] = relationship("Profile", back_populates="buyer", foreign_keys=[profile_id], lazy="joined")
    preferences: Mapped[list["BuyerPreference"]] = relationship("BuyerPreference", back_populates="buyer", cascade="all, delete-orphan", lazy="selectin")
    verifications: Mapped[list["BuyerVerification"]] = relationship("BuyerVerification", back_populates="buyer", cascade="all, delete-orphan", lazy="selectin")


class BuyerPreference(Base):
    __tablename__ = "buyer_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    crop_slug: Mapped[str] = mapped_column(String(60), default="")
    crop_subtype: Mapped[str] = mapped_column(String(40), default="any")  # any | dried_red | fresh_green
    preferred_varieties: Mapped[list] = mapped_column(JSON, default=list)
    preferred_districts: Mapped[list] = mapped_column(JSON, default=list)
    required_qty_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    min_qty_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("100.00"))
    max_qty_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("50000.00"))
    remaining_capacity_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    min_price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    max_price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    quality_requirement: Mapped[str] = mapped_column(String(200), default="")
    transport_preference: Mapped[str] = mapped_column(String(80), default="")
    preferred_payment_hours: Mapped[int] = mapped_column(Integer, default=48)
    max_transport_radius_km: Mapped[int] = mapped_column(Integer, default=150)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    buyer: Mapped[Buyer] = relationship("Buyer", back_populates="preferences")


class BuyerVerification(Base):
    __tablename__ = "buyer_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)
    document_number: Mapped[str] = mapped_column(String(120), nullable=False)
    document_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending")
    reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    review_notes: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    buyer: Mapped[Buyer] = relationship("Buyer", back_populates="verifications")


class Crop(Base):
    __tablename__ = "crops"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(100), nullable=False)
    name_te: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    default_unit: Mapped[str] = mapped_column(String(20), default="quintal")
    description: Mapped[str] = mapped_column(Text, default="")
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    varieties: Mapped[list["CropVariety"]] = relationship("CropVariety", back_populates="crop", lazy="selectin")


class CropVariety(Base):
    __tablename__ = "crop_varieties"
    __table_args__ = (UniqueConstraint("crop_id", "name_en", name="uq_crop_variety"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    crop_id: Mapped[int] = mapped_column(ForeignKey("crops.id", ondelete="CASCADE"), nullable=False)
    name_en: Mapped[str] = mapped_column(String(100), nullable=False)
    name_te: Mapped[str] = mapped_column(String(120), nullable=False)
    region_focus: Mapped[str] = mapped_column(String(100), default="Guntur")

    crop: Mapped[Crop] = relationship("Crop", back_populates="varieties")


class CropLot(Base):
    __tablename__ = "crop_lots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    coordinator_id: Mapped[str | None] = mapped_column(ForeignKey("fpo_coordinators.id", ondelete="SET NULL"), nullable=True)
    crop_id: Mapped[int] = mapped_column(ForeignKey("crops.id"), nullable=False)
    variety_name: Mapped[str] = mapped_column(String(100), nullable=False)
    input_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    input_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    village: Mapped[str] = mapped_column(String(120), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    pickup_location: Mapped[str] = mapped_column(Text, nullable=False)
    harvest_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    declared_quality: Mapped[str] = mapped_column(String(40), default="Standard")
    dryness_status: Mapped[str] = mapped_column(String(60), default="Sun-dried")
    visible_defects: Mapped[str] = mapped_column(Text, default="None reported")
    storage_conditions: Mapped[str] = mapped_column(String(120), default="Dry jute bags")
    declared_moisture_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    quality_notes: Mapped[str] = mapped_column(Text, default="")
    expected_price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    crop_subtype: Mapped[str] = mapped_column(String(40), default="any")
    allow_partial: Mapped[bool] = mapped_column(Boolean, default=False)
    transport_preference: Mapped[str] = mapped_column(String(80), default="buyer_pickup")
    preferred_payment_timing: Mapped[str] = mapped_column(String(60), default="Within 48 hours")
    available_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    available_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    crop: Mapped[Crop] = relationship("Crop", lazy="joined")
    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    images: Mapped[list["CropImage"]] = relationship("CropImage", back_populates="lot", cascade="all, delete-orphan", lazy="selectin")


class CropImage(Base):
    __tablename__ = "crop_images"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    lot_id: Mapped[str] = mapped_column(ForeignKey("crop_lots.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    file_url: Mapped[str] = mapped_column(Text, nullable=False)
    caption: Mapped[str] = mapped_column(String(200), default="")
    source_role: Mapped[str] = mapped_column(String(30), default="farmer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    lot: Mapped[CropLot] = relationship("CropLot", back_populates="images")


class MarketPrice(Base):
    __tablename__ = "market_prices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    variety: Mapped[str] = mapped_column(String(100), nullable=False)
    market_name: Mapped[str] = mapped_column(String(120), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), default="Andhra Pradesh")
    min_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    max_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    modal_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    observation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    data_source: Mapped[str] = mapped_column(String(120), nullable=False)
    is_sample_data: Mapped[bool] = mapped_column(Boolean, default=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Auction(Base):
    __tablename__ = "auctions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    auction_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    lot_id: Mapped[str] = mapped_column(ForeignKey("crop_lots.id", ondelete="CASCADE"), nullable=False, index=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_type: Mapped[str] = mapped_column(String(20), default="FARMER")  # FARMER | FPO
    fpo_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(40), default="DRAFT", index=True)
    auction_round: Mapped[int] = mapped_column(Integer, default=1)
    max_buyers: Mapped[int] = mapped_column(Integer, default=3)
    allow_partial_lots: Mapped[bool] = mapped_column(Boolean, default=False)
    selected_bid_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    lot: Mapped[CropLot] = relationship("CropLot", lazy="joined")
    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    participants: Mapped[list["AuctionParticipant"]] = relationship("AuctionParticipant", back_populates="auction", cascade="all, delete-orphan", lazy="selectin")
    bids: Mapped[list["Bid"]] = relationship("Bid", back_populates="auction", cascade="all, delete-orphan", lazy="selectin")


class AuctionParticipant(Base):
    __tablename__ = "auction_participants"
    __table_args__ = (UniqueConstraint("auction_id", "buyer_id", name="uq_auction_buyer"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    auction_id: Mapped[str] = mapped_column(ForeignKey("auctions.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    match_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"))
    match_reasons: Mapped[list] = mapped_column(JSON, default=list)
    invitation_status: Mapped[str] = mapped_column(String(30), default="invited")
    call_status: Mapped[str] = mapped_column(String(30), default="pending")
    invited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    auction: Mapped[Auction] = relationship("Auction", back_populates="participants")
    buyer: Mapped[Buyer] = relationship("Buyer", lazy="joined")


class Bid(Base):
    __tablename__ = "bids"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    auction_id: Mapped[str] = mapped_column(ForeignKey("auctions.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    round_number: Mapped[int] = mapped_column(Integer, default=1)
    offered_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    transport_responsibility: Mapped[str] = mapped_column(String(40), default="buyer")
    transport_deduction: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    other_deductions: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(60), default="Bank Transfer / NEFT")
    payment_deadline_hours: Mapped[int] = mapped_column(Integer, default=48)
    inspection_conditions: Mapped[str] = mapped_column(Text, default="Standard physical quality check at pickup")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", index=True)
    source_channel: Mapped[str] = mapped_column(String(30), default="web")
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    auction: Mapped[Auction] = relationship("Auction", back_populates="bids")
    buyer: Mapped[Buyer] = relationship("Buyer", lazy="joined")
    revisions: Mapped[list["BidRevision"]] = relationship("BidRevision", back_populates="bid", cascade="all, delete-orphan", lazy="selectin")


class BidRevision(Base):
    __tablename__ = "bid_revisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    bid_id: Mapped[str] = mapped_column(ForeignKey("bids.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    new_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    previous_net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    new_net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    changed_by: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    bid: Mapped[Bid] = relationship("Bid", back_populates="revisions")


class VoiceSession(Base):
    __tablename__ = "voice_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    profile_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    farmer_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    buyer_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    fpo_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    active_auction_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    agent_role: Mapped[str] = mapped_column(String(24), default="farmer")
    language: Mapped[str] = mapped_column(String(10), default="te")
    channel: Mapped[str] = mapped_column(String(30), default="browser_demo")
    provider_mode: Mapped[str] = mapped_column(String(30), default="simulation")
    livekit_room: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="active")
    workflow_stage: Mapped[str] = mapped_column(String(40), default="COLLECTING_CROP_DETAILS")
    conversation_summary: Mapped[str] = mapped_column(Text, default="")
    extracted_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    transcript: Mapped[list] = mapped_column(JSON, default=list)
    unread_events: Mapped[list] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CallRecord(Base):
    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    provider: Mapped[str] = mapped_column(String(30), default="simulation")
    provider_call_sid: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    direction: Mapped[str] = mapped_column(String(20), default="outbound")
    participant_profile_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    participant_role: Mapped[str] = mapped_column(String(24), default="buyer")
    auction_id: Mapped[str | None] = mapped_column(ForeignKey("auctions.id", ondelete="SET NULL"), nullable=True)
    deal_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    voice_session_id: Mapped[str | None] = mapped_column(ForeignKey("voice_sessions.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="initiated")
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    events: Mapped[list["CallEvent"]] = relationship("CallEvent", back_populates="call", cascade="all, delete-orphan", lazy="selectin")


class CallEvent(Base):
    __tablename__ = "call_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    call_id: Mapped[str | None] = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    event_id: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    call: Mapped[CallRecord | None] = relationship("CallRecord", back_populates="events")


class ConsentRecord(Base):
    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    consent_type: Mapped[str] = mapped_column(String(60), nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    channel: Mapped[str] = mapped_column(String(40), default="web")
    recorded_by: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    evidence_note: Mapped[str] = mapped_column(Text, default="")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Deal(Base):
    __tablename__ = "deals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    deal_token_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    auction_id: Mapped[str] = mapped_column(ForeignKey("auctions.id"), unique=True, nullable=False)
    lot_id: Mapped[str] = mapped_column(ForeignKey("crop_lots.id"), nullable=False)
    bid_id: Mapped[str] = mapped_column(ForeignKey("bids.id"), nullable=False)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"), nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), default="AWAITING_CONFIRMATION", index=True)
    agreed_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    agreed_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    transport_deduction: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    other_deductions: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(60), nullable=False)
    payment_deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pickup_location: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    inspection_conditions: Mapped[str] = mapped_column(Text, nullable=False)
    farmer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    buyer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    renegotiation_farmer_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    renegotiation_buyer_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    proposed_revised_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    proposed_revised_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    lot: Mapped[CropLot] = relationship("CropLot", lazy="joined")
    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    buyer: Mapped[Buyer] = relationship("Buyer", lazy="joined")
    revisions: Mapped[list["DealRevision"]] = relationship("DealRevision", back_populates="deal", cascade="all, delete-orphan", lazy="selectin")
    inspections: Mapped[list["Inspection"]] = relationship("Inspection", back_populates="deal", cascade="all, delete-orphan", lazy="selectin")
    payments: Mapped[list["PaymentRecord"]] = relationship("PaymentRecord", back_populates="deal", cascade="all, delete-orphan", lazy="selectin")


class DealRevision(Base):
    __tablename__ = "deal_revisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_terms: Mapped[dict] = mapped_column(JSON, default=dict)
    new_terms: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[str] = mapped_column(Text, default="")
    changed_by: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    deal: Mapped[Deal] = relationship("Deal", back_populates="revisions")


class Inspection(Base):
    __tablename__ = "inspections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True)
    inspector_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    result: Mapped[str] = mapped_column(String(30), nullable=False)
    measured_moisture_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    dryness_rating: Mapped[str | None] = mapped_column(String(40), nullable=True)
    visible_defects: Mapped[str] = mapped_column(Text, default="")
    storage_verified: Mapped[str | None] = mapped_column(String(80), nullable=True)
    revised_quantity_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    revised_price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    lab_report_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_images: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    inspected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    deal: Mapped[Deal] = relationship("Deal", back_populates="inspections")


class PaymentRecord(Base):
    __tablename__ = "payment_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True)
    recorded_by: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(60), nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending")
    evidence_note: Mapped[str] = mapped_column(Text, default="")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    deal: Mapped[Deal] = relationship("Deal", back_populates="payments")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="general")
    related_entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    related_entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    channel: Mapped[str] = mapped_column(String(24), default="in_app")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reporter_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    deal_id: Mapped[str | None] = mapped_column(ForeignKey("deals.id", ondelete="SET NULL"), nullable=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="open")
    resolution_notes: Mapped[str] = mapped_column(Text, default="")
    assigned_admin_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (UniqueConstraint("deal_id", "rater_id", name="uq_rating_deal_rater"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True)
    rater_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    ratee_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class CallRequest(Base):
    __tablename__ = "call_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    auction_id: Mapped[str | None] = mapped_column(ForeignKey("auctions.id", ondelete="SET NULL"), nullable=True, index=True)
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("crop_lots.id", ondelete="SET NULL"), nullable=True)
    bid_id: Mapped[str | None] = mapped_column(ForeignKey("bids.id", ondelete="SET NULL"), nullable=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_type: Mapped[str] = mapped_column(String(20), default="FARMER")  # FARMER | FPO
    fpo_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    initiated_by_role: Mapped[str] = mapped_column(String(20), nullable=False)  # farmer | fpo | buyer
    initiated_by_profile_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)  # pending|accepted|rejected|postponed|cancelled
    note: Mapped[str] = mapped_column(Text, default="")
    response_note: Mapped[str] = mapped_column(Text, default="")
    conference_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    buyer: Mapped[Buyer] = relationship("Buyer", lazy="joined")
    auction: Mapped[Auction | None] = relationship("Auction", lazy="joined")
    lot: Mapped[CropLot | None] = relationship("CropLot", lazy="joined")
    bid: Mapped[Bid | None] = relationship("Bid", lazy="joined")


class ConferenceRoom(Base):
    __tablename__ = "conference_rooms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conference_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    livekit_room: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    call_request_id: Mapped[str | None] = mapped_column(ForeignKey("call_requests.id", ondelete="SET NULL"), unique=True, nullable=True)
    auction_id: Mapped[str | None] = mapped_column(ForeignKey("auctions.id", ondelete="SET NULL"), nullable=True, index=True)
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("crop_lots.id", ondelete="SET NULL"), nullable=True)
    selected_bid_id: Mapped[str | None] = mapped_column(ForeignKey("bids.id", ondelete="SET NULL"), nullable=True)
    deal_id: Mapped[str | None] = mapped_column(ForeignKey("deals.id", ondelete="SET NULL"), nullable=True, index=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_type: Mapped[str] = mapped_column(String(20), default="FARMER")  # FARMER | FPO
    fpo_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    conference_mode: Mapped[str] = mapped_column(String(24), default="single_laptop_demo")  # real | single_laptop_demo
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)  # pending|active|awaiting_confirmation|confirmed|ended|cancelled
    proposed_terms: Mapped[dict] = mapped_column(JSON, default=dict)
    agreed_terms: Mapped[dict] = mapped_column(JSON, default=dict)
    farmer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    buyer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    farmer_joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    buyer_joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_joined: Mapped[bool] = mapped_column(Boolean, default=True)
    language: Mapped[str] = mapped_column(String(10), default="te")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    buyer: Mapped[Buyer] = relationship("Buyer", lazy="joined")
    auction: Mapped[Auction | None] = relationship("Auction", lazy="joined")
    lot: Mapped[CropLot | None] = relationship("CropLot", lazy="joined")
    selected_bid: Mapped[Bid | None] = relationship("Bid", lazy="joined")
    deal: Mapped[Deal | None] = relationship("Deal", lazy="joined")
    messages: Mapped[list["ConferenceMessage"]] = relationship(
        "ConferenceMessage",
        back_populates="conference",
        cascade="all, delete-orphan",
        order_by="ConferenceMessage.created_at.asc()",
        lazy="selectin",
    )


class ConferenceMessage(Base):
    __tablename__ = "conference_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conference_id: Mapped[str] = mapped_column(ForeignKey("conference_rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    participant_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    speaker_role: Mapped[str] = mapped_column(String(24), nullable=False)  # farmer | buyer | ai_broker | system
    speaker_name: Mapped[str] = mapped_column(String(160), default="")
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    client_message_id: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    input_source: Mapped[str] = mapped_column(String(24), default="demo_mic")  # mic_real | demo_mic | text_fallback | ai | system
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)

    conference: Mapped[ConferenceRoom] = relationship("ConferenceRoom", back_populates="messages")


class Proposal(Base):
    __tablename__ = "proposals"
    __table_args__ = (UniqueConstraint("lot_id", "buyer_id", name="uq_proposal_lot_buyer"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    proposal_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("crop_lots.id", ondelete="CASCADE"), nullable=False, index=True)
    auction_id: Mapped[str | None] = mapped_column(ForeignKey("auctions.id", ondelete="SET NULL"), nullable=True, index=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_type: Mapped[str] = mapped_column(String(20), default="FARMER")  # FARMER | FPO
    fpo_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    contributing_farmers_count: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="sent", index=True)  # sent|viewed|bid_submitted|declined|accepted
    message: Mapped[str] = mapped_column(Text, default="")
    match_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"))
    match_reasons: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lot: Mapped[CropLot] = relationship("CropLot", lazy="joined")
    auction: Mapped[Auction | None] = relationship("Auction", lazy="joined")
    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    buyer: Mapped[Buyer] = relationship("Buyer", lazy="joined")


class CollectivePool(Base):
    """FPO collective selling pool aggregating multiple farmers' matching lots into one bulk lot."""

    __tablename__ = "collective_pools"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    pool_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    coordinator_id: Mapped[str] = mapped_column(ForeignKey("fpo_coordinators.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    variety_name: Mapped[str] = mapped_column(String(100), default="")
    total_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    bulk_lot_id: Mapped[str] = mapped_column(ForeignKey("crop_lots.id", ondelete="CASCADE"), unique=True, nullable=False)
    expected_price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)  # active|in_auction|deal_confirmed|completed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    coordinator: Mapped[FPOCoordinator] = relationship("FPOCoordinator", lazy="joined")
    bulk_lot: Mapped[CropLot] = relationship("CropLot", lazy="joined")
    members: Mapped[list["CollectivePoolMember"]] = relationship(
        "CollectivePoolMember",
        back_populates="pool",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class CollectivePoolMember(Base):
    __tablename__ = "collective_pool_members"
    __table_args__ = (UniqueConstraint("pool_id", "source_lot_id", name="uq_pool_source_lot"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    pool_id: Mapped[str] = mapped_column(ForeignKey("collective_pools.id", ondelete="CASCADE"), nullable=False, index=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    source_lot_id: Mapped[str] = mapped_column(ForeignKey("crop_lots.id", ondelete="CASCADE"), nullable=False)
    contributed_qty_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    share_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)

    pool: Mapped[CollectivePool] = relationship("CollectivePool", back_populates="members")
    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    source_lot: Mapped[CropLot] = relationship("CropLot", lazy="joined")


class FPOMembership(Base):
    """Explicit Farmer -> FPO membership request & approval relationship."""

    __tablename__ = "fpo_memberships"
    __table_args__ = (UniqueConstraint("farmer_id", "fpo_id", name="uq_farmer_fpo_membership"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    fpo_id: Mapped[str] = mapped_column(ForeignKey("fpo_coordinators.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)  # pending|approved|rejected|suspended
    authorisation_note: Mapped[str] = mapped_column(Text, default="")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    fpo: Mapped[FPOCoordinator] = relationship("FPOCoordinator", lazy="joined")


class CropContribution(Base):
    """Farmer-authorised crop inventory contribution to an FPO for collective marketing."""

    __tablename__ = "crop_contributions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    contribution_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    fpo_id: Mapped[str] = mapped_column(ForeignKey("fpo_coordinators.id", ondelete="CASCADE"), nullable=False, index=True)
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("crop_lots.id", ondelete="SET NULL"), nullable=True)
    crop_slug: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False)
    crop_subtype: Mapped[str] = mapped_column(String(40), default="any")
    variety_name: Mapped[str] = mapped_column(String(100), default="")
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    authorised_qty_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reserved_qty_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    sold_qty_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    min_price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    quality_grade: Mapped[str] = mapped_column(String(60), default="Standard")
    harvest_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    storage_location: Mapped[str] = mapped_column(String(200), default="")
    authorisation_status: Mapped[str] = mapped_column(String(24), default="authorised")  # pending|authorised|revoked
    status: Mapped[str] = mapped_column(String(24), default="available", index=True)  # available|pooled|reserved|sold
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    fpo: Mapped[FPOCoordinator] = relationship("FPOCoordinator", lazy="joined")
    lot: Mapped[CropLot | None] = relationship("CropLot", lazy="joined")


# ---------------- Trust & Verification System Models ----------------
class FPOOfficer(Base):
    """Explicitly authorised officer permissions linked to one specific FPO."""

    __tablename__ = "fpo_officers"
    __table_args__ = (UniqueConstraint("fpo_id", "profile_id", name="uq_fpo_officer_profile"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    fpo_id: Mapped[str] = mapped_column(ForeignKey("fpo_coordinators.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    can_manage_members: Mapped[bool] = mapped_column(Boolean, default=True)
    can_verify_farmers: Mapped[bool] = mapped_column(Boolean, default=True)
    can_manage_inventory: Mapped[bool] = mapped_column(Boolean, default=True)
    can_negotiate: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    fpo: Mapped[FPOCoordinator] = relationship("FPOCoordinator", lazy="joined")
    profile: Mapped[Profile] = relationship("Profile", lazy="joined")


class FarmerVerificationRequest(Base):
    __tablename__ = "farmer_verification_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    applicant_profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_fpo_id: Mapped[str | None] = mapped_column(ForeignKey("fpo_coordinators.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="PENDING_VERIFICATION", index=True)
    farmer_category: Mapped[str] = mapped_column(String(40), default="owner_cultivator")
    crops_cultivated: Mapped[list] = mapped_column(JSON, default=list)
    cultivated_area_acres: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    farming_location: Mapped[str] = mapped_column(Text, default="")
    documents_reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    farming_activity_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    fpo_membership_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    local_verification_findings: Mapped[str] = mapped_column(Text, default="")
    field_verification_performed: Mapped[bool] = mapped_column(Boolean, default=False)
    field_verification_findings: Mapped[str] = mapped_column(Text, default="")
    decision_reason: Mapped[str] = mapped_column(Text, default="")
    review_notes: Mapped[str] = mapped_column(Text, default="")
    verification_method: Mapped[str] = mapped_column(String(60), default="fpo_officer_manual")
    is_demo_application: Mapped[bool] = mapped_column(Boolean, default=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    farmer: Mapped[Farmer] = relationship("Farmer", lazy="joined")
    assigned_fpo: Mapped[FPOCoordinator | None] = relationship("FPOCoordinator", lazy="joined")


class BuyerVerificationRequest(Base):
    __tablename__ = "buyer_verification_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(ForeignKey("buyers.id", ondelete="CASCADE"), nullable=False, index=True)
    applicant_profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="PENDING_VERIFICATION", index=True)
    business_category: Mapped[str] = mapped_column(String(60), default="gst_registered_commercial")
    legal_business_name: Mapped[str] = mapped_column(String(200), default="")
    business_address: Mapped[str] = mapped_column(Text, default="")
    gstin: Mapped[str] = mapped_column(String(40), default="", index=True)
    gstin_format_valid: Mapped[bool] = mapped_column(Boolean, default=False)
    gstin_checksum_valid: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_gstin_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    certificate_reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    official_gst_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    official_gst_status: Mapped[str] = mapped_column(String(60), default="NOT_CHECKED")
    official_gst_legal_name: Mapped[str] = mapped_column(String(200), default="")
    official_gst_method: Mapped[str] = mapped_column(String(80), default="")
    official_gst_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    business_name_match: Mapped[bool] = mapped_column(Boolean, default=False)
    decision_reason: Mapped[str] = mapped_column(Text, default="")
    review_notes: Mapped[str] = mapped_column(Text, default="")
    verification_method: Mapped[str] = mapped_column(String(60), default="admin_manual_gst_review")
    is_demo_application: Mapped[bool] = mapped_column(Boolean, default=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    buyer: Mapped[Buyer] = relationship("Buyer", lazy="joined")


class VerificationDocument(Base):
    """Private verification document stored outside public /uploads."""

    __tablename__ = "verification_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # farmer | buyer
    verification_request_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    owner_profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(200), default="")
    content_type: Mapped[str] = mapped_column(String(80), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    is_demo_document: Mapped[bool] = mapped_column(Boolean, default=False)
    review_status: Mapped[str] = mapped_column(String(30), default="pending")  # pending | reviewed | rejected
    review_note: Mapped[str] = mapped_column(Text, default="")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class VerificationReview(Base):
    """Immutable decision & review history trail."""

    __tablename__ = "verification_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # farmer | buyer
    verification_request_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    reviewer_profile_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    previous_status: Mapped[str] = mapped_column(String(40), default="")
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    verification_method: Mapped[str] = mapped_column(String(60), default="manual")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
