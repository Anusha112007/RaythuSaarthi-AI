export type UserRole = 'farmer' | 'buyer' | 'admin' | 'fpo_coordinator';

export interface UserProfile {
  id: string;
  full_name: string;
  phone: string;
  email?: string | null;
  role: UserRole;
  preferred_language: 'te' | 'en' | string;
  is_active: boolean;
  is_demo: boolean;
  farmer?: {
    id: string;
    village: string;
    mandal: string;
    district: string;
    state: string;
    default_pickup_location: string;
    land_area_acres?: number | null;
    consent_status: boolean;
  };
  buyer?: BuyerRecord;
  coordinator?: {
    id: string;
    fpo_name: string;
    district: string;
    assigned_villages: string[];
  };
}

export interface BuyerPreference {
  id?: string;
  crop_name: string;
  preferred_varieties: string[];
  preferred_districts: string[];
  min_qty_kg: number;
  max_qty_kg: number;
  preferred_payment_hours: number;
}

export interface BuyerRecord {
  id: string;
  profile_id: string;
  business_name: string;
  business_type: string;
  city: string;
  district: string;
  state: string;
  verification_status: 'pending' | 'approved' | 'rejected' | 'suspended';
  call_opt_in: boolean;
  is_available: boolean;
  reliability_score: number;
  completed_deals_count: number;
  cancelled_deals_count: number;
  on_time_payments_count: number;
  late_payments_count: number;
  gst_number?: string | null;
  mandi_license?: string | null;
  phone?: string | null;
  phone_masked?: string;
  email?: string | null;
  preferences: BuyerPreference[];
  verifications?: Array<{
    id: string;
    document_type: string;
    document_number: string;
    status: string;
    review_notes: string;
    reviewed_at?: string | null;
  }>;
}

export interface CropInfo {
  id: number;
  slug: string;
  name_en: string;
  name_te: string;
  category: string;
  default_unit: string;
  description: string;
  image_url?: string | null;
  varieties: Array<{ id: number; name_en: string; name_te: string }>;
}

export interface CropLot {
  id: string;
  farmer_id: string;
  farmer_name: string;
  crop_slug: string;
  crop_name_en: string;
  crop_name_te: string;
  crop_image_url?: string | null;
  variety_name: string;
  input_quantity: number;
  input_unit: 'kg' | 'quintal' | 'tonne';
  quantity_kg: number;
  village: string;
  district: string;
  pickup_location: string;
  harvest_date?: string | null;
  declared_quality: string;
  quality_disclaimer: string;
  dryness_status: string;
  visible_defects: string;
  storage_conditions: string;
  declared_moisture_pct?: number | null;
  quality_notes: string;
  expected_price_per_kg?: number | null;
  preferred_payment_timing: string;
  status: string;
  is_demo: boolean;
  images: Array<{ id: string; file_url: string; caption: string; source_role: string }>;
  created_at?: string;
}

export interface BidRanking {
  rank: number;
  bid_id: string;
  auction_id: string;
  buyer_id: string;
  buyer_name: string;
  buyer_city: string;
  buyer_reliability_score: number;
  buyer_completed_deals: number;
  round_number: number;
  offered_price_per_kg: number;
  quantity_kg: number;
  transport_responsibility: string;
  transport_deduction: number;
  other_deductions: number;
  gross_amount: number;
  net_amount: number;
  payment_method: string;
  payment_deadline_hours: number;
  inspection_conditions: string;
  expires_at: string;
  status: string;
  source_channel: string;
  created_at: string;
}

export interface Auction {
  id: string;
  auction_code: string;
  lot_id: string;
  farmer_id: string;
  lot: CropLot;
  status: string;
  auction_round: number;
  max_buyers: number;
  selected_bid_id?: string | null;
  deadline_at: string;
  closed_at?: string | null;
  cancel_reason?: string | null;
  participants_count: number;
  active_bids_count: number;
  is_demo: boolean;
  participants: Array<{
    id: string;
    buyer_id: string;
    buyer_name: string;
    city: string;
    reliability_score: number;
    match_score: number;
    match_reasons: string[];
    invitation_status: string;
    call_status: string;
  }>;
  rankings?: BidRanking[];
  created_at: string;
}

export interface Deal {
  id: string;
  deal_token_code: string;
  auction_id: string;
  lot_id: string;
  bid_id: string;
  status: string;
  farmer_name: string;
  farmer_location: string;
  buyer_name: string;
  buyer_location: string;
  buyer_reliability_score: number;
  crop_name_en: string;
  variety_name: string;
  agreed_quantity_kg: number;
  agreed_price_per_kg: number;
  gross_amount: number;
  transport_deduction: number;
  other_deductions: number;
  net_amount: number;
  payment_method: string;
  payment_deadline_at: string;
  pickup_location: string;
  pickup_scheduled_at?: string | null;
  inspection_conditions: string;
  farmer_confirmed_at?: string | null;
  buyer_confirmed_at?: string | null;
  renegotiation_farmer_approved: boolean;
  renegotiation_buyer_approved: boolean;
  proposed_revised_price?: number | null;
  proposed_revised_qty?: number | null;
  is_demo: boolean;
  inspections: Array<{
    id: string;
    result: string;
    measured_moisture_pct?: number | null;
    dryness_rating: string;
    visible_defects: string;
    notes: string;
    inspected_at: string;
  }>;
  payments: Array<{
    id: string;
    amount: number;
    payment_method: string;
    reference_id?: string | null;
    status: string;
    paid_at?: string | null;
  }>;
  revisions: Array<{
    id: string;
    previous_status?: string | null;
    new_status: string;
    note: string;
    created_at: string;
  }>;
  created_at: string;
}
