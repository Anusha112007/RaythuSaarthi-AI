-- RythuSaarathi — Reference SQL Seed (Roles & Crops)
-- Full rich demo dataset (5 farmers, 10 buyers, auctions, bids, deals, market prices)
-- is seeded automatically via `backend/app/seed.py` with proper PBKDF2 password hashes.

INSERT INTO roles (name, description) VALUES
  ('farmer', 'Agricultural producer selling crops via phone call or dashboard'),
  ('buyer', 'Verified agricultural trader/processor placing competitive bids'),
  ('admin', 'Platform administrator monitoring auctions, verifications, and disputes'),
  ('fpo_coordinator', 'FPO or field coordinator assisting farmers with consent')
ON CONFLICT (name) DO NOTHING;

INSERT INTO crops (slug, name_en, name_te, category, default_unit, description, image_url) VALUES
  ('chilli', 'Red Chilli', 'మిర్చి', 'Spices', 'quintal', 'Guntur dry red chillies including Teja, Byadgi, and 334 varieties', '/images/guntur-chilli.jpg'),
  ('turmeric', 'Turmeric', 'పసుపు', 'Spices', 'quintal', 'High-curcumin dried turmeric fingers and bulbs', '/images/market-inspection.jpg'),
  ('cotton', 'Cotton', 'పత్తి', 'Fiber', 'quintal', 'Long-staple raw cotton bales', '/images/hero-farmer.jpg'),
  ('paddy', 'Paddy', 'వరి', 'Grains', 'quintal', 'BPT-5204 and Sona Masoori paddy', '/images/hero-farmer.jpg'),
  ('maize', 'Maize', 'మొక్కజొన్న', 'Grains', 'quintal', 'Dried yellow feed and food-grade maize', '/images/market-inspection.jpg'),
  ('black-gram', 'Black Gram', 'మినుములు', 'Pulses', 'quintal', 'Cleaned black gram (Urad) pulses', '/images/guntur-chilli.jpg')
ON CONFLICT (slug) DO NOTHING;
