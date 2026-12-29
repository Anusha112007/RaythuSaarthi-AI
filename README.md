# RythuBid AI — 3-Way Intelligent Voice Auction Broker for Farmers

**One Farmer. One Call. Many Buyers.**
*The farmer speaks. The AI understands. Buyers compete. The farmer decides.*

RythuBid AI is a **voice-first** conversational agricultural auction broker built around a real-time Telugu & English AI agent, independent buyer voice bidding, deterministic net-earnings auction math, and a **real shared 3-way LiveKit WebRTC audio confirmation room**.

---

## Architecture

```
Farmer / Buyer Mic (or PSTN Phone via Exotel/Plivo)
        │
        ▼  [audio/webm or SIP audio]
Real STT Engine: Sarvam AI (saaras:v4)  ──fallback──►  Gemini Multimodal Audio (gemini-3.5-flash-lite)
        │
        ▼  [Multi-turn transcript + DB session memory]
Conversational LLM: Gemini (gemini-3.5-flash-lite)
        │  [REAL structured functionDeclarations — 16 backend tools]
        ▼
FastAPI Backend + Deterministic Python Auction Engine (Decimal math)
        ├── create_farmer_session      ├── update_crop_details
        ├── confirm_crop_listing       ├── find_matching_buyers
        ├── initiate_bidding           ├── submit_buyer_bid
        ├── calculate_net_earnings     ├── rank_bids
        ├── request_counter_offer      ├── get_auction_status
        ├── confirm_farmer_selection   ├── initiate_conference
        ├── confirm_buyer_agreement    ├── generate_deal_token
        ├── update_inspection_status   └── cancel_deal
        │
        ├── Real-time WebSocket Hub (/ws/dashboard, /ws/auctions/{id})
        ├── Real 3-Way Shared Audio Room (LiveKit WebRTC — Farmer + Buyer + AI Broker)
        └── SQLAlchemy DB (SQLite local dev / PostgreSQL Supabase production)
        │
        ▼
Real TTS Engine: Sarvam AI (bulbul:v3)  ──fallback──►  Gemini TTS (gemini-3.1-flash-tts-preview → WAV)
        │
        ▼  [Playable audio/wav → real Web Audio AnalyserNode driving Voice Orb]
User hears natural Telugu / English AI speech
```

---

## Startup Commands

### 1. Backend (FastAPI)
```powershell
cd backend
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
API & Swagger UI: `http://127.0.0.1:8000/docs`

### 2. Frontend (React + Vite + TypeScript + LiveKit Client)
```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```
App URL: `http://127.0.0.1:5173`

### 3. Optional LiveKit Python Worker (for phone/SIP & continuous agent rooms)
```powershell
cd voice-agent
.venv\Scripts\python.exe agent.py dev
```

---

## How to Test the Full Voice Broker End-to-End

1. **Open Farmer Voice Studio**: Go to `http://127.0.0.1:5173/voice` and click **Start Conversation**.
   - Grant microphone permission when prompted.
   - Listen to the audible Telugu greeting.
2. **Speak naturally in Telugu (tap the Orb to speak, tap again to send)**:
   - Turn 1: *"నా దగ్గర 20 క్వింటాళ్ల తేజ మిర్చి ఉంది"*
   - Turn 2: *"తెనాలి, గుంటూరు జిల్లా. ఎండబెట్టిన మంచి నాణ్యత."*
   - Turn 3: *"కిలోకి 160 రూపాయలు ఆశిస్తున్నాను"*
   - Try a **correction**: *"కాదు, 25 క్వింటాళ్లు కాదు, 20 క్వింటాళ్లు"*
   - Confirm when the AI reads back crop, kg weight, location, and expected price → watch real tool calls (`confirm_crop_listing`, `find_matching_buyers`, `initiate_bidding`) execute in the right panel!
3. **Open 3 Independent Buyer Voice Tabs**: From `http://127.0.0.1:5173/live` (or the auction card inside `/voice`), click **Open Buyer Voice** for 3 matched buyers in separate tabs and speak competing bids:
   - Buyer A: ₹162/kg, ₹2,000 transport → **₹3,22,000 net**
   - Buyer B: ₹170/kg, ₹12,000 transport → **₹3,28,000 net**
   - Buyer C: ₹158/kg, ₹0 transport → **₹3,16,000 net**
4. **Negotiate & Select**: Return to the Farmer Voice Studio, ask *"ఎవరి ధర ఎక్కువ?"* — Gemini calls `rank_bids` and speaks the real net earnings aloud. Confirm your selection (`confirm_farmer_selection` + `initiate_conference`).
5. **Join the Real 3-Way Shared Audio Room**: Click **Join 3-Way Conference Audio Room** (`/conference/:dealId`) as Farmer in one tab and Selected Buyer in another tab — both connect to the exact same LiveKit WebRTC room!
6. **Confirm & Download Conditional Deal Token PDF**: Both parties confirm agreement (acknowledging physical inspection conditionality) → downloadable QR-backed PDF receipt.

---

## API Key Configuration

Copy `.env.example` to `backend/.env` and `voice-agent/.env`. **Never commit secrets or place keys in `frontend/.env`.**

| Variable | Required? | Purpose | Current Status on This Machine |
|---|---|---|---|
| `GOOGLE_API_KEY` | **Mandatory** | Gemini tool-calling LLM (`gemini-3.5-flash-lite`) + audio STT/TTS fallback | **Live & working** (from `voice-agent/.env`) |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | **Mandatory for 3-way room** | Real shared WebRTC audio rooms | **Configured & issuing JWTs** |
| `SARVAM_API_KEY` | Optional (Recommended) | Dedicated Indic/Telugu `saaras:v4` STT & `bulbul:v3` TTS | Not set (using real Gemini audio STT/TTS fallback) |
| `DATABASE_URL` / `SUPABASE_URL` | Optional (Prod) | PostgreSQL / Supabase storage | Not set (local SQLite `rythusaarathi.db`) |
| `EXOTEL_*` / `PLIVO_*` | Optional (Prod telephony) | Real PSTN outbound/conference calls & SMS | Simulation mode only until approved credentials & DLT templates exist |
| `AGMARKNET_API_KEY` | Optional | Live mandi prices | Sample dataset (98 records) clearly labelled |

---

## Known Limitations & Honest Disclosures
- **PSTN telephone calling & SMS**: Real outbound Indian phone calls require approved Exotel/Plivo accounts, SIP trunking into LiveKit, and TRAI DLT registration for SMS. Without them, telephony events are honestly labelled `simulation`.
- **Market prices**: Display clearly labelled indicative sample data until `AGMARKNET_API_KEY` is added.
- **Quality verification**: Layered (`Farmer declared` → `Photo evidence` → `Inspection pending` → `Physically inspected` → `Accepted/Rejected`). AI never claims to certify moisture, mould, or pesticide residue from a photo.
- **Live microphone testing**: Automated headless QA verified UI, WebSockets, live Gemini tool calling, Telugu TTS WAV generation, and LiveKit JWT minting; physical room-mic speech capture requires human participation in Chrome/Edge at `http://127.0.0.1:5173/voice`.
