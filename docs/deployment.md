# RythuSaarathi Deployment Guide

## Local Development (Zero External Credentials Required)

### 1. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```
On first startup, the backend initializes `rythusaarathi.db` (SQLite) and seeds clearly labelled demo data (5 farmers, 10 buyers, 6 crop categories, Guntur Teja chilli auction with 3 competing bids, deals, inspections, and market prices).

### 2. Frontend (React + Vite + TypeScript)
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```
Open `http://localhost:5173`.

### 3. Voice Agent Worker (Optional — requires LiveKit + Gemini + Sarvam keys)
```bash
cd voice-agent
# Activate existing venv
.venv\Scripts\Activate.ps1
python agent.py dev
```

## Production Architecture

1. **Database**: Provision Supabase PostgreSQL. Run `database/migrations/001_initial_schema.sql`, `database/migrations/002_rls_policies.sql`, and optionally `database/seed/001_demo_seed.sql`.
2. **Backend & Worker**: Deploy `backend/` container via Docker Compose, Render, Railway, or Fly.io with `DATABASE_URL=postgresql+psycopg://...`, `REDIS_URL=redis://...`, and strong `JWT_SECRET_KEY`.
3. **Frontend**: Deploy `frontend/` to Vercel with `VITE_API_URL` and `VITE_WS_URL` pointing at the HTTPS/WSS backend.
4. **Voice Agent**: Run `voice-agent/agent.py start` as a continuously running worker process on Fly.io, Railway, or LiveKit Cloud.
5. **Telephony & SMS**: Configure Exotel or Plivo webhook URLs to `https://<api>/api/telephony/webhook/exotel` (or `/plivo`) with matching webhook signing secrets. Ensure Indian TRAI DLT compliance and participant consent before enabling outbound calls.

## Docker Compose
```bash
docker compose up --build
```
Services started: `postgres`, `redis`, `backend`, `frontend`, and optional `voice-agent` profile (`--profile voice`).
