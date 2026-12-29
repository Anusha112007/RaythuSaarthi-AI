-- RythuSaarathi — Supabase Row-Level Security (RLS) Policies
-- Apply after 001_initial_schema.sql on Supabase PostgreSQL.

ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE farmers ENABLE ROW LEVEL SECURITY;
ALTER TABLE buyers ENABLE ROW LEVEL SECURITY;
ALTER TABLE buyer_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE buyer_verifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE crop_lots ENABLE ROW LEVEL SECURITY;
ALTER TABLE auctions ENABLE ROW LEVEL SECURITY;
ALTER TABLE bids ENABLE ROW LEVEL SECURITY;
ALTER TABLE deals ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE complaints ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Helper: check current user's role
CREATE OR REPLACE FUNCTION public.current_app_role()
RETURNS TEXT AS $$
  SELECT r.name
  FROM profiles p
  JOIN roles r ON r.id = p.role_id
  WHERE p.id = auth.uid()
  LIMIT 1;
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- Profiles: users read/update own profile; admins read all
CREATE POLICY "profiles_self_or_admin" ON profiles
  FOR SELECT USING (id = auth.uid() OR public.current_app_role() = 'admin');
CREATE POLICY "profiles_self_update" ON profiles
  FOR UPDATE USING (id = auth.uid());

-- Crop lots: farmers see own, coordinators see assigned, verified buyers see open/confirmed, admins see all
CREATE POLICY "lots_select_scoped" ON crop_lots
  FOR SELECT USING (
    public.current_app_role() = 'admin'
    OR farmer_id IN (SELECT id FROM farmers WHERE profile_id = auth.uid())
    OR coordinator_id IN (SELECT id FROM fpo_coordinators WHERE profile_id = auth.uid())
    OR (
      status IN ('confirmed', 'in_auction')
      AND EXISTS (
        SELECT 1 FROM buyers b
        WHERE b.profile_id = auth.uid() AND b.verification_status = 'approved'
      )
    )
  );

-- Bids: strict isolation — buyers ONLY see their own bids; farmers see bids on their own auctions; admins see all
CREATE POLICY "bids_select_isolated" ON bids
  FOR SELECT USING (
    public.current_app_role() = 'admin'
    OR buyer_id IN (SELECT id FROM buyers WHERE profile_id = auth.uid())
    OR auction_id IN (
      SELECT a.id FROM auctions a
      JOIN farmers f ON f.id = a.farmer_id
      WHERE f.profile_id = auth.uid()
    )
  );

-- Deals: only participating farmer, buyer, or admin
CREATE POLICY "deals_select_parties" ON deals
  FOR SELECT USING (
    public.current_app_role() = 'admin'
    OR farmer_id IN (SELECT id FROM farmers WHERE profile_id = auth.uid())
    OR buyer_id IN (SELECT id FROM buyers WHERE profile_id = auth.uid())
  );

-- Notifications: strictly owner
CREATE POLICY "notifications_owner" ON notifications
  FOR ALL USING (profile_id = auth.uid());

-- Complaints: reporter or admin
CREATE POLICY "complaints_select_owner_or_admin" ON complaints
  FOR SELECT USING (reporter_id = auth.uid() OR public.current_app_role() = 'admin');

-- Audit logs: admin only
CREATE POLICY "audit_admin_only" ON audit_logs
  FOR SELECT USING (public.current_app_role() = 'admin');
