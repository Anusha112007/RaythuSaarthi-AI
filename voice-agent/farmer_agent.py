"""Farmer Telugu voice broker agent using LiveKit Agents 1.x + structured backend tools."""

from __future__ import annotations

from livekit.agents import Agent, RunContext, function_tool

from prompts import FARMER_AGENT_PROMPT
from tools import api_create_lot_and_auction, api_get_ranked_offers, api_select_offer


class FarmerVoiceAgent(Agent):
    def __init__(self, farmer_id: str | None = None) -> None:
        super().__init__(instructions=FARMER_AGENT_PROMPT)
        self.farmer_id = farmer_id

    @function_tool()
    async def create_and_open_farmer_auction(
        self,
        context: RunContext,
        crop_slug: str,
        variety_name: str,
        input_quantity: float,
        input_unit: str,
        village: str,
        district: str = "Guntur",
        expected_price_per_kg: float | None = None,
    ) -> dict:
        """Create a crop listing and match eligible verified buyers ONLY after explicit farmer confirmation.

        Args:
            crop_slug: Crop slug such as 'chilli', 'turmeric', 'cotton', 'paddy', 'maize', or 'black-gram'.
            variety_name: Variety name, e.g., 'Teja (S17)', 'Guntur Sannam (334)', 'Byadgi'.
            input_quantity: Numeric quantity stated by the farmer.
            input_unit: One of 'kg', 'quintal', or 'tonne'.
            village: Farmer village name for pickup.
            district: District name (default 'Guntur').
            expected_price_per_kg: Optional farmer expected price in INR per kg.
        """
        return await api_create_lot_and_auction(
            crop_slug=crop_slug,
            variety_name=variety_name,
            input_quantity=input_quantity,
            input_unit=input_unit,
            village=village,
            district=district,
            expected_price_per_kg=expected_price_per_kg,
            farmer_id=self.farmer_id,
        )

    @function_tool()
    async def get_ranked_offers(self, context: RunContext, auction_id: str) -> dict:
        """Fetch genuine buyer offers ranked strictly by net earnings (after deductions).

        Args:
            auction_id: UUID of the active auction.
        """
        return await api_get_ranked_offers(auction_id)

    @function_tool()
    async def farmer_select_offer(
        self,
        context: RunContext,
        auction_id: str,
        bid_id: str | None = None,
        reject_all: bool = False,
    ) -> dict:
        """Record the farmer's final selection or rejection of all offers.

        Args:
            auction_id: UUID of the auction.
            bid_id: UUID of the chosen bid (omit when reject_all=True).
            reject_all: Set True if the farmer declines all offers.
        """
        return await api_select_offer(auction_id=auction_id, bid_id=bid_id, reject_all=reject_all)
