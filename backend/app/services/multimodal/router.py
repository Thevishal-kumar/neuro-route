import base64
import io
import time
from typing import Any, Dict, Optional
from groq import AsyncGroq
from app.core.config import get_settings


class MultimodalRouter:
    """Detects input modality (text, image, audio) and routes to appropriate adapter."""

    def detect_modality(
        self,
        explicit_modality: Optional[str] = None,
        image_base64: Optional[str] = None,
        audio_base64: Optional[str] = None,
    ) -> str:
        if explicit_modality in ("text", "image", "audio"):
            return explicit_modality
        if image_base64:
            return "image"
        if audio_base64:
            return "audio"
        return "text"

    async def process(
        self,
        modality: str,
        query: str,
        image_base64: Optional[str] = None,
        audio_base64: Optional[str] = None,
    ) -> Dict[str, Any]:
        start = time.perf_counter()
        settings = get_settings()

        if modality == "image":
            return {
                "modality": "image",
                "adapter": "vision_adapter_simulated",
                "status": "simulated_experimental",
                "is_live": False,
                "limitation": "No vision-capable model is enabled in the active Groq configuration; simulated placeholder only.",
                "extracted_context": f"[Simulated Vision Adapter] Image payload size={len(image_base64 or '')} chars. Query='{query}'.",
                "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
            }

        if modality == "audio":
            if audio_base64 and settings.has_groq:
                try:
                    raw_b64 = audio_base64.split(",")[-1]
                    audio_bytes = base64.b64decode(raw_b64, validate=True)
                    client = AsyncGroq(api_key=settings.groq_api_key, timeout=20.0)
                    buf = io.BytesIO(audio_bytes)
                    buf.name = "audio.wav"
                    tr = await client.audio.transcriptions.create(
                        file=buf,
                        model="whisper-large-v3-turbo",
                    )
                    transcript = getattr(tr, "text", "") or ""
                    if transcript.strip():
                        return {
                            "modality": "audio",
                            "adapter": "groq_whisper_live",
                            "status": "live",
                            "is_live": True,
                            "limitation": "",
                            "extracted_context": f"[Audio Transcript]: {transcript.strip()}",
                            "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                        }
                except Exception as exc:
                    return {
                        "modality": "audio",
                        "adapter": "audio_adapter_fallback",
                        "status": "simulated_experimental",
                        "is_live": False,
                        "limitation": f"Live Whisper transcription unavailable ({type(exc).__name__}); simulated placeholder used.",
                        "extracted_context": f"[Simulated Audio Adapter] Audio payload size={len(audio_base64 or '')} chars. Query='{query}'.",
                        "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                    }
            return {
                "modality": "audio",
                "adapter": "audio_adapter_simulated",
                "status": "simulated_experimental",
                "is_live": False,
                "limitation": "No live audio bytes attached; attach an audio file or WAV payload to transcribe via Groq Whisper.",
                "extracted_context": f"[Simulated Audio Adapter] Audio payload size={len(audio_base64 or '')} chars. Query='{query}'.",
                "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
            }

        return {
            "modality": "text",
            "adapter": "text_normalizer",
            "status": "live",
            "is_live": True,
            "limitation": "",
            "extracted_context": query.strip(),
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
        }
