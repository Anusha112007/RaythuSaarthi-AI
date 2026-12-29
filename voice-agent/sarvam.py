"""Sarvam AI STT (Saaras v4) and TTS (Bulbul v3) async client wrapper."""

from __future__ import annotations

import base64
from typing import Any

import httpx

from config import config


class SarvamClient:
    """Thin async wrapper around official Sarvam AI REST endpoints.
    Uses simulation/fallback response when SARVAM_API_KEY is absent.
    """

    def __init__(self) -> None:
        self.api_key = config.sarvam_api_key
        self.stt_model = config.sarvam_stt_model
        self.tts_model = config.sarvam_tts_model
        self.tts_speaker = config.sarvam_tts_speaker

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "utterance.wav",
        content_type: str = "audio/wav",
        language_code: str = "te-IN",
        keyterms: list[str] | None = None,
    ) -> dict[str, Any]:
        if not self.configured:
            return {"mode": "simulation", "transcript": "", "notice": "SARVAM_API_KEY missing."}
        data: dict[str, Any] = {
            "model": self.stt_model,
            "mode": "transcribe",
            "language_code": language_code,
        }
        if keyterms:
            data["keyterms"] = ",".join(keyterms)
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": self.api_key},
                files={"file": (filename, audio_bytes, content_type)},
                data=data,
            )
            resp.raise_for_status()
            return {"mode": "live", **resp.json()}

    async def synthesize(
        self,
        text: str,
        language_code: str = "te-IN",
        sample_rate: int = 22050,
    ) -> bytes | None:
        if not self.configured:
            return None
        payload = {
            "text": text[:2400],
            "target_language_code": language_code,
            "model": self.tts_model,
            "speaker": self.tts_speaker,
            "pace": 1.0,
            "speech_sample_rate": sample_rate,
            "enable_preprocessing": True,
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.sarvam.ai/text-to-speech",
                headers={"api-subscription-key": self.api_key, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            audios = resp.json().get("audios") or []
            if not audios:
                return None
            return base64.b64decode(audios[0])
