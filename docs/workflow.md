# RythuSaarathi Workflows & State Machines

## Auction State Machine

Valid states:
- `DRAFT`
- `AWAITING_CONFIRMATION`
- `OPEN`
- `COLLECTING_BIDS`
- `COUNTER_BIDDING`
- `AWAITING_FARMER_SELECTION`
- `BUYER_SELECTED`
- `CLOSED`
- `EXPIRED`
- `CANCELLED`
- `NO_VALID_BIDS`

Allowed transitions:
- `DRAFT` → `AWAITING_CONFIRMATION`, `CANCELLED`
- `AWAITING_CONFIRMATION` → `OPEN`, `CANCELLED`
- `OPEN` → `COLLECTING_BIDS`, `NO_VALID_BIDS`, `EXPIRED`, `CANCELLED`
- `COLLECTING_BIDS` → `COUNTER_BIDDING`, `AWAITING_FARMER_SELECTION`, `NO_VALID_BIDS`, `EXPIRED`, `CANCELLED`
- `COUNTER_BIDDING` → `AWAITING_FARMER_SELECTION`, `NO_VALID_BIDS`, `EXPIRED`, `CANCELLED`
- `AWAITING_FARMER_SELECTION` → `BUYER_SELECTED`, `NO_VALID_BIDS`, `EXPIRED`, `CANCELLED`
- `BUYER_SELECTED` → `CLOSED`, `CANCELLED`

## Deal State Machine

Valid states:
- `AWAITING_CONFIRMATION`
- `CONDITIONALLY_CONFIRMED`
- `INSPECTION_PENDING`
- `RENEGOTIATION_REQUIRED`
- `PRODUCE_ACCEPTED`
- `PICKUP_SCHEDULED`
- `PAYMENT_PENDING`
- `PAYMENT_CONFIRMED`
- `COMPLETED`
- `DISPUTED`
- `CANCELLED`

Allowed transitions:
- `AWAITING_CONFIRMATION` → `CONDITIONALLY_CONFIRMED`, `CANCELLED`
- `CONDITIONALLY_CONFIRMED` → `INSPECTION_PENDING`, `DISPUTED`, `CANCELLED`
- `INSPECTION_PENDING` → `PRODUCE_ACCEPTED`, `RENEGOTIATION_REQUIRED`, `DISPUTED`, `CANCELLED`
- `RENEGOTIATION_REQUIRED` → `PRODUCE_ACCEPTED`, `INSPECTION_PENDING`, `DISPUTED`, `CANCELLED`
- `PRODUCE_ACCEPTED` → `PICKUP_SCHEDULED`, `PAYMENT_PENDING`, `DISPUTED`, `CANCELLED`
- `PICKUP_SCHEDULED` → `PAYMENT_PENDING`, `DISPUTED`, `CANCELLED`
- `PAYMENT_PENDING` → `PAYMENT_CONFIRMED`, `DISPUTED`
- `PAYMENT_CONFIRMED` → `COMPLETED`, `DISPUTED`

## Buyer Matching Criteria

Deterministic score (max 100):
- Crop & variety match: +30 (mandatory crop match; +10 bonus for exact variety)
- District / region match: +25 (same district) or +12 (same state)
- Quantity compatibility: +15 (lot `quantity_kg` within buyer `min_qty_kg..max_qty_kg`)
- Reliability score: up to +20 (weighted from completed deals, on-time payments, cancellation rate)
- Recent availability / opt-in: +10 (mandatory `verification_status == 'approved'` and `call_opt_in == true`)

By default the top **3** eligible buyers are contacted per auction (configurable via `AUCTION_MAX_BUYERS`).
