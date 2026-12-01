# Mira local voice

Compose selects VELL_VOICE_PROVIDER=local. Mira uses faster-whisper base.en for transcription, Ollama qwen3:1.7b for conversation and tool calling, and espeak-ng en-us+f3 for speech. No external API key is used for these voice steps. espeak is an offline synthetic voice; voice quality differs from cloud TTS. CPU generation latency depends on machine resources.

Start Ollama with docker compose up -d ollama and download with docker compose exec -T ollama ollama pull qwen3:1.7b. The ollama_models volume persists the model. Existing /voice/openrouter/* endpoints remain compatible aliases used by the frontend, routed to local adapters in local mode. No database migration is needed.

## Previous provider configuration

# Mira voice through OpenRouter

For local transcription with responsive chat, `VELL_LOCAL_CHAT_PROVIDER=auto` uses OpenRouter chat when an API key is configured. Set it to `local` to explicitly use Ollama. Chat is bounded to 28 seconds on the API, below the proxy timeout, and the browser bounds each conversational turn to 65 seconds. Provider failures return an error instead of silently spending minutes on CPU fallback.

With the local conversation provider, Mira's audio transcription and chat run locally. If an OpenRouter key is configured, the default `VELL_LOCAL_TTS_PROVIDER=auto` sends only the reply text to OpenRouter for Ara speech synthesis and falls back to eSpeak if synthesis fails. Set `VELL_LOCAL_TTS_PROVIDER=local` to keep speech synthesis local too.

Set `OPENROUTER_API_KEY` and `VELL_VOICE_ENABLED=true` in the root `.env`. Recreate the API container so Compose passes the key to the backend. Keep the key out of browser configuration and Git. When the OpenRouter key is present, VELL selects OpenRouter. Without it, VELL uses the existing OpenAI Realtime configuration.

In Mira, choose **Talk to VELL**, then **Báº¯t Ä‘áº§u nĂ³i** and **Gá»­i lÆ°á»£t nĂ³i**. Each recording is capped at 20 seconds. Mira transcribes the recording, uses the conversation context and existing VELL tools, then plays an English response. This mode uses manual turns. Starting a new recording stops playback.

The voice config endpoint reports `provider=openrouter` and `transport=push_to_talk`. The authenticated voice endpoints under `/api/v1/vell/voice/openrouter/` handle transcription, chat and speech. Studio commands still use their original authorization and consent checks.

Transcription now uses faster-whisper locally on CPU with int8, using `base.en` by default. The existing authenticated `POST /api/v1/vell/voice/openrouter/transcribe` contract stays compatible: JSON `{data: base64, format: "webm" | "m4a" | "wav"}` returns `data.text`. Audio stays in memory. A single inference runs at a time, with a 25-second decoded duration limit. Invalid audio returns 422, busy inference 429, and unavailable model 503. Chat and speech still use OpenRouter and may incur charges.

Compose persists model files in `stt_models`. Prepare the model before first use with `docker compose exec -T api python -c "from app.modules.vell.local_transcription import load_model; load_model()"`. Initial download requires Internet. Once cached, transcription works without a paid API. Set `VELL_STT_MODEL` in the root environment to choose another faster-whisper model. Recreate the API container after changes. The public voice config exposes `transcription_provider=local_faster_whisper`.
