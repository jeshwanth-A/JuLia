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
    """``speech_text`` (the model's spoken digest) wins, then ``text``/``public_text``."""

    text: str = ""
    speech_text: str = ""
    public_text: str = ""


def _load_settings(
    service: SettingsServicePort, current_user: Dict[str, Any]
) -> Dict[str, Any]:
    user_id = str(current_user.get("id", "") or "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Authenticated user is required.")
    try:
        settings = service.get_settings(user_id)
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Settings are unavailable."
        ) from exc
    return settings if isinstance(settings, dict) else {}


def _provider_http_error(exc: RuntimeError) -> HTTPException:
    """424 (upstream failed) with the provider message.

    Not 502/504: the app-wide handler replaces every 5xx detail with "Internal
    server error." and the frontend retries 5xx up to 3 times, so the UI would
    neither show the reason nor stop re-sending the recording.
    """
    return HTTPException(status_code=424, detail=str(exc)[:300])


def _audio_http_error(exc: ValueError) -> HTTPException:
    if isinstance(exc, voice_service.AudioTooLarge):
        return HTTPException(status_code=413, detail=str(exc))
    if isinstance(exc, voice_service.UnsupportedAudioType):
        return HTTPException(status_code=415, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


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
        raise _audio_http_error(exc) from exc
    settings = _load_settings(service, current_user)
    groq_key, _deepgram_key, default_stt_model = voice_service.voice_settings(settings)
    if not groq_key:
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
        raise _provider_http_error(exc) from exc
    return {"text": text}


@router.post("/tts")
def speak_text(
    payload: TtsRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_or_dev),
    service: SettingsServicePort = Depends(get_settings_service),
) -> Response:
    """Speak text via Deepgram Aura TTS. Returns raw audio bytes."""
    text = (
        str(payload.speech_text or "").strip()
        or str(payload.text or "").strip()
        or str(payload.public_text or "").strip()
    )
    if not text:
        raise HTTPException(status_code=400, detail="No text to speak.")
    settings = _load_settings(service, current_user)
    _groq_key, deepgram_key, _stt_model = voice_service.voice_settings(settings)
    if not deepgram_key:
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
        raise _provider_http_error(exc) from exc
    return Response(
        content=audio,
        media_type=mime,
        headers={"X-Fora-TTS-Truncated": "1" if truncated else "0"},
    )
