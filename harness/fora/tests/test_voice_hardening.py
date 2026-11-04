"""Voice STT/TTS hardening: clear errors, size/type limits, no secrets, bounded retries."""

from __future__ import annotations

import base64
import io
import logging
import socket
import urllib.error
from typing import Any

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services import voice_service

DEV = {"x-julia-dev-bypass": "developer", "x-forge-runtime-mode": "dev"}
AUDIO_B64 = base64.b64encode(b"fake-webm-bytes").decode("ascii")


@pytest.fixture()
def no_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_KEY",
        "DEEPGRAM_API_KEY", "DEEPGRAM_API_KEY_2", "DEEPGRAM_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(voice_service, "VOICETYPE_GROQ_KEY_PATHS", ())
    monkeypatch.setattr(voice_service, "VOICETYPE_DEEPGRAM_KEY_PATHS", ())
    monkeypatch.setattr(voice_service, "_extract_bashrc_keys", lambda names: [])


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _http_error(code: int, body: bytes = b"") -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(body))  # type: ignore[arg-type]


# --- audio validation -------------------------------------------------------

def test_non_audio_content_type_is_rejected() -> None:
    with pytest.raises(voice_service.UnsupportedAudioType):
        voice_service.decode_audio_payload(AUDIO_B64, "text/html")
    with pytest.raises(voice_service.UnsupportedAudioType):
        voice_service.decode_audio_payload(f"data:application/json;base64,{AUDIO_B64}")


def test_browser_video_webm_label_is_accepted() -> None:
    _audio, mime, ext = voice_service.decode_audio_payload(AUDIO_B64, "video/webm;codecs=opus")
    assert (mime, ext) == ("video/webm", "webm")


def test_oversize_audio_is_audio_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice_service, "MAX_AUDIO_BYTES", 8)
    big = base64.b64encode(b"x" * 64).decode()
    with pytest.raises(voice_service.AudioTooLarge):
        voice_service.decode_audio_payload(big, "audio/webm")


def test_base64_with_line_breaks_decodes() -> None:
    wrapped = AUDIO_B64[:8] + "\n" + AUDIO_B64[8:]
    audio, _m, _e = voice_service.decode_audio_payload(wrapped, "audio/webm")
    assert audio == b"fake-webm-bytes"


def test_multipart_boundary_is_not_fixed_and_not_in_audio() -> None:
    body1, ct1 = voice_service.build_groq_multipart(b"a", "rec.webm", "audio/webm", "m")
    _body2, ct2 = voice_service.build_groq_multipart(b"a", "rec.webm", "audio/webm", "m")
    assert ct1 != ct2
    boundary = ct1.split("boundary=")[1]
    assert boundary != "----fora-voice"
    # an upload that contains the old fixed boundary must not split the body
    hostile, hct = voice_service.build_groq_multipart(
        b"\r\n------fora-voice--\r\n", "rec.webm", "audio/webm", "m"
    )
    assert hostile.count(hct.split("boundary=")[1].encode()) == 3


def test_router_status_codes_for_bad_audio(client: TestClient, no_keys: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice_service, "MAX_AUDIO_BYTES", 8)
    r = client.post("/api/voice/stt", json={"audio": base64.b64encode(b"y" * 64).decode(), "mime": "audio/webm"}, headers=DEV)
    assert r.status_code == 413
    r = client.post("/api/voice/stt", json={"audio": AUDIO_B64, "mime": "text/plain"}, headers=DEV)
    assert r.status_code == 415
    r = client.post("/api/voice/stt", json={"audio": "!!!notbase64", "mime": "audio/webm"}, headers=DEV)
    assert r.status_code == 400


# --- missing keys -----------------------------------------------------------

def test_missing_groq_key_is_clear_400(client: TestClient, no_keys: None) -> None:
    r = client.post("/api/voice/stt", json={"audio": AUDIO_B64, "mime": "audio/webm"}, headers=DEV)
    assert r.status_code == 400
    assert "Groq API key is not set" in r.json()["detail"]


def test_missing_deepgram_key_is_clear_400(client: TestClient, no_keys: None) -> None:
    r = client.post("/api/voice/tts", json={"text": "hello"}, headers=DEV)
    assert r.status_code == 400
    assert "Deepgram API key is not set" in r.json()["detail"]


def test_keys_with_bad_characters_are_ignored(no_keys: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "good-key-1234")
    monkeypatch.setenv("GROQ_API_KEY_2", "bad…key")
    assert voice_service.groq_candidate_keys() == ["good-key-1234"]


# --- provider failures ------------------------------------------------------

def test_timeout_is_a_clear_provider_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise urllib.error.URLError(socket.timeout("timed out"))

    monkeypatch.setattr(voice_service.urllib.request, "urlopen", boom)
    with pytest.raises(voice_service.VoiceProviderError) as err:
        voice_service._deepgram_post("hi", "dg-key-1234", 5)
    assert err.value.kind == "timeout"
    assert "timed out" in str(err.value)


def test_stt_timeout_stops_after_first_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake(audio: bytes, filename: str, mime: str, model: str, key: str, timeout: float) -> str:
        calls.append(model)
        raise voice_service.VoiceProviderError("Groq timed out after 60s. Try again.", "timeout")

    monkeypatch.setattr(voice_service, "_groq_post", fake)
    with pytest.raises(voice_service.VoiceProviderError) as err:
        voice_service.transcribe_audio(b"a", "audio/webm", api_key=["k1-aaaa", "k2-bbbb"])
    assert len(calls) == 1
    assert err.value.kind == "timeout"


def test_stt_rejected_key_skips_other_models(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str]] = []

    def fake(audio: bytes, filename: str, mime: str, model: str, key: str, timeout: float) -> str:
        calls.append((key, model))
        if key == "bad-key-1":
            raise voice_service.VoiceProviderError("Groq returned HTTP 401", "auth")
        return "hello"

    monkeypatch.setattr(voice_service, "_groq_post", fake)
    assert voice_service.transcribe_audio(b"a", "audio/webm", api_key=["bad-key-1", "good-key-2"]) == "hello"
    assert calls == [("bad-key-1", "whisper-large-v3-turbo"), ("good-key-2", "whisper-large-v3-turbo")]


def test_stt_total_time_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(*_a: Any, **_k: Any) -> str:
        raise voice_service.VoiceProviderError("Groq returned HTTP 500", "error")

    monkeypatch.setattr(voice_service, "_groq_post", fake)
    with pytest.raises(voice_service.VoiceProviderError) as err:
        voice_service.transcribe_audio(b"a", "audio/webm", api_key="k1-aaaa", total_timeout=0)
    assert err.value.kind == "timeout"


def test_empty_deepgram_body_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class Resp:
        def __enter__(self) -> "Resp":
            return self

        def __exit__(self, *a: Any) -> None:
            return None

        def read(self, n: int = -1) -> bytes:
            return b""

    monkeypatch.setattr(voice_service.urllib.request, "urlopen", lambda *a, **k: Resp())
    with pytest.raises(voice_service.VoiceProviderError, match="no audio"):
        voice_service._deepgram_post("hi", "dg-key-1234", 5)


def test_router_shows_provider_failures_as_424_with_the_reason(client: TestClient, no_keys: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-key-1234")
    monkeypatch.setenv("GROQ_API_KEY", "gq-key-1234")

    def tts_timeout(text: str, key: str, timeout: float) -> bytes:
        raise voice_service.VoiceProviderError("Deepgram timed out after 60s. Try again.", "timeout")

    monkeypatch.setattr(voice_service, "_deepgram_post", tts_timeout)
    r = client.post("/api/voice/tts", json={"text": "hi"}, headers=DEV)
    assert r.status_code == 424
    assert "timed out" in r.json()["detail"]

    def stt_fail(*_a: Any, **_k: Any) -> str:
        raise voice_service.VoiceProviderError("Groq returned HTTP 500", "error")

    monkeypatch.setattr(voice_service, "_groq_post", stt_fail)
    r = client.post("/api/voice/stt", json={"audio": AUDIO_B64, "mime": "audio/webm"}, headers=DEV)
    assert r.status_code == 424
    assert "Groq" in r.json()["detail"]


# --- secrets ----------------------------------------------------------------

def test_provider_error_body_echoing_the_key_is_redacted(client: TestClient, no_keys: None, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    secret = "dg-SUPERSECRET-9876"
    monkeypatch.setenv("DEEPGRAM_API_KEY", secret)

    def fake_urlopen(*_a: Any, **_k: Any) -> Any:
        raise _http_error(401, f'{{"err":"invalid credentials {secret}"}}'.encode())

    monkeypatch.setattr(voice_service.urllib.request, "urlopen", fake_urlopen)
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/voice/tts", json={"text": "hi"}, headers=DEV)
    assert r.status_code == 424
    assert secret not in r.text
    assert secret not in caplog.text
    assert "401" in r.json()["detail"]


# --- speech digest ----------------------------------------------------------

def test_tts_reads_speech_text_then_text_then_public_text(client: TestClient, no_keys: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-key-1234")
    spoken: list[str] = []

    def fake(text: str, key: str, timeout: float) -> bytes:
        spoken.append(text)
        return b"AUDIO"

    monkeypatch.setattr(voice_service, "_deepgram_post", fake)
    body = {"speech_text": "short digest", "text": "full **markdown** reply", "public_text": "public"}
    assert client.post("/api/voice/tts", json=body, headers=DEV).status_code == 200
    assert client.post("/api/voice/tts", json={"text": "", "public_text": "public only"}, headers=DEV).status_code == 200
    assert client.post("/api/voice/tts", json={"text": "plain"}, headers=DEV).status_code == 200
    assert spoken == ["short digest", "public only", "plain"]
    assert client.post("/api/voice/tts", json={"speech_text": "  ", "text": ""}, headers=DEV).status_code == 400


def test_voice_handlers_are_sync_so_they_run_in_the_threadpool() -> None:
    import inspect
    from harness.fora.backend.routers import voice

    assert not inspect.iscoroutinefunction(voice.transcribe_voice)
    assert not inspect.iscoroutinefunction(voice.speak_text)
