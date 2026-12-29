"""Deal confirmation three-way voice moderator agent."""

from __future__ import annotations

import httpx
from livekit.agents import Agent, RunContext, function_tool

from config import config
from prompts import DEAL_CONFIRMATION_PROMPT


class DealConfirmationAgent(Agent):
    def __init__(self, deal_id: str | None = None) -> None:
        super().__init__(instructions=DEAL_CONFIRMATION_PROMPT)
        self.deal_id = deal_id

    @function_tool()
    async def record_party_deal_confirmation(
        self,
        context: RunContext,
        party: str,
        acknowledged_inspection_condition: bool,
    ) -> dict:
        """Record independent verbal confirmation from either 'farmer' or 'buyer'.

        Args:
            party: Must be exactly 'farmer' or 'buyer'.
            acknowledged_inspection_condition: True only after the party accepts that the deal is subject to physical inspection.
        """
        if not self.deal_id:
            return {"error": "Missing deal_id in conference context."}
        if party not in ("farmer", "buyer"):
            return {"error": "party must be 'farmer' or 'buyer'."}
        if not acknowledged_inspection_condition:
            return {"status": "awaiting_acknowledgement", "message": "Party must acknowledge physical inspection conditionality."}

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{config.backend_url}/api/deals/{self.deal_id}/confirm",
                headers={"X-Voice-Service-Token": config.voice_service_token},
                json={"party": party, "acknowledged_inspection_condition": True},
            )
            resp.raise_for_status()
            return resp.json()
