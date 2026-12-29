"""Domain utilities: weight conversion, Decimal money math, state machines, reliability scoring."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException, status


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_decimal(val: int | float | str | Decimal | None, places: str = "0.01") -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal(places), rounding=ROUND_HALF_UP)


UNIT_TO_KG: dict[str, Decimal] = {
    "kg": Decimal("1"),
    "kilogram": Decimal("1"),
    "kilograms": Decimal("1"),
    "quintal": Decimal("100"),
    "quintals": Decimal("100"),
    "tonne": Decimal("1000"),
    "ton": Decimal("1000"),
    "tonnes": Decimal("1000"),
}


def convert_to_kg(quantity: float | int | str | Decimal, unit: str) -> Decimal:
    key = (unit or "").strip().lower()
    if key not in UNIT_TO_KG:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported unit '{unit}'. Use kg, quintal, or tonne.",
        )
    qty = Decimal(str(quantity))
    if qty <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Quantity must be greater than zero.")
    return (qty * UNIT_TO_KG[key]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_bid_totals(
    price_per_kg: float | int | str | Decimal,
    quantity_kg: float | int | str | Decimal,
    transport_deduction: float | int | str | Decimal = 0,
    other_deductions: float | int | str | Decimal = 0,
) -> tuple[Decimal, Decimal]:
    price = to_decimal(price_per_kg)
    qty = to_decimal(quantity_kg)
    transport = to_decimal(transport_deduction)
    other = to_decimal(other_deductions)

    if price <= 0:
        raise HTTPException(status_code=422, detail="Offered price per kg must be positive.")
    if qty <= 0:
        raise HTTPException(status_code=422, detail="Quantity must be positive.")
    if transport < 0 or other < 0:
        raise HTTPException(status_code=422, detail="Deductions cannot be negative.")

    gross = (price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    net = (gross - transport - other).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if net <= 0:
        raise HTTPException(status_code=422, detail="Net amount after deductions must be greater than zero.")
    return gross, net


AUCTION_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"AWAITING_CONFIRMATION", "OPEN", "CANCELLED"},
    "AWAITING_CONFIRMATION": {"OPEN", "CANCELLED"},
    "OPEN": {"COLLECTING_BIDS", "AWAITING_FARMER_SELECTION", "NO_VALID_BIDS", "EXPIRED", "CANCELLED"},
    "COLLECTING_BIDS": {"COUNTER_BIDDING", "AWAITING_FARMER_SELECTION", "NO_VALID_BIDS", "EXPIRED", "CANCELLED"},
    "COUNTER_BIDDING": {"AWAITING_FARMER_SELECTION", "NO_VALID_BIDS", "EXPIRED", "CANCELLED"},
    "AWAITING_FARMER_SELECTION": {"BUYER_SELECTED", "NO_VALID_BIDS", "EXPIRED", "CANCELLED"},
    "BUYER_SELECTED": {"CLOSED", "CANCELLED"},
    "CLOSED": set(),
    "EXPIRED": set(),
    "CANCELLED": set(),
    "NO_VALID_BIDS": set(),
}

DEAL_TRANSITIONS: dict[str, set[str]] = {
    "AWAITING_CONFIRMATION": {"CONDITIONALLY_CONFIRMED", "CANCELLED"},
    "CONDITIONALLY_CONFIRMED": {"INSPECTION_PENDING", "DISPUTED", "CANCELLED"},
    "INSPECTION_PENDING": {"PRODUCE_ACCEPTED", "RENEGOTIATION_REQUIRED", "DISPUTED", "CANCELLED"},
    "RENEGOTIATION_REQUIRED": {"PRODUCE_ACCEPTED", "INSPECTION_PENDING", "DISPUTED", "CANCELLED"},
    "PRODUCE_ACCEPTED": {"PICKUP_SCHEDULED", "PAYMENT_PENDING", "DISPUTED", "CANCELLED"},
    "PICKUP_SCHEDULED": {"PAYMENT_PENDING", "DISPUTED", "CANCELLED"},
    "PAYMENT_PENDING": {"PAYMENT_CONFIRMED", "DISPUTED"},
    "PAYMENT_CONFIRMED": {"COMPLETED", "DISPUTED"},
    "COMPLETED": set(),
    "DISPUTED": {"PRODUCE_ACCEPTED", "PAYMENT_PENDING", "CANCELLED", "COMPLETED"},
    "CANCELLED": set(),
}


def validate_auction_transition(current: str, target: str) -> None:
    if current == target:
        return
    allowed = AUCTION_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid auction transition from {current} to {target}. Allowed: {sorted(allowed)}",
        )


def validate_deal_transition(current: str, target: str) -> None:
    if current == target:
        return
    allowed = DEAL_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid deal transition from {current} to {target}. Allowed: {sorted(allowed)}",
        )


def compute_buyer_reliability(
    completed: int,
    cancelled: int,
    on_time_payments: int,
    late_payments: int,
) -> Decimal:
    """Transparent reliability formula (0–100):
    Starts from 80 baseline for verified buyers with no history.
    Adjusts by completion ratio (55% weight) and on-time payment ratio (45% weight).
    """
    total_deals = completed + cancelled
    total_payments = on_time_payments + late_payments
    if total_deals == 0 and total_payments == 0:
        return Decimal("80.00")
    completion_rate = (completed / total_deals) if total_deals > 0 else 0.8
    payment_rate = (on_time_payments / total_payments) if total_payments > 0 else 0.85
    score = (completion_rate * 55.0) + (payment_rate * 45.0)
    return Decimal(str(max(0.0, min(100.0, score)))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def mask_phone(phone: str | None) -> str:
    if not phone:
        return ""
    s = phone.strip()
    if len(s) <= 4:
        return "****"
    return f"{'*' * (len(s) - 4)}{s[-4:]}"
