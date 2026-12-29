-- RythuSaarathi — Initial PostgreSQL / Supabase Schema Migration
-- Includes all 28 core tables, constraints, foreign keys, and indexes.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. roles
CREATE TABLE IF NOT EXISTS roles (
    id SMALLSERIAL PRIMARY KEY,
    name VARCHAR(40) UNIQUE NOT NULL CHECK (name IN ('farmer', 'buyer', 'admin', 'fpo_coordinator')),
    description TEXT NOT NULL DEFAULT ''
);

-- 2. profiles (links to auth.users.id on Supabase or standalone UUID)
CREATE TABLE IF NOT EXISTS profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role_id SMALLINT NOT NULL REFERENCES roles(id),
    full_name VARCHAR(160) NOT NULL,
    phone VARCHAR(24) UNIQUE NOT NULL,
    email VARCHAR(200) UNIQUE,
    password_hash TEXT NOT NULL,
    preferred_language VARCHAR(10) NOT NULL DEFAULT 'te' CHECK (preferred_language IN ('te', 'en', 'hi', 'ta', 'kn')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_profiles_role ON profiles(role_id);
CREATE INDEX IF NOT EXISTS idx_profiles_phone ON profiles(phone);

-- 3. fpo_coordinators
CREATE TABLE IF NOT EXISTS fpo_coordinators (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id UUID UNIQUE NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    fpo_name VARCHAR(200) NOT NULL,
    registration_number VARCHAR(100),
    district VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL DEFAULT 'Andhra Pradesh',
    assigned_villages JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. farmers
CREATE TABLE IF NOT EXISTS farmers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id UUID UNIQUE NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    coordinator_id UUID REFERENCES fpo_coordinators(id) ON DELETE SET NULL,
    village VARCHAR(120) NOT NULL,
    mandal VARCHAR(120) DEFAULT '',
    district VARCHAR(100) NOT NULL DEFAULT 'Guntur',
    state VARCHAR(100) NOT NULL DEFAULT 'Andhra Pradesh',
    default_pickup_location TEXT DEFAULT '',
    land_area_acres NUMERIC(10, 2),
    upi_id_masked VARCHAR(120),
    consent_status BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_farmers_district ON farmers(district);

-- 5. buyers
CREATE TABLE IF NOT EXISTS buyers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id UUID UNIQUE NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    business_name VARCHAR(200) NOT NULL,
    business_type VARCHAR(80) NOT NULL DEFAULT 'Trader',
    gst_number VARCHAR(40),
    mandi_license VARCHAR(80),
    city VARCHAR(120) NOT NULL DEFAULT 'Guntur',
    district VARCHAR(100) NOT NULL DEFAULT 'Guntur',
    state VARCHAR(100) NOT NULL DEFAULT 'Andhra Pradesh',
    verification_status VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('pending', 'approved', 'rejected', 'suspended')),
    call_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
    is_available BOOLEAN NOT NULL DEFAULT TRUE,
    reliability_score NUMERIC(5, 2) NOT NULL DEFAULT 80.00 CHECK (reliability_score >= 0 AND reliability_score <= 100),
    completed_deals_count INTEGER NOT NULL DEFAULT 0,
    cancelled_deals_count INTEGER NOT NULL DEFAULT 0,
    on_time_payments_count INTEGER NOT NULL DEFAULT 0,
    late_payments_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_buyers_verified_optin ON buyers(verification_status, call_opt_in, is_available);
CREATE INDEX IF NOT EXISTS idx_buyers_district ON buyers(district);

-- 6. buyer_preferences
CREATE TABLE IF NOT EXISTS buyer_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    buyer_id UUID NOT NULL REFERENCES buyers(id) ON DELETE CASCADE,
    crop_name VARCHAR(100) NOT NULL,
    preferred_varieties JSONB NOT NULL DEFAULT '[]'::jsonb,
    preferred_districts JSONB NOT NULL DEFAULT '[]'::jsonb,
    min_qty_kg NUMERIC(12, 2) NOT NULL DEFAULT 100 CHECK (min_qty_kg >= 0),
    max_qty_kg NUMERIC(12, 2) NOT NULL DEFAULT 50000 CHECK (max_qty_kg >= min_qty_kg),
    preferred_payment_hours INTEGER NOT NULL DEFAULT 48,
    max_transport_radius_km INTEGER NOT NULL DEFAULT 150,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_buyer_prefs_buyer ON buyer_preferences(buyer_id);

-- 7. buyer_verifications
CREATE TABLE IF NOT EXISTS buyer_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    buyer_id UUID NOT NULL REFERENCES buyers(id) ON DELETE CASCADE,
    document_type VARCHAR(60) NOT NULL,
    document_number VARCHAR(120) NOT NULL,
    document_url TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewer_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    review_notes TEXT DEFAULT '',
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. crops
CREATE TABLE IF NOT EXISTS crops (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(60) UNIQUE NOT NULL,
    name_en VARCHAR(100) NOT NULL,
    name_te VARCHAR(120) NOT NULL,
    category VARCHAR(60) NOT NULL,
    default_unit VARCHAR(20) NOT NULL DEFAULT 'quintal',
    description TEXT DEFAULT '',
    image_url TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- 9. crop_varieties
CREATE TABLE IF NOT EXISTS crop_varieties (
    id SERIAL PRIMARY KEY,
    crop_id INTEGER NOT NULL REFERENCES crops(id) ON DELETE CASCADE,
    name_en VARCHAR(100) NOT NULL,
    name_te VARCHAR(120) NOT NULL,
    region_focus VARCHAR(100) DEFAULT 'Guntur',
    UNIQUE (crop_id, name_en)
);

-- 10. crop_lots
CREATE TABLE IF NOT EXISTS crop_lots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    farmer_id UUID NOT NULL REFERENCES farmers(id) ON DELETE CASCADE,
    coordinator_id UUID REFERENCES fpo_coordinators(id) ON DELETE SET NULL,
    crop_id INTEGER NOT NULL REFERENCES crops(id),
    variety_name VARCHAR(100) NOT NULL,
    input_quantity NUMERIC(12, 3) NOT NULL CHECK (input_quantity > 0),
    input_unit VARCHAR(20) NOT NULL CHECK (input_unit IN ('kg', 'quintal', 'tonne')),
    quantity_kg NUMERIC(12, 2) NOT NULL CHECK (quantity_kg > 0),
    village VARCHAR(120) NOT NULL,
    district VARCHAR(100) NOT NULL,
    pickup_location TEXT NOT NULL,
    harvest_date DATE,
    declared_quality VARCHAR(40) NOT NULL DEFAULT 'Standard',
    dryness_status VARCHAR(60) DEFAULT 'Sun-dried',
    visible_defects TEXT DEFAULT 'None reported',
    storage_conditions VARCHAR(120) DEFAULT 'Dry jute bags',
    declared_moisture_pct NUMERIC(5, 2),
    quality_notes TEXT DEFAULT '',
    expected_price_per_kg NUMERIC(12, 2) CHECK (expected_price_per_kg IS NULL OR expected_price_per_kg > 0),
    preferred_payment_timing VARCHAR(60) NOT NULL DEFAULT 'Within 48 hours',
    available_from DATE,
    available_until DATE,
    status VARCHAR(30) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed', 'in_auction', 'reserved', 'sold', 'cancelled')),
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_crop_lots_farmer ON crop_lots(farmer_id);
CREATE INDEX IF NOT EXISTS idx_crop_lots_status ON crop_lots(status);

-- 11. crop_images
CREATE TABLE IF NOT EXISTS crop_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lot_id UUID NOT NULL REFERENCES crop_lots(id) ON DELETE CASCADE,
    uploaded_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
    file_url TEXT NOT NULL,
    caption VARCHAR(200) DEFAULT '',
    source_role VARCHAR(30) NOT NULL DEFAULT 'farmer',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. market_prices
CREATE TABLE IF NOT EXISTS market_prices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    crop_name VARCHAR(100) NOT NULL,
    variety VARCHAR(100) NOT NULL,
    market_name VARCHAR(120) NOT NULL,
    district VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL DEFAULT 'Andhra Pradesh',
    min_price_per_kg NUMERIC(12, 2) NOT NULL,
    max_price_per_kg NUMERIC(12, 2) NOT NULL,
    modal_price_per_kg NUMERIC(12, 2) NOT NULL,
    observation_date DATE NOT NULL,
    data_source VARCHAR(120) NOT NULL,
    is_sample_data BOOLEAN NOT NULL DEFAULT TRUE,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_market_prices_lookup ON market_prices(crop_name, district, observation_date);

-- 13. auctions
CREATE TABLE IF NOT EXISTS auctions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auction_code VARCHAR(32) UNIQUE NOT NULL,
    lot_id UUID NOT NULL REFERENCES crop_lots(id) ON DELETE CASCADE,
    farmer_id UUID NOT NULL REFERENCES farmers(id) ON DELETE CASCADE,
    status VARCHAR(40) NOT NULL DEFAULT 'DRAFT' CHECK (status IN (
        'DRAFT', 'AWAITING_CONFIRMATION', 'OPEN', 'COLLECTING_BIDS',
        'COUNTER_BIDDING', 'AWAITING_FARMER_SELECTION', 'BUYER_SELECTED',
        'CLOSED', 'EXPIRED', 'CANCELLED', 'NO_VALID_BIDS'
    )),
    auction_round SMALLINT NOT NULL DEFAULT 1,
    max_buyers SMALLINT NOT NULL DEFAULT 3,
    allow_partial_lots BOOLEAN NOT NULL DEFAULT FALSE,
    selected_bid_id UUID,
    version INTEGER NOT NULL DEFAULT 1,
    deadline_at TIMESTAMPTZ NOT NULL,
    closed_at TIMESTAMPTZ,
    cancel_reason TEXT,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_auctions_status ON auctions(status);
CREATE INDEX IF NOT EXISTS idx_auctions_deadline ON auctions(deadline_at);

-- 14. auction_participants
CREATE TABLE IF NOT EXISTS auction_participants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auction_id UUID NOT NULL REFERENCES auctions(id) ON DELETE CASCADE,
    buyer_id UUID NOT NULL REFERENCES buyers(id) ON DELETE CASCADE,
    match_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    match_reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    invitation_status VARCHAR(30) NOT NULL DEFAULT 'invited' CHECK (invitation_status IN ('invited', 'contacted', 'accepted', 'declined', 'no_answer', 'bid_submitted')),
    call_status VARCHAR(30) NOT NULL DEFAULT 'pending',
    invited_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (auction_id, buyer_id)
);

-- 15. bids
CREATE TABLE IF NOT EXISTS bids (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auction_id UUID NOT NULL REFERENCES auctions(id) ON DELETE CASCADE,
    buyer_id UUID NOT NULL REFERENCES buyers(id) ON DELETE CASCADE,
    round_number SMALLINT NOT NULL DEFAULT 1,
    offered_price_per_kg NUMERIC(12, 2) NOT NULL CHECK (offered_price_per_kg > 0),
    quantity_kg NUMERIC(12, 2) NOT NULL CHECK (quantity_kg > 0),
    transport_responsibility VARCHAR(40) NOT NULL DEFAULT 'buyer',
    transport_deduction NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (transport_deduction >= 0),
    other_deductions NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (other_deductions >= 0),
    gross_amount NUMERIC(14, 2) NOT NULL,
    net_amount NUMERIC(14, 2) NOT NULL,
    payment_method VARCHAR(60) NOT NULL DEFAULT 'Bank Transfer / NEFT',
    payment_deadline_hours INTEGER NOT NULL DEFAULT 48 CHECK (payment_deadline_hours > 0),
    inspection_conditions TEXT NOT NULL DEFAULT 'Standard physical quality check at pickup',
    expires_at TIMESTAMPTZ NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revised', 'selected', 'rejected', 'expired', 'withdrawn')),
    source_channel VARCHAR(30) NOT NULL DEFAULT 'web',
    idempotency_key VARCHAR(120) UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_bids_auction_status ON bids(auction_id, status);

-- 16. bid_revisions
CREATE TABLE IF NOT EXISTS bid_revisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bid_id UUID NOT NULL REFERENCES bids(id) ON DELETE CASCADE,
    previous_price_per_kg NUMERIC(12, 2) NOT NULL,
    new_price_per_kg NUMERIC(12, 2) NOT NULL,
    previous_net_amount NUMERIC(14, 2) NOT NULL,
    new_net_amount NUMERIC(14, 2) NOT NULL,
    reason TEXT DEFAULT '',
    changed_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 17. voice_sessions
CREATE TABLE IF NOT EXISTS voice_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_code VARCHAR(40) UNIQUE NOT NULL,
    profile_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    agent_role VARCHAR(24) NOT NULL CHECK (agent_role IN ('farmer', 'buyer', 'deal')),
    language VARCHAR(10) NOT NULL DEFAULT 'te',
    channel VARCHAR(30) NOT NULL DEFAULT 'browser_demo',
    provider_mode VARCHAR(30) NOT NULL DEFAULT 'simulation',
    livekit_room VARCHAR(120),
    status VARCHAR(30) NOT NULL DEFAULT 'active',
    extracted_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    transcript JSONB NOT NULL DEFAULT '[]'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ
);

-- 18. calls
CREATE TABLE IF NOT EXISTS calls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider VARCHAR(30) NOT NULL DEFAULT 'simulation',
    provider_call_sid VARCHAR(120) UNIQUE,
    direction VARCHAR(20) NOT NULL CHECK (direction IN ('inbound', 'outbound', 'conference')),
    participant_profile_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    participant_role VARCHAR(24) NOT NULL,
    auction_id UUID REFERENCES auctions(id) ON DELETE SET NULL,
    deal_id UUID,
    voice_session_id UUID REFERENCES voice_sessions(id) ON DELETE SET NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'initiated',
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    is_simulated BOOLEAN NOT NULL DEFAULT TRUE,
    retry_count SMALLINT NOT NULL DEFAULT 0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. call_events (idempotent webhook log)
CREATE TABLE IF NOT EXISTS call_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    call_id UUID REFERENCES calls(id) ON DELETE CASCADE,
    provider VARCHAR(30) NOT NULL,
    event_id VARCHAR(160) UNIQUE NOT NULL,
    event_type VARCHAR(60) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 20. consent_records
CREATE TABLE IF NOT EXISTS consent_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    consent_type VARCHAR(60) NOT NULL,
    granted BOOLEAN NOT NULL,
    channel VARCHAR(40) NOT NULL DEFAULT 'web',
    recorded_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
    evidence_note TEXT DEFAULT '',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 21. deals
CREATE TABLE IF NOT EXISTS deals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_token_code VARCHAR(40) UNIQUE NOT NULL,
    auction_id UUID UNIQUE NOT NULL REFERENCES auctions(id),
    lot_id UUID NOT NULL REFERENCES crop_lots(id),
    bid_id UUID NOT NULL REFERENCES bids(id),
    farmer_id UUID NOT NULL REFERENCES farmers(id),
    buyer_id UUID NOT NULL REFERENCES buyers(id),
    status VARCHAR(40) NOT NULL DEFAULT 'AWAITING_CONFIRMATION' CHECK (status IN (
        'AWAITING_CONFIRMATION', 'CONDITIONALLY_CONFIRMED', 'INSPECTION_PENDING',
        'RENEGOTIATION_REQUIRED', 'PRODUCE_ACCEPTED', 'PICKUP_SCHEDULED',
        'PAYMENT_PENDING', 'PAYMENT_CONFIRMED', 'COMPLETED', 'DISPUTED', 'CANCELLED'
    )),
    agreed_quantity_kg NUMERIC(12, 2) NOT NULL CHECK (agreed_quantity_kg > 0),
    agreed_price_per_kg NUMERIC(12, 2) NOT NULL CHECK (agreed_price_per_kg > 0),
    gross_amount NUMERIC(14, 2) NOT NULL,
    transport_deduction NUMERIC(12, 2) NOT NULL DEFAULT 0,
    other_deductions NUMERIC(12, 2) NOT NULL DEFAULT 0,
    net_amount NUMERIC(14, 2) NOT NULL,
    payment_method VARCHAR(60) NOT NULL,
    payment_deadline_at TIMESTAMPTZ NOT NULL,
    pickup_location TEXT NOT NULL,
    pickup_scheduled_at TIMESTAMPTZ,
    inspection_conditions TEXT NOT NULL,
    farmer_confirmed_at TIMESTAMPTZ,
    buyer_confirmed_at TIMESTAMPTZ,
    renegotiation_farmer_approved BOOLEAN NOT NULL DEFAULT FALSE,
    renegotiation_buyer_approved BOOLEAN NOT NULL DEFAULT FALSE,
    proposed_revised_price NUMERIC(12, 2),
    proposed_revised_qty NUMERIC(12, 2),
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_deals_status ON deals(status);

-- 22. deal_revisions
CREATE TABLE IF NOT EXISTS deal_revisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_id UUID NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    previous_status VARCHAR(40),
    new_status VARCHAR(40) NOT NULL,
    previous_terms JSONB NOT NULL DEFAULT '{}'::jsonb,
    new_terms JSONB NOT NULL DEFAULT '{}'::jsonb,
    note TEXT DEFAULT '',
    changed_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 23. inspections
CREATE TABLE IF NOT EXISTS inspections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_id UUID NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    inspector_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    result VARCHAR(30) NOT NULL CHECK (result IN ('accepted', 'renegotiate', 'rejected')),
    measured_moisture_pct NUMERIC(5, 2),
    dryness_rating VARCHAR(40),
    visible_defects TEXT DEFAULT '',
    storage_verified VARCHAR(80),
    revised_quantity_kg NUMERIC(12, 2),
    revised_price_per_kg NUMERIC(12, 2),
    lab_report_url TEXT,
    evidence_images JSONB NOT NULL DEFAULT '[]'::jsonb,
    notes TEXT DEFAULT '',
    inspected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 24. payment_records
CREATE TABLE IF NOT EXISTS payment_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_id UUID NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    recorded_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
    amount NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    payment_method VARCHAR(60) NOT NULL,
    reference_id VARCHAR(120),
    status VARCHAR(30) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'delayed', 'disputed')),
    evidence_note TEXT DEFAULT '',
    paid_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 25. notifications
CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    category VARCHAR(40) NOT NULL DEFAULT 'general',
    related_entity_type VARCHAR(40),
    related_entity_id VARCHAR(80),
    channel VARCHAR(24) NOT NULL DEFAULT 'in_app',
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_notifications_profile_read ON notifications(profile_id, is_read);

-- 26. complaints
CREATE TABLE IF NOT EXISTS complaints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reporter_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    deal_id UUID REFERENCES deals(id) ON DELETE SET NULL,
    category VARCHAR(60) NOT NULL,
    subject VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'investigating', 'resolved', 'closed')),
    resolution_notes TEXT DEFAULT '',
    assigned_admin_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 27. ratings
CREATE TABLE IF NOT EXISTS ratings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    deal_id UUID NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    rater_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    ratee_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    score SMALLINT NOT NULL CHECK (score >= 1 AND score <= 5),
    comment TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (deal_id, rater_id)
);

-- 28. audit_logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    actor_role VARCHAR(40),
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(60) NOT NULL,
    entity_id VARCHAR(80),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON audit_logs(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);
