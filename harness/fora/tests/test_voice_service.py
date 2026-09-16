"""Tests for voice STT/TTS service and helpers."""

from __future__ import annotations

import base64
import json
from typing import Any
import pytest

from harness.fora.backend.services import voice_service


def test_clean_transcribed_text_removes_silence_hallucinations() -> None:
    assert voice_service.clean_transcribed_text("Thank you.") == ""
    assert voice_service.clean_transcribed_text("  thank you very much  ") == ""
    assert voice_service.clean_transcribed_text("Thanks for watching.") == ""
    assert voice_service.clean_transcribed_text("bye.") == ""
    assert voice_service.clean_transcribed_text("hello world") == "hello world"
    assert voice_service.clean_transcribed_text("  build a login form  ") == "build a login form"


def test_decode_audio_payload_handles_raw_and_data_url() -> None:
    raw_bytes = b"RIFFfakeaudio"
    b64 = base64.b64encode(raw_bytes).decode("ascii")

    # Raw base64 with mime argument
    decoded, mime, ext = voice_service.decode_audio_payload(b64, "audio/webm")
    assert decoded == raw_bytes
    assert mime == "audio/webm"
    assert ext == "webm"

    # Data URL with embedded mime
    data_url = f"data:audio/wav;base64,{b64}"
    decoded2, mime2, ext2 = voice_service.decode_audio_payload(data_url)
    assert decoded2 == raw_bytes
    assert mime2 == "audio/wav"
    assert ext2 == "wav"


def test_decode_audio_payload_validates_input() -> None:
    with pytest.raises(ValueError, match="No audio"):
        voice_service.decode_audio_payload("")

    with pytest.raises(ValueError, match="not valid base64"):
        voice_service.decode_audio_payload("not valid base64!!!")


def test_truncate_for_tts() -> None:
    short_text = "This is a short message."
    truncated, was_truncated = voice_service.truncate_for_tts(short_text)
    assert truncated == short_text
    assert was_truncated is False

    long_text = "Sentence one. " * 300
    truncated_long, was_truncated_long = voice_service.truncate_for_tts(long_text)
    assert was_truncated_long is True
    assert len(truncated_long) <= voice_service.MAX_TTS_CHARS


def test_voice_api_keys_resolves_settings_and_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    monkeypatch.delenv("DEEPGRAM_API_KEY_2", raising=False)

    settings = {
        "plugin": {
            "providers": {
                "groq": {"api_key": "groq-key-123"},
                "deepgram": {"api_key": "deepgram-key-456"},
            }
        }
    }
    g, o = voice_service.voice_api_keys(settings)
    assert g == "groq-key-123"
    assert o == "deepgram-key-456"

    # Fallback to env
    monkeypatch.setenv("GROQ_API_KEY", "env-groq")
    monkeypatch.setenv("DEEPGRAM_API_KEY", "env-deepgram")
    g2, o2 = voice_service.voice_api_keys({})
    assert g2 == "env-groq"
    assert o2 == "env-deepgram"


def test_voice_settings_resolves_stt_model() -> None:
    settings = {
        "plugin": {
            "loop": {
                "stt_model": "whisper-large-v3",
            }
        }
    }
    _g, _o, stt = voice_service.voice_settings(settings)
    assert stt == "whisper-large-v3"

    # Default fallback
    _g, _o, stt_default = voice_service.voice_settings({})
    assert stt_default == voice_service.DEFAULT_GROQ_STT_MODEL


def test_voice_settings_resolves_file_keys(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    monkeypatch.delenv("DEEPGRAM_API_KEY_2", raising=False)
    groq_file = tmp_path / ".groq_key"
    deepgram_file = tmp_path / ".deepgram_key"
    groq_file.write_text("file-groq-key")
    deepgram_file.write_text("file-deepgram-key")

    monkeypatch.setattr(voice_service, "VOICETYPE_GROQ_KEY_PATHS", (str(groq_file),))
    monkeypatch.setattr(voice_service, "VOICETYPE_DEEPGRAM_KEY_PATHS", (str(deepgram_file),))

    g, o, _ = voice_service.voice_settings({})
    assert g == "file-groq-key"
    assert o == "file-deepgram-key"


def test_synthesize_speech_rotates_candidate_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    called_keys: list[str] = []

    def fake_openrouter_post(text: str, api_key: str, timeout: float) -> bytes:
        called_keys.append(api_key)
        if api_key == "rate-limited-key":
            raise RuntimeError("HTTP 429 Rate limit exceeded")
        if api_key == "working-key":
            return b"RIFFfakeaudio"
        raise RuntimeError(f"Unknown key {api_key}")

    monkeypatch.setattr(voice_service, "_deepgram_post", fake_openrouter_post)
    audio, mime, truncated = voice_service.synthesize_speech(
        "Hello world",
        api_key=["rate-limited-key", "working-key"],
    )
    assert audio == b"RIFFfakeaudio"
    assert mime == "audio/mpeg"
    assert truncated is False
    assert called_keys == ["rate-limited-key", "working-key"]


def test_synthesize_speech_fails_when_all_keys_exhausted(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_openrouter_post(text: str, api_key: str, timeout: float) -> bytes:
        raise RuntimeError("HTTP 429 Rate limit exceeded")

    monkeypatch.setattr(voice_service, "_deepgram_post", fake_openrouter_post)
    with pytest.raises(RuntimeError, match="Deepgram speech synthesis failed"):
        voice_service.synthesize_speech(
            "Hello world",
            api_key=["bad-key-1", "bad-key-2"],
        )


def test_voice_tts_router_endpoint_rotates_and_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient
    from harness.fora.backend.main import app

    def fake_openrouter_post(text: str, api_key: str, timeout: float) -> bytes:
        if api_key == "bad-key":
            raise RuntimeError("HTTP 429 Rate limit exceeded")
        return b"RIFFfakeaudio"

    monkeypatch.setattr(voice_service, "_deepgram_post", fake_openrouter_post)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "bad-key")
    monkeypatch.setenv("DEEPGRAM_API_KEY_2", "good-key")

    client = TestClient(app)
    response = client.post(
        "/api/voice/tts",
        json={"text": "Test reading aloud"},
        headers={"x-julia-dev-bypass": "developer", "x-forge-runtime-mode": "dev"},
    )
    assert response.status_code == 200
    assert response.content == b"RIFFfakeaudio"
    assert response.headers.get("content-type") == "audio/mpeg"
