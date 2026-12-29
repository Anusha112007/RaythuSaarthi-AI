"""Buyer outbound voice agent using LiveKit Agents 1.x + verified bid submission tool."""

from __future__ import annotations

from livekit.agents import Agent, RunContext, function_tool

from prompts import BUYER_AGENT_PROMPT
from tools import api_submit_buyer_bid


class BuyerVoiceAgent(Agent):
    def __init__(self, auction_id: str | None = None, buyer_id: str | None = None) -> None:
        super().__init__(instructions=BUYER_AGENT_PROMPT)
        self.auction_id = auction_id
        self.buyer_id = buyer_id

    @function_tool()
    async def submit_verified_buyer_bid(
        self,
        context: RunContext,
        offered_price_per_kg: float,
        transport_deduction: float = 0.0,
        other_deductions: float = 0.0,
        payment_method: str = "Bank Transfer / NEFT",
        payment_deadline_hours: int = 48,
    ) -> dict:
        """Save a genuine, buyer-confirmed bid after reading back gross and net totals.

        Args:
            offered_price_per_kg: Price per kg in INR.
            transport_deduction: Transport cost deducted from the farmer in INR.
            other_deductions: Any other agreed deductions in INR.
            payment_method: Payment method such as RTGS, NEFT, or UPI.
            payment_deadline_hours: Payment deadline in hours after pickup/acceptance.
        """
        if not self.auction_id or not self.buyer_id:
            return {"error": "Missing auction_id or buyer_id context for bid submission."}
        return await api_submit_buyer_bid(
            auction_id=self.auction_id,
            buyer_id=self.buyer_id,
            offered_price_per_kg=offered_price_per_kg,
            transport_deduction=transport_deduction,
            other_deductions=other_deductions,
            payment_method=payment_method,
            payment_deadline_hours=payment_deadline_hours,
        )
