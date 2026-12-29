"""Central environment-based configuration for RythuSaarathi backend."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
# Also gracefully read voice-agent/.env for shared local LiveKit/Google dev keys if backend/.env omits them
_VOICE_ENV = BASE_DIR.parent / "voice-agent" / ".env"
if _VOICE_ENV.exists():
    load_dotenv(_VOICE_ENV, override=False)


def _split_csv(val: str, default: list[str]) -> list[str]:
    if not val:
        return default
    return [item.strip() for item in val.split(",") if item.strip()]


@dataclass
class Settings:
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    app_name: str = field(default_factory=lambda: os.getenv("APP_NAME", "RythuSaarathi AI"))
    debug: bool = field(default_factory=lambda: os.getenv("DEBUG", "true").lower() == "true")
    secret_key: str = field(
        default_factory=lambda: os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET_KEY") or secrets.token_urlsafe(48)
    )
    access_token_expire_minutes: int = field(
        default_factory=lambda: int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720"))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _split_csv(
            os.getenv("CORS_ORIGINS", ""),
            [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://172.168.70.245:5173",
                "http://172.168.70.213:5173",
                "http://localhost:4173",
                "http://localhost:8080",
            ],
        )
    )
    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL") or f"sqlite:///{(BASE_DIR / 'rythusaarathi.db').as_posix()}"
    )
    supabase_url: str = field(default_factory=lambda: os.getenv("SUPABASE_URL", ""))
    supabase_jwt_secret: str = field(default_factory=lambda: os.getenv("SUPABASE_JWT_SECRET", ""))
    supabase_storage_bucket: str = field(default_factory=lambda: os.getenv("SUPABASE_STORAGE_BUCKET", "crop-images"))
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", ""))
    auction_max_buyers: int = field(default_factory=lambda: int(os.getenv("AUCTION_MAX_BUYERS", "3")))
    auction_default_duration_hours: int = field(
        default_factory=lambda: int(os.getenv("AUCTION_DEFAULT_DURATION_HOURS", "24"))
    )
    require_buyer_verification: bool = field(
        default_factory=lambda: os.getenv("REQUIRE_BUYER_VERIFICATION", "false").lower() == "true"
    )
    require_farmer_verification: bool = field(
        default_factory=lambda: os.getenv("REQUIRE_FARMER_VERIFICATION", "false").lower() == "true"
    )
    gst_api_url: str = field(default_factory=lambda: os.getenv("GST_API_URL", ""))
    gst_api_key: str = field(default_factory=lambda: os.getenv("GST_API_KEY", ""))
    enable_demo_seed: bool = field(
        default_factory=lambda: os.getenv("ENABLE_DEMO_SEED", "false").lower() == "true"
    )
    include_demo_buyers_in_matching: bool = field(
        default_factory=lambda: os.getenv("INCLUDE_DEMO_BUYERS_IN_MATCHING", "false").lower() == "true"
    )
    voice_service_token: str = field(
        default_factory=lambda: os.getenv("VOICE_SERVICE_TOKEN", "rs-local-voice-token")
    )
    google_api_key: str = field(default_factory=lambda: os.getenv("GOOGLE_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    gemini_tts_model: str = field(default_factory=lambda: os.getenv("GEMINI_TTS_MODEL", "gemini-3.1-flash-tts-preview"))
    gemini_tts_voice: str = field(default_factory=lambda: os.getenv("GEMINI_TTS_VOICE", "Kore"))
    sarvam_api_key: str = field(default_factory=lambda: os.getenv("SARVAM_API_KEY", ""))
    sarvam_stt_model: str = field(default_factory=lambda: os.getenv("SARVAM_STT_MODEL", "saaras:v4"))
    sarvam_tts_model: str = field(default_factory=lambda: os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"))
    sarvam_tts_speaker: str = field(default_factory=lambda: os.getenv("SARVAM_TTS_SPEAKER", "anushka"))
    livekit_url: str = field(default_factory=lambda: os.getenv("LIVEKIT_URL", ""))
    livekit_api_key: str = field(default_factory=lambda: os.getenv("LIVEKIT_API_KEY", ""))
    livekit_api_secret: str = field(default_factory=lambda: os.getenv("LIVEKIT_API_SECRET", ""))
    telephony_provider: str = field(default_factory=lambda: os.getenv("TELEPHONY_PROVIDER", "simulation").lower())
    telephony_webhook_secret: str = field(
        default_factory=lambda: os.getenv("TELEPHONY_WEBHOOK_SECRET", "rs-dev-webhook-secret")
    )
    exotel_account_sid: str = field(default_factory=lambda: os.getenv("EXOTEL_ACCOUNT_SID", ""))
    exotel_api_key: str = field(default_factory=lambda: os.getenv("EXOTEL_API_KEY", ""))
    exotel_api_token: str = field(default_factory=lambda: os.getenv("EXOTEL_API_TOKEN", ""))
    exotel_caller_id: str = field(default_factory=lambda: os.getenv("EXOTEL_CALLER_ID", ""))
    plivo_auth_id: str = field(default_factory=lambda: os.getenv("PLIVO_AUTH_ID", ""))
    plivo_auth_token: str = field(default_factory=lambda: os.getenv("PLIVO_AUTH_TOKEN", ""))
    plivo_caller_id: str = field(default_factory=lambda: os.getenv("PLIVO_CALLER_ID", ""))
    sms_provider: str = field(default_factory=lambda: os.getenv("SMS_PROVIDER", "simulation").lower())
    agmarknet_api_key: str = field(default_factory=lambda: os.getenv("AGMARKNET_API_KEY", ""))
    upload_dir: Path = field(default_factory=lambda: BASE_DIR / "uploads")
    private_docs_dir: Path = field(default_factory=lambda: BASE_DIR / "private_uploads")

    @property
    def is_dev(self) -> bool:
        return self.app_env.lower() in ("development", "dev", "test", "testing")

    @property
    def livekit_configured(self) -> bool:
        return bool(self.livekit_url and self.livekit_api_key and self.livekit_api_secret)

    @property
    def gemini_configured(self) -> bool:
        return bool(self.google_api_key)

    @property
    def sarvam_configured(self) -> bool:
        return bool(self.sarvam_api_key)

    def public_integration_status(self) -> dict[str, dict[str, object]]:
        """Never exposes secret values — only configuration booleans and active modes."""
        return {
            "gemini": {"configured": self.gemini_configured, "model": self.gemini_model, "mode": "live" if self.gemini_configured else "missing"},
            "stt": {
                "configured": self.sarvam_configured or self.gemini_configured,
                "engine": "sarvam" if self.sarvam_configured else ("gemini_audio" if self.gemini_configured else "missing"),
                "model": self.sarvam_stt_model if self.sarvam_configured else self.gemini_model,
                "mode": "live" if (self.sarvam_configured or self.gemini_configured) else "missing",
            },
            "tts": {
                "configured": self.sarvam_configured or self.gemini_configured,
                "engine": "sarvam" if self.sarvam_configured else ("gemini_tts" if self.gemini_configured else "missing"),
                "model": self.sarvam_tts_model if self.sarvam_configured else self.gemini_tts_model,
                "mode": "live" if (self.sarvam_configured or self.gemini_configured) else "missing",
            },
            "sarvam": {"configured": self.sarvam_configured, "stt_model": self.sarvam_stt_model, "tts_model": self.sarvam_tts_model, "mode": "live" if self.sarvam_configured else "missing"},
            "livekit": {"configured": self.livekit_configured, "mode": "live" if self.livekit_configured else "missing"},
            "telephony": {"provider": self.telephony_provider, "mode": "simulation" if self.telephony_provider == "simulation" else "configured"},
            "sms": {"provider": self.sms_provider, "mode": "simulation" if self.sms_provider == "simulation" else "configured"},
            "market_prices": {"configured": bool(self.agmarknet_api_key), "mode": "live" if self.agmarknet_api_key else "sample_data"},
            "database": {"engine": "sqlite" if self.database_url.startswith("sqlite") else "postgresql"},
        }


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
