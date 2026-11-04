"""Fora voice: Groq STT in, Deepgram Aura TTS out.

Keys come from Fora settings (``plugin.providers.groq/deepgram.api_key``)
with env fallback. STT cleaning mirrors ``workspace/tools/voicetype``.
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Tuple

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
DEFAULT_GROQ_STT_MODEL = "whisper-large-v3-turbo"
GROQ_STT_MODELS = (
    "whisper-large-v3-turbo",
    "whisper-large-v3",
    "distil-whisper-large-v3-en",
)
SUPPORTED_GROQ_STT_MODELS = GROQ_STT_MODELS
DEEPGRAM_TTS_URL = "https://api.deepgram.com/v1/speak"
DEEPGRAM_TTS_MODEL = "aura-2-delia-en"
DEEPGRAM_TTS_SPEED = "1"
MAX_AUDIO_BYTES = 12 * 1024 * 1024
MAX_TTS_CHARS = 2000
MAX_TTS_BYTES = 16 * 1024 * 1024

SILENCE_HALLUCINATIONS = {
    "thank you", "thank you.", "thank you very much.", "thank you very much",
    "thank you for watching", "thank you for watching.", "thanks for watching",
    "thanks for watching.", "you", "you.", "bye", "bye.", "subtitles by",
    "subtitles by.", "so", "so.",
}

_MIME_TO_EXT = {
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "mp4",
    "audio/ogg": "ogg",
    "audio/flac": "flac",
    "audio/aac": "aac",
}


def clean_transcribed_text(text: Any) -> str:
    if not text:
        return ""
    cleaned = str(text).strip()
    normalized = cleaned.lower().strip(" .!?,:;\"'")
    if normalized in SILENCE_HALLUCINATIONS:
        return ""
    return cleaned


def ext_for_mime(mime: str) -> str:
    return _MIME_TO_EXT.get(str(mime or "").strip().lower().split(";")[0], "webm")


def decode_audio_payload(data: Any, mime: Any = "") -> Tuple[bytes, str, str]:
    """Accept a base64 blob or data-URL. Returns (bytes, mime, ext)."""
    raw = str(data or "").strip()
    if not raw:
        raise ValueError("No audio received.")
    resolved_mime = str(mime or "").strip().split(";")[0].lower()
    if raw.startswith("data:"):
        header, _, encoded = raw.partition(",")
        if not encoded:
            raise ValueError("Audio data-URL has no payload.")
        for token in header[5:].split(";"):
            if token.startswith("audio/"):
                resolved_mime = token.lower()
        raw = encoded
    if len(raw) > (MAX_AUDIO_BYTES * 4) // 3 + 8:
        raise ValueError("Recording is too long — keep it under ~2 minutes.")
    try:
        audio = base64.b64decode(raw, validate=True)
    except Exception:
        raise ValueError("Audio is not valid base64.") from None
    if not audio:
        raise ValueError("No audio received.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Recording is too long — keep it under ~2 minutes.")
    if not resolved_mime:
        resolved_mime = "audio/webm"
    return audio, resolved_mime, ext_for_mime(resolved_mime)


def build_groq_multipart(
    audio: bytes, filename: str, mime: str, model: str
) -> Tuple[bytes, str]:
    boundary = "----fora-voice"
    if any(ch in f"{model}{mime}{filename}" for ch in "\r\n\0"):
        raise ValueError("Invalid multipart field value.")
    head = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"{model}\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    return head + audio + tail, f"multipart/form-data; boundary={boundary}"


def _groq_post(
    audio: bytes, filename: str, mime: str, model: str, api_key: str,
    timeout: float,
) -> str:
    body, content_type = build_groq_multipart(audio, filename, mime, model)
    req = urllib.request.Request(
        GROQ_STT_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": content_type,
            "User-Agent": "fora-voice/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw_body = response.read()
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            detail = ""
        raise RuntimeError(f"HTTP {exc.code} {detail}".strip()) from exc
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError(str(exc)) from exc
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"invalid JSON from Groq: {exc}") from exc
    text = payload.get("text", "") if isinstance(payload, dict) else ""
    return clean_transcribed_text(text)


VOICETYPE_GROQ_KEY_PATHS = (
    "/mnt/data/workspace/tools/voicetype/.groq_key",
    "~/.local/share/leela/.groq_key",
)
VOICETYPE_DEEPGRAM_KEY_PATHS = (
    "/mnt/data/workspace/tools/voicetype/.deepgram_key",
    "/mnt/data/workspace/tools/voicetype/.deepgram_key2",
    "~/.local/share/leela/.deepgram_key",
)
VOICETYPE_OPENROUTER_KEY_PATHS = VOICETYPE_DEEPGRAM_KEY_PATHS


def _read_file_key(paths: Tuple[str, ...]) -> str:
    for raw in paths:
        try:
            expanded = os.path.expanduser(raw)
            if os.path.isfile(expanded):
                with open(expanded, "r", encoding="utf-8") as f:
                    val = f.read().strip()
                    if val:
                        return val
        except Exception:
            pass
    return ""


def _extract_bashrc_keys(var_names: Tuple[str, ...]) -> list[str]:
    """Fallback: read exported keys from ~/.bashrc if process env was not inherited."""
    results: list[str] = []
    bashrc = os.path.expanduser("~/.bashrc")
    try:
        if os.path.isfile(bashrc):
            with open(bashrc, "r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped.startswith("export "):
                        stripped = stripped[7:].strip()
                    for name in var_names:
                        if stripped.startswith(f"{name}=") or stripped.startswith(f"{name} ="):
                            _, _, val = stripped.partition("=")
                            cleaned = val.strip().strip("\"'")
                            if cleaned and not cleaned.startswith("$") and cleaned not in results:
                                results.append(cleaned)
    except Exception:
        pass
    return results


def deepgram_candidate_keys(
    settings: Any = None,
    primary_key: Any = "",
) -> list[str]:
    """Gather unique Deepgram keys (settings, env, voicetype file)."""
    candidates: list[str] = []

    def _add(k: Any) -> None:
        if isinstance(k, (list, tuple, set)):
            for item in k:
                _add(item)
            return
        token = str(k or "").strip().strip("\"'")
        if token and token not in candidates and not token.startswith("$"):
            candidates.append(token)

    _add(primary_key)

    if isinstance(settings, dict):
        plugin = settings.get("plugin")
        if isinstance(plugin, dict):
            providers = plugin.get("providers")
            if isinstance(providers, dict):
                deepgram = providers.get("deepgram")
                if isinstance(deepgram, dict):
                    _add(deepgram.get("api_key"))

    for env_name in (
        "DEEPGRAM_API_KEY",
        "DEEPGRAM_API_KEY_2",
        "DEEPGRAM_KEY",
    ):
        _add(os.getenv(env_name))

    for path in VOICETYPE_DEEPGRAM_KEY_PATHS:
        _add(_read_file_key((path,)))

    _add(_extract_bashrc_keys(("DEEPGRAM_API_KEY", "DEEPGRAM_API_KEY_2", "DEEPGRAM_KEY")))
    return candidates


def openrouter_candidate_keys(
    settings: Any = None,
    primary_key: Any = "",
) -> list[str]:
    """TTS keys — Deepgram. Name kept so older callers still resolve."""
    return deepgram_candidate_keys(settings=settings, primary_key=primary_key)


def groq_candidate_keys(
    settings: Any = None,
    primary_key: Any = "",
) -> list[str]:
    """Gather all unique non-empty candidate Groq keys in priority order."""
    candidates: list[str] = []

    def _add(k: Any) -> None:
        if isinstance(k, (list, tuple, set)):
            for item in k:
                _add(item)
            return
        token = str(k or "").strip().strip("\"'")
        if token and token not in candidates and not token.startswith("$"):
            candidates.append(token)

    _add(primary_key)

    if isinstance(settings, dict):
        plugin = settings.get("plugin")
        if isinstance(plugin, dict):
            providers = plugin.get("providers")
            if isinstance(providers, dict):
                groq = providers.get("groq")
                if isinstance(groq, dict):
                    _add(groq.get("api_key"))

    for env_name in ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_KEY"):
        _add(os.getenv(env_name))

    for path in VOICETYPE_GROQ_KEY_PATHS:
        _add(_read_file_key((path,)))

    _add(_extract_bashrc_keys(("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_KEY")))
    return candidates


def transcribe_audio(
    audio: bytes,
    mime: str,
    api_key: Any = "",
    requested_model: str = "",
    timeout: float = 60,
    settings: Any = None,
) -> str:
    """Groq STT with model selection, candidate key rotation, and fallbacks."""
    candidates = groq_candidate_keys(settings=settings, primary_key=api_key)
    if not candidates:
        raise ValueError("Groq API key is not set.")
    filename = f"rec.{ext_for_mime(mime)}"
    models_to_try: list[str] = []
    cleaned_requested = str(requested_model or "").strip()
    if cleaned_requested in SUPPORTED_GROQ_STT_MODELS:
        models_to_try.append(cleaned_requested)
    for model in GROQ_STT_MODELS:
        if model not in models_to_try:
            models_to_try.append(model)

    errors: list[str] = []
    for key_idx, key in enumerate(candidates):
        for model in models_to_try:
            try:
                return _groq_post(audio, filename, mime, model, key, timeout)
            except RuntimeError as exc:
                errors.append(f"key #{key_idx+1}/{model}: {exc}")
    raise RuntimeError("Groq transcription failed — " + " | ".join(errors))


def truncate_for_tts(text: Any) -> Tuple[str, bool]:
    cleaned = str(text or "").strip()
    if len(cleaned) <= MAX_TTS_CHARS:
        return cleaned, False
    cut = max(
        cleaned.rfind(". ", 0, MAX_TTS_CHARS),
        cleaned.rfind("! ", 0, MAX_TTS_CHARS),
        cleaned.rfind("? ", 0, MAX_TTS_CHARS),
        cleaned.rfind("\n", 0, MAX_TTS_CHARS),
    )
    if cut < MAX_TTS_CHARS // 2:
        cut = MAX_TTS_CHARS
    else:
        cut += 1
    return cleaned[:cut].strip(), True


def _deepgram_post(text: str, api_key: str, timeout: float) -> bytes:
    url = f"{DEEPGRAM_TTS_URL}?model={DEEPGRAM_TTS_MODEL}&speed={DEEPGRAM_TTS_SPEED}"
    req = urllib.request.Request(
        url,
        data=text.encode("utf-8"),
        headers={
            "Authorization": f"Token {api_key}",
            "Content-Type": "text/plain",
            "User-Agent": "fora-voice/1.0",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read(MAX_TTS_BYTES + 1)
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            detail = ""
        raise RuntimeError(f"HTTP {exc.code} {detail}".strip()) from exc
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError(str(exc)) from exc
    if len(body) > MAX_TTS_BYTES:
        raise RuntimeError("Deepgram audio response too large")
    return body


def _openrouter_post(text: str, api_key: str, timeout: float) -> bytes:
    """TTS POST — Deepgram. Name kept for tests that patch this symbol."""
    return _deepgram_post(text, api_key, timeout)


def synthesize_speech(
    text: Any,
    api_key: Any = "",
    timeout: float = 60,
    settings: Any = None,
) -> Tuple[bytes, str, bool]:
    """Deepgram Aura TTS with candidate key rotation. Returns (audio, mime, truncated)."""
    candidates = deepgram_candidate_keys(settings=settings, primary_key=api_key)
    if not candidates:
        raise ValueError("Deepgram API key is not set.")
    spoken, truncated = truncate_for_tts(text)
    if not spoken:
        raise ValueError("No text to speak.")

    errors: list[str] = []
    for idx, key in enumerate(candidates):
        try:
            audio = _deepgram_post(spoken, key, timeout)
            return audio, "audio/mpeg", truncated
        except RuntimeError as exc:
            errors.append(f"key #{idx+1}: {exc}")

    raise RuntimeError("Deepgram speech synthesis failed — " + " | ".join(errors))


def voice_settings(settings: Any) -> Tuple[str, str, str]:
    """(groq_key, deepgram_key, stt_model) from settings, env, or workspace fallback."""
    loop: Dict[str, Any] = {}
    if isinstance(settings, dict):
        plugin = settings.get("plugin")
        if isinstance(plugin, dict):
            maybe_loop = plugin.get("loop")
            if isinstance(maybe_loop, dict):
                loop = maybe_loop

    groq_keys = groq_candidate_keys(settings=settings)
    deepgram_keys = deepgram_candidate_keys(settings=settings)

    groq_key = groq_keys[0] if groq_keys else ""
    deepgram_key = deepgram_keys[0] if deepgram_keys else ""
    stt_model = str(loop.get("stt_model") or "").strip() or DEFAULT_GROQ_STT_MODEL
    return groq_key, deepgram_key, stt_model


def voice_api_keys(settings: Any) -> Tuple[str, str]:
    """(groq_key, deepgram_key)."""
    groq_key, deepgram_key, _ = voice_settings(settings)
    return groq_key, deepgram_key
