"""Structured backend API tool calls for RythuSaarathi voice agents."""

from __future__ import annotations

from typing import Any

import httpx

from config import config


def _headers() -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "X-Voice-Service-Token": config.voice_service_token,
    }


async def api_create_lot_and_auction(
    crop_slug: str,
    variety_name: str,
    input_quantity: float,
    input_unit: str,
    village: str,
    district: str = "Guntur",
    expected_price_per_kg: float | None = None,
    farmer_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "crop_slug": crop_slug,
        "variety_name": variety_name,
        "input_quantity": input_quantity,
        "input_unit": input_unit,
        "village": village,
        "district": district,
    }
    if expected_price_per_kg is not None:
        payload["expected_price_per_kg"] = expected_price_per_kg
    if farmer_id:
        payload["farmer_id"] = farmer_id
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{config.backend_url}/api/voice/tools/create-lot", headers=_headers(), json=payload)
        resp.raise_for_status()
        return resp.json()


async def api_get_ranked_offers(auction_id: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"{config.backend_url}/api/voice/tools/get-offers/{auction_id}", headers=_headers())
        resp.raise_for_status()
        return resp.json()


async def api_submit_buyer_bid(
    auction_id: str,
    buyer_id: str,
    offered_price_per_kg: float,
    transport_deduction: float = 0.0,
    other_deductions: float = 0.0,
    payment_method: str = "Bank Transfer / NEFT",
    payment_deadline_hours: int = 48,
) -> dict[str, Any]:
    payload = {
        "auction_id": auction_id,
        "buyer_id": buyer_id,
        "offered_price_per_kg": offered_price_per_kg,
        "transport_deduction": transport_deduction,
        "other_deductions": other_deductions,
        "payment_method": payment_method,
        "payment_deadline_hours": payment_deadline_hours,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{config.backend_url}/api/voice/tools/submit-bid", headers=_headers(), json=payload)
        resp.raise_for_status()
        return resp.json()


async def api_select_offer(auction_id: str, bid_id: str | None = None, reject_all: bool = False) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{config.backend_url}/api/voice/tools/select-offer",
            headers=_headers(),
            json={"auction_id": auction_id, "bid_id": bid_id, "reject_all": reject_all},
        )
        resp.raise_for_status()
        return resp.json()
