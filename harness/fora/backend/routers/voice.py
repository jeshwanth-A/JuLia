"""Fora voice routes: Groq STT in, Deepgram TTS out."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import (
    ErrorHandlingRoute,
    get_current_user_or_dev,
)
from harness.fora.backend.services import voice_service
from harness.fora.backend.services.container import get_settings_service
from harness.fora.backend.services.contracts import SettingsServicePort


router = APIRouter(
    prefix="/api/voice",
    tags=["voice"],
    route_class=ErrorHandlingRoute,
)


class SttRequest(BaseModel):
    audio: str = Field(min_length=1)
    mime: str = ""
    model: str = ""


class TtsRequest(BaseModel):
    text: str = Field(min_length=1)


def _voice_keys(
    service: SettingsServicePort, current_user: Dict[str, Any]
) -> tuple[str, str, str]:
    user_id = str(current_user.get("id", "") or "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Authenticated user is required.")
    try:
        settings = service.get_settings(user_id)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503, detail="Settings are unavailable."
        ) from exc
    return voice_service.voice_settings(settings)


@router.post("/stt")
def transcribe_voice(
    payload: SttRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: SettingsServicePort = Depends(get_settings_service),
) -> Dict[str, Any]:
    """Transcribe a browser recording via Groq. Returns ``{"text": ...}``."""
    try:
        audio, mime, _ext = voice_service.decode_audio_payload(
            payload.audio, payload.mime
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    user_id = str(current_user.get("id", "") or "").strip()
    settings: Any = None
    if user_id:
        try:
            settings = service.get_settings(user_id)
        except Exception:
            settings = None
    groq_key, _deepgram_key, default_stt_model = _voice_keys(service, current_user)
    if not groq_key and not voice_service.groq_candidate_keys(settings=settings):
        raise HTTPException(
            status_code=400,
            detail="Groq API key is not set. Add it to the Groq provider settings.",
        )
    target_model = str(payload.model or "").strip() or default_stt_model
    try:
        text = voice_service.transcribe_audio(
            audio, mime, groq_key, requested_model=target_model, settings=settings
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:300]) from exc
    return {"text": text}


@router.post("/tts")
def speak_text(
    payload: TtsRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: SettingsServicePort = Depends(get_settings_service),
) -> Response:
    """Speak text via Deepgram Aura TTS. Returns raw audio bytes."""
    text = str(payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="No text to speak.")
    user_id = str(current_user.get("id", "") or "").strip()
    settings: Any = None
    if user_id:
        try:
            settings = service.get_settings(user_id)
        except Exception:
            settings = None
    _groq_key, deepgram_key, _stt_model = _voice_keys(service, current_user)
    if not deepgram_key and not voice_service.deepgram_candidate_keys(settings=settings):
        raise HTTPException(
            status_code=400,
            detail="Deepgram API key is not set. Add it in Voice options or DEEPGRAM_API_KEY.",
        )
    try:
        audio, mime, truncated = voice_service.synthesize_speech(
            text, api_key=deepgram_key, settings=settings
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:300]) from exc
    return Response(
        content=audio,
        media_type=mime,
        headers={"X-Fora-TTS-Truncated": "1" if truncated else "0"},
    )
