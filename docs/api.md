# RythuSaarathi API Reference

Base URL: `http://localhost:8000`
OpenAPI / Swagger UI: `http://localhost:8000/docs`

All protected routes require `Authorization: Bearer <jwt_token>`. Voice-agent tool routes accept `X-Voice-Service-Token: <VOICE_SERVICE_TOKEN>` (or an authenticated user token for browser demo).

## Authentication & Profile
- `POST /api/auth/register` — Register farmer, buyer, or coordinator account
- `POST /api/auth/login` — Authenticate via phone/email + password
- `GET /api/auth/me` — Current authenticated profile + role record
- `POST /api/auth/logout` — Audit logout event

## Farmers & Coordinators
- `GET /api/farmers` — List farmers (admin / coordinator scoped)
- `POST /api/farmers` — Coordinator-assisted farmer registration with consent record
- `GET /api/farmers/{id}` — Farmer profile details
- `PATCH /api/farmers/{id}` — Update language, village, district, pickup details

## Buyers & Verification
- `GET /api/buyers` — List buyers (admin sees all; public/farmer sees safe summary)
- `GET /api/buyers/me` — Buyer workspace profile, preferences, verification status
- `PATCH /api/buyers/me/preferences` — Update crop/variety/region/qty/call opt-in
- `POST /api/buyers/me/verification` — Submit business/GST/mandi license docs
- `POST /api/admin/buyers/{id}/verify` — Admin approve/reject buyer verification

## Crops, Listings & Uploads
- `GET /api/crops` — Supported crop categories & varieties
- `GET /api/lots` — List crop lots (role-filtered)
- `POST /api/lots` — Create lot (converts `kg`/`quintal`/`tonne` to `quantity_kg`)
- `GET /api/lots/{id}` — Lot details with images and farmer-declared quality
- `PATCH /api/lots/{id}` — Update draft/open lot
- `POST /api/lots/{id}/confirm` — Farmer confirms lot details & opens auction
- `POST /api/lots/{id}/images` — Upload validated JPEG/PNG/WebP crop image

## Auctions, Matching & Bidding
- `GET /api/auctions` — List auctions with filters & pagination
- `POST /api/auctions` — Create auction from confirmed lot
- `GET /api/auctions/{id}` — Auction state, participants, permitted bids, net rankings
- `POST /api/auctions/{id}/match` — Run deterministic buyer matcher & invite top N buyers
- `POST /api/auctions/{id}/advance` — Validated state transition (e.g., `COLLECTING_BIDS`, `COUNTER_BIDDING`)
- `POST /api/auctions/{id}/cancel` — Cancel auction with reason
- `POST /api/auctions/{id}/bids` — Submit verified buyer bid (idempotency supported)
- `PUT /api/auctions/{id}/bids/{bid_id}` — Revise buyer bid (records `bid_revisions`)
- `GET /api/auctions/{id}/rankings` — Net-price ranking (`gross`, `transport`, `other`, `net`, `payment_hours`, `reliability`)
- `POST /api/auctions/{id}/select` — Atomic farmer selection of winning bid (or reject all)

## Deals, Tokens, Inspections & Payments
- `GET /api/deals` — List role-scoped deals
- `GET /api/deals/{id}` — Deal summary, revisions, inspection, payment records
- `POST /api/deals/{id}/confirm` — Independent farmer or buyer confirmation (both required → `CONDITIONALLY_CONFIRMED`)
- `GET /api/deals/{id}/token` — Deal token JSON + QR data URL
- `GET /api/deals/{id}/token.pdf` — Downloadable printable conditional deal token PDF
- `GET /api/deals/verify/{token_code}` — Privacy-preserving token verification
- `POST /api/deals/{id}/inspection` — Record physical buyer/coordinator inspection
- `POST /api/deals/{id}/renegotiation/approve` — Dual approval if price/qty revised
- `POST /api/deals/{id}/pickup` — Schedule or update pickup status
- `POST /api/deals/{id}/payments` — Record payment confirmation with reference ID
- `POST /api/deals/{id}/ratings` — Post-deal rating & feedback

## Market Prices, Complaints & Admin
- `GET /api/market-prices` — Min/max/modal trends with source & sample disclosure
- `GET /api/complaints` / `POST /api/complaints` / `PATCH /api/complaints/{id}`
- `GET /api/notifications` / `POST /api/notifications/{id}/read`
- `GET /api/admin/analytics` — Real DB-derived KPIs & chart series
- `GET /api/admin/calls` — Voice calls, transcripts metadata & event log
- `GET /api/admin/audit-logs` — Security & financial audit log
- `GET /api/admin/export/{entity}.csv` — Authorized CSV export
- `POST /api/admin/demo/reset` — Reset development DB to clean seed (dev mode only)

## Voice Agent & Telephony
- `POST /api/voice/token` — Mint LiveKit room token (returns simulation flag if unconfigured)
- `POST /api/voice/demo/turn` — Structured browser demo turn (Gemini API or labelled simulation)
- `POST /api/voice/stt` — Sarvam AI Saaras STT proxy (or clear 503/simulation status)
- `POST /api/voice/tts` — Sarvam AI Bulbul TTS proxy
- `POST /api/voice/tools/create-lot` — Tool call: create & confirm farmer lot
- `POST /api/voice/tools/match-buyers` — Tool call: trigger deterministic buyer match
- `POST /api/voice/tools/submit-bid` — Tool call: persist verified buyer bid
- `POST /api/voice/tools/get-offers` — Tool call: fetch net-ranked offers for farmer
- `POST /api/voice/tools/select-offer` — Tool call: farmer selects/rejects offers
- `POST /api/voice/tools/confirm-deal` — Tool call: party confirms conditional deal terms
- `POST /api/telephony/webhook/{provider}` — Signature-verified, idempotent webhook handler
- `POST /api/telephony/simulate-call` — Admin/dev simulated outbound call lifecycle

## WebSockets
- `WS /ws/dashboard` — Broadcasts auction, bid, deal, call & notification events
- `WS /ws/auctions/{auction_id}` — Scoped live auction room updates
