"""Unified LiveKit Agents 1.x worker entrypoint for RythuSaarathi.
Routes incoming rooms to FarmerVoiceAgent, BuyerVoiceAgent, or DealConfirmationAgent
based on room metadata JSON: {"role": "farmer"|"buyer"|"deal", ...}.
"""

from __future__ import annotations

import json
import logging

from livekit import agents
from livekit.agents import AgentSession
from livekit.plugins import google

from buyer_agent import BuyerVoiceAgent
from config import config
from deal_agent import DealConfirmationAgent
from farmer_agent import FarmerVoiceAgent

logger = logging.getLogger("rythusaarathi.voice")


def _select_agent(metadata: dict):
    role = (metadata.get("role") or "farmer").lower()
    if role == "buyer":
        return BuyerVoiceAgent(auction_id=metadata.get("auction_id"), buyer_id=metadata.get("buyer_id"))
    if role == "deal":
        return DealConfirmationAgent(deal_id=metadata.get("deal_id"))
    return FarmerVoiceAgent(farmer_id=metadata.get("farmer_id"))


async def entrypoint(ctx: agents.JobContext) -> None:
    await ctx.connect()
    try:
        meta = json.loads(ctx.room.metadata or "{}")
    except json.JSONDecodeError:
        meta = {}

    agent = _select_agent(meta)
    logger.info("Starting RythuSaarathi voice session role=%s room=%s", meta.get("role", "farmer"), ctx.room.name)

    session = AgentSession(
        llm=google.LLM(model=config.gemini_model, api_key=config.google_api_key or None),
        # Note: For full Telugu telephony audio, attach Sarvam Saaras STT / Bulbul TTS plugins
        # or LiveKit Inference pipelines configured with `te-IN`.
    )
    await session.start(room=ctx.room, agent=agent)
    await session.generate_reply(
        instructions="Introduce yourself politely as the RythuSaarathi AI voice assistant in Telugu (or English if requested) and ask your first question."
    )


if __name__ == "__main__":
    agents.cli.run_app(agents.WorkerOptions(entrypoint_fnc=entrypoint))
