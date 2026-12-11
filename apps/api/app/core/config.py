import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./fashion.db")
    app_env: str = os.getenv("APP_ENV", "development")
    demo_mode: bool = os.getenv("STYLEAI_DEMO", "false").lower() == "true"
    app_origin: str = os.getenv("APP_ORIGIN", "http://localhost:3000")
    secret: str = os.getenv("JWT_SECRET", "local-development-only-change-before-deploy-000000")
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "").strip()
    vell_voice_provider: str = os.getenv("VELL_VOICE_PROVIDER", "local").strip()
    # Local means local: merely defining an OpenRouter key must never silently
    # route a conversation or speech request to a paid external provider.
    vell_local_tts_provider: str = os.getenv("VELL_LOCAL_TTS_PROVIDER", "local").strip().lower()
    vell_local_chat_provider: str = os.getenv("VELL_LOCAL_CHAT_PROVIDER", "local").strip().lower()
    vell_local_llm_url: str = os.getenv("VELL_LOCAL_LLM_URL", "http://ollama:11434").rstrip("/")
    vell_local_llm_model: str = os.getenv("VELL_LOCAL_LLM_MODEL", "qwen3:1.7b").strip()
    vell_stt_model: str = os.getenv("VELL_STT_MODEL", "base.en").strip()
    vell_stt_cache: str = os.getenv("VELL_STT_CACHE", "/app/stt-models").strip()
    vell_voice_enabled: bool = os.getenv("VELL_VOICE_ENABLED", "false").lower() == "true"
    vell_voice_model: str = os.getenv("VELL_VOICE_MODEL", "gpt-realtime-2.1").strip()
    vell_voice_voice: str = os.getenv("VELL_VOICE_VOICE", "marin").strip()
    gemini_image_model: str = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image").strip()
    fashn_api_key: str = os.getenv("FASHN_API_KEY", "").strip()
    decart_api_key: str = os.getenv("DECART_API_KEY", "").strip()
    media_root: Path = Path(os.getenv("MEDIA_ROOT", "./media"))
    access_ttl: int = int(os.getenv("ACCESS_TOKEN_TTL", "900"))
    refresh_ttl: int = int(os.getenv("REFRESH_TOKEN_TTL", "604800"))
    vell_job_timeout_seconds: int = int(os.getenv("VELL_JOB_TIMEOUT_SECONDS", "540"))

    def validate(self):
        if self.demo_mode and any(
            (
                self.gemini_api_key,
                self.fashn_api_key,
                self.decart_api_key,
                self.openai_api_key,
                self.openrouter_api_key,
                self.vell_voice_enabled,
            )
        ):
            raise RuntimeError("Free demo requires AI keys to be empty and voice to be disabled")
        if not 30 <= self.vell_job_timeout_seconds <= 1800:
            raise RuntimeError("VELL_JOB_TIMEOUT_SECONDS must be between 30 and 1800")
        if self.app_env == "production":
            if len(self.secret) < 32 or self.secret.startswith("local-development"):
                raise RuntimeError(
                    "Production requires a unique JWT_SECRET of at least 32 characters"
                )
            if not self.app_origin.startswith("https://"):
                raise RuntimeError("Production APP_ORIGIN must use HTTPS")
            if not self.database_url.startswith("postgresql"):
                raise RuntimeError("Production requires PostgreSQL")


settings = Settings()
