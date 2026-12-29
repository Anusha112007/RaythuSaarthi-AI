# RythuSaarathi Architecture

**RythuSaarathi** (`రైతుసారథి`) — *One call. Multiple buyers. Better opportunities.*

## 1. High-Level System Architecture

```
Farmer / Buyer Phone Call (or Browser Voice Demo)
        │
        ▼
Exotel / Plivo Telephony Gateway (or SimulationTelephonyAdapter)
        │  [SIP / Bidirectional Audio Stream / Signed Webhooks]
        ▼
LiveKit Voice Agent Session (`voice-agent/`)
        ├── FarmerAgent (Telugu intake, confirmation, bid comparison)
        ├── BuyerAgent (Verified buyer outreach, offer & counter-bid)
        └── DealAgent (3-way confirmation, inspection disclosure)
        │
        ├── STT: Sarvam AI (`saaras:v4`, `te-IN` / `en-IN`)
        ├── LLM: Gemini API (structured tool calling, strict safety rules)
        └── TTS: Sarvam AI (`bulbul:v3` / `bulbul:v4-flash`, `te-IN` / `en-IN`)
        │
        ▼ [HTTPS + Service Token]
FastAPI Backend (`backend/`)
        ├── Auth & RBAC Middleware (JWT / Supabase Auth compatible)
        ├── Crop Lot & Weight Conversion Service (Decimal kg normalization)
        ├── Buyer Matching Engine (deterministic multi-factor scoring)
        ├── Auction Engine (Decimal net-price ranking, concurrency-safe selection)
        ├── State Machines (Auction & Deal strict transition guards)
        ├── Deal Token Generator (QR code + PDF + audit revisions)
        ├── Quality Verification & Payment Tracking Service
        ├── Market Price Intelligence (Agmarknet/eNAM adapter + labelled sample data)
        ├── Telephony & SMS Adapter Layer (Exotel / Plivo / Simulation)
        └── WebSocket Hub (`/ws/dashboard`, `/ws/auctions/{id}`)
        │
        ├── Primary Database: PostgreSQL (Supabase) / SQLite (zero-config local dev)
        ├── Background Jobs: Redis + Worker Queue (optional async dispatch / retries)
        └── Object Storage: Supabase Storage / local validated uploads directory
        │
        ▼ [REST API + WebSockets]
React + Vite + TypeScript Frontend (`frontend/`)
        ├── Public Landing, Market Prices, Browser Voice Demo, Deal Token Verify
        ├── Farmer Dashboard (`en` / `te`, large touch targets, TTS helper)
        ├── Buyer Dashboard (eligible lots, full-lot bidding, inspections, payments)
        ├── FPO / Field Coordinator Dashboard (assisted registration, photos)
        └── Admin Analytics & Live Auction Control Room
```

## 2. Deal Confirmation Flow

```
Farmer selects winning bid (atomic DB transaction)
        │
        ▼
Deal created in `AWAITING_CONFIRMATION`
        │
        ▼
3-way conference call (or explicitly labelled separate confirmation fallback)
        ├── Farmer confirms price, qty, transport, deductions, pickup & payment terms
        └── Buyer confirms same terms + acknowledges inspection conditionality
        │
        ▼
Deal transitions to `CONDITIONALLY_CONFIRMED`
        ├── Unique Deal Token (`RS-YYYY-XXXXXX`) + QR code + PDF generated
        └── SMS confirmation dispatched (or logged in simulation mode)
        │
        ▼
Physical Quality Inspection (`INSPECTION_PENDING`)
        ├── Accepted → `PRODUCE_ACCEPTED` → `PICKUP_SCHEDULED` → `PAYMENT_PENDING` → `PAYMENT_CONFIRMED` → `COMPLETED`
        └── Price/Qty variance → `RENEGOTIATION_REQUIRED` (dual re-approval required)
```

## 3. Financial Integrity Rules

- All currency calculations use Python `Decimal` rounded to 2 decimal places (`ROUND_HALF_UP`).
- Weight normalization converts `kg` (`×1`), `quintal` (`×100`), and `tonne` (`×1000`) on the backend.
- Net Amount = `(Offered Price/kg × Quantity kg) − Farmer-paid Transport − Other Agreed Deductions`.
- Payment timing and buyer reliability score are displayed separately from net earnings.
- Farmers always retain final selection control — the AI never auto-accepts a bid or auto-completes a payment.

## 4. Security & Privacy Boundaries

- **Zero frontend secrets**: Gemini, Sarvam, LiveKit API secrets, telephony tokens, and DB credentials live strictly on backend/voice-agent `.env`.
- **Server-side RBAC**: Every endpoint validates role and ownership (`farmer`, `buyer`, `admin`, `fpo_coordinator`).
- **Confidential bid isolation**: Competing buyers never see another buyer's identity, phone number, or bid breakdown unless explicitly disclosed after selection.
- **Honest simulation labeling**: Without live telephony/AI credentials, adapters return `mode: "simulation"` and UI displays clear simulation badges.
- **PostgreSQL RLS**: Row-Level Security policies are defined in `database/migrations/002_rls_policies.sql` for Supabase deployment.

## 5. Known Provider Considerations

- **Live telephony (Exotel / Plivo)**: Requires approved Indian telecom numbers, DLT registration for SMS templates, and SIP/WebSocket media-stream enablement on the provider account.
- **Agmarknet / eNAM**: Live market feeds require an authorized API key (e.g., data.gov.in resource key). Local mode serves clearly labelled sample data with timestamps.
- **Payments**: Implemented as verified payment-status tracking with reference IDs and evidence notes rather than holding funds directly.
- **AI Quality Analysis**: Crop photos are stored for human/coordinator/buyer inspection. The system never claims AI can certify moisture percentage, pesticide residue, or internal grade.
