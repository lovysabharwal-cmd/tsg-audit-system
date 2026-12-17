"""AI provider adapters (Phase 3). Claude for vision and summaries, Whisper for transcription."""
import os


def ai_enabled() -> bool:
    """True once AI keys are configured. Until then the portal shows AI features as not yet active."""
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and os.environ.get("AI_ENABLED", "false").lower() == "true"
