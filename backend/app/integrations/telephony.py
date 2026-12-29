"""Pluggable telephony & SMS provider adapters (Exotel, Plivo, and honest Simulation)."""

from __future__ import annotations

import secrets
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.config import settings


class TelephonyProvider(ABC):
    name: str
    is_simulated: bool

    @abstractmethod
    async def initiate_outbound_call(self, to_number: str, callback_url: str, metadata: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    async def create_conference_bridge(self, participant_numbers: list[str], metadata: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    async def send_sms(self, to_number: str, message: str) -> dict[str, Any]: ...


class SimulationTelephonyAdapter(TelephonyProvider):
    """Honest simulation adapter — NEVER claims a real telephone call or SMS was dispatched."""

    name = "simulation"
    is_simulated = True

    async def initiate_outbound_call(self, to_number: str, callback_url: str, metadata: dict[str, Any]) -> dict[str, Any]:
        return {
            "provider": self.name,
            "provider_call_sid": f"SIM-{secrets.token_hex(6).upper()}",
            "status": "simulated_ringing",
            "is_simulated": True,
            "notice": "Simulation mode active: no real telephone call was placed.",
            "metadata": {**metadata, "callback_url": callback_url},
        }

    async def create_conference_bridge(self, participant_numbers: list[str], metadata: dict[str, Any]) -> dict[str, Any]:
        return {
            "provider": self.name,
            "conference_sid": f"SIM-CONF-{secrets.token_hex(5).upper()}",
            "participants_count": len(participant_numbers),
            "fallback_mode": "separate_confirmation_ready",
            "status": "simulated_conference",
            "is_simulated": True,
            "notice": "Simulation mode active: 3-way conference is simulated.",
        }

    async def send_sms(self, to_number: str, message: str) -> dict[str, Any]:
        return {
            "provider": self.name,
            "message_sid": f"SIM-SMS-{secrets.token_hex(5).upper()}",
            "status": "simulated_logged",
            "is_simulated": True,
            "notice": "Simulation mode active: SMS logged locally, not sent to carrier.",
        }


class ExotelAdapter(TelephonyProvider):
    name = "exotel"
    is_simulated = False

    def __init__(self) -> None:
        self.sid = settings.exotel_account_sid
        self.api_key = settings.exotel_api_key
        self.api_token = settings.exotel_api_token
        self.caller_id = settings.exotel_caller_id

    @property
    def configured(self) -> bool:
        return bool(self.sid and self.api_key and self.api_token and self.caller_id)

    async def initiate_outbound_call(self, to_number: str, callback_url: str, metadata: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Exotel credentials incomplete. Configure EXOTEL_* variables or switch to simulation.")
        url = f"https://api.exotel.com/v1/Accounts/{self.sid}/Calls/connect.json"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                auth=(self.api_key, self.api_token),
                data={"From": to_number, "CallerId": self.caller_id, "StatusCallback": callback_url},
            )
            resp.raise_for_status()
            data = resp.json().get("Call", {})
            return {
                "provider": self.name,
                "provider_call_sid": data.get("Sid"),
                "status": data.get("Status", "initiated"),
                "is_simulated": False,
                "metadata": metadata,
            }

    async def create_conference_bridge(self, participant_numbers: list[str], metadata: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Exotel credentials incomplete.")
        return {
            "provider": self.name,
            "conference_sid": f"EX-CONF-{secrets.token_hex(4).upper()}",
            "fallback_mode": "separate_confirmation_ready",
            "status": "requires_voice_applet_flow",
            "is_simulated": False,
            "notice": "Connect Exotel Voicebot/SIP Applet to LiveKit SIP bridge for live 3-way audio.",
        }

    async def send_sms(self, to_number: str, message: str) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Exotel credentials incomplete.")
        url = f"https://api.exotel.com/v1/Accounts/{self.sid}/Sms/send.json"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                auth=(self.api_key, self.api_token),
                data={"From": self.caller_id, "To": to_number, "Body": message},
            )
            resp.raise_for_status()
            data = resp.json().get("SMSMessage", {})
            return {"provider": self.name, "message_sid": data.get("Sid"), "status": data.get("Status", "queued"), "is_simulated": False}


class PlivoAdapter(TelephonyProvider):
    name = "plivo"
    is_simulated = False

    def __init__(self) -> None:
        self.auth_id = settings.plivo_auth_id
        self.auth_token = settings.plivo_auth_token
        self.caller_id = settings.plivo_caller_id

    @property
    def configured(self) -> bool:
        return bool(self.auth_id and self.auth_token and self.caller_id)

    async def initiate_outbound_call(self, to_number: str, callback_url: str, metadata: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Plivo credentials incomplete. Configure PLIVO_* variables or switch to simulation.")
        url = f"https://api.plivo.com/v1/Account/{self.auth_id}/Call/"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                auth=(self.auth_id, self.auth_token),
                json={
                    "from": self.caller_id,
                    "to": to_number,
                    "answer_url": callback_url,
                    "answer_method": "POST",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return {
                "provider": self.name,
                "provider_call_sid": data.get("request_uuid"),
                "status": "initiated",
                "is_simulated": False,
                "metadata": metadata,
            }

    async def create_conference_bridge(self, participant_numbers: list[str], metadata: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Plivo credentials incomplete.")
        return {
            "provider": self.name,
            "conference_sid": f"PL-CONF-{secrets.token_hex(4).upper()}",
            "fallback_mode": "separate_confirmation_ready",
            "status": "requires_xml_conference_url",
            "is_simulated": False,
            "notice": "Use Plivo <Conference> XML endpoint bridged to LiveKit SIP for live 3-way audio.",
        }

    async def send_sms(self, to_number: str, message: str) -> dict[str, Any]:
        if not self.configured:
            raise RuntimeError("Plivo credentials incomplete.")
        url = f"https://api.plivo.com/v1/Account/{self.auth_id}/Message/"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                auth=(self.auth_id, self.auth_token),
                json={"src": self.caller_id, "dst": to_number, "text": message},
            )
            resp.raise_for_status()
            data = resp.json()
            return {"provider": self.name, "message_sid": data.get("message_uuid"), "status": "queued", "is_simulated": False}


def get_telephony_provider() -> TelephonyProvider:
    prov = settings.telephony_provider
    if prov == "exotel":
        adapter = ExotelAdapter()
        return adapter if adapter.configured else SimulationTelephonyAdapter()
    if prov == "plivo":
        adapter = PlivoAdapter()
        return adapter if adapter.configured else SimulationTelephonyAdapter()
    return SimulationTelephonyAdapter()
