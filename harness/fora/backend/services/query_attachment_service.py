"""Attachment decoding helpers for Forge queries."""

from __future__ import annotations

import base64
import codecs
import io
import mimetypes
import re
import zipfile
try:
    from defusedxml import ElementTree as ET
except ImportError:
    ET = None  # type: ignore[assignment]
from itertools import islice
from pathlib import Path
from typing import Any, Dict, Tuple
from urllib.parse import unquote_to_bytes

from system.storage.context_store import ContextStore


_DATA_URL_RE = re.compile(
    r"^data:(?P<mime>[^;,]+)?(?P<params>(?:;[^;,]+)*),(?P<data>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_PRINTABLE_RE = re.compile(rb"[\x20-\x7e]{4,}")
_WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
_AUDIO_EXTENSIONS = {".wav", ".wave", ".mp3", ".ogg", ".webm", ".m4a", ".aac", ".flac", ".opus"}
_AUDIO_MIME_TYPES = {
    "audio/wav",
    "audio/wave",
    "audio/x-wav",
    "audio/mp3",
    "audio/mpeg",
    "audio/ogg",
    "audio/webm",
    "audio/m4a",
    "audio/x-m4a",
    "audio/aac",
    "audio/flac",
    "audio/opus",
}
_TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".csv",
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".java",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hpp",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".swift",
    ".kt",
    ".kts",
    ".cs",
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
    ".sql",
    ".html",
    ".htm",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".json",
    ".xml",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
}
_TEXT_MIME_TYPES = {
    "application/json",
    "application/xml",
    "application/x-sh",
    "application/x-httpd-php",
    "text/markdown",
    "text/csv",
    "text/x-python",
    "text/x-java-source",
    "text/x-c",
    "text/x-c++",
    "text/x-go",
    "text/x-rust",
    "text/x-ruby",
    "text/x-php",
    "text/x-swift",
    "text/x-kotlin",
    "text/x-shellscript",
    "text/x-script.python",
    "text/x-script.zsh",
    "text/css",
    "text/html",
    "text/xml",
}

_PDF_MIME = "application/pdf"
_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_MAX_ATTACHMENT_PARTS = 32
_MAX_REFERENCE_ATTACHMENT_BYTES = 8 * 1024 * 1024
_MAX_TEXT_CHARS_PER_FILE = 12000
_MAX_TOTAL_TEXT_CHARS = 32000
_MAX_DATA_URL_CHARS = _MAX_REFERENCE_ATTACHMENT_BYTES * 4 // 3 + 128
_MAX_DOCX_XML_BYTES = 8 * 1024 * 1024
_MAX_PDF_PAGES = 200


def _normalize_scope_token(value: Any) -> str | None:
    token = str(value or "").strip()
    return token or None


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if not isinstance(value, list):
        return []
    return [str(item or "").strip() for item in value if str(item or "").strip()]


def _dedupe_preserving_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    rows: list[str] = []
    for value in values:
        token = _clean_reference_token(value)
        key = token.lower().replace("\\", "/")
        if not token or key in seen:
            continue
        seen.add(key)
        rows.append(token)
    return rows


def _clean_reference_token(value: Any) -> str:
    return (
        str(value or "")
        .strip()
        .removeprefix("@")
        .strip()
        .strip('"')
        .strip()
    )


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _normalize_text(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")


def _truncate_text(value: str, limit: int) -> Tuple[str, bool]:
    cleaned = _normalize_text(value).strip()
    if len(cleaned) <= limit:
        return cleaned, False
    return cleaned[:limit].rstrip() + "\n...", True


def _attachment_extension(filename: str) -> str:
    token = str(filename or "").strip().lower()
    if "." not in token:
        return ""
    return "." + token.rsplit(".", 1)[-1]


def _decode_data_url(url: str, supplied_mime: str) -> Tuple[str, bytes]:
    cleaned_url = str(url or "").strip()
    if len(cleaned_url) > _MAX_DATA_URL_CHARS:
        return supplied_mime, b""
    match = _DATA_URL_RE.match(cleaned_url)
    if not match:
        return supplied_mime, b""
    mime = str(supplied_mime or match.group("mime") or "").strip().lower()
    params = str(match.group("params") or "")
    payload = str(match.group("data") or "")
    try:
        if ";base64" in params.lower():
            if len(payload) * 3 // 4 > _MAX_REFERENCE_ATTACHMENT_BYTES:
                return mime, b""
            return mime, base64.b64decode(payload, validate=False)
        if len(payload) > _MAX_REFERENCE_ATTACHMENT_BYTES:
            return mime, b""
        return mime, unquote_to_bytes(payload)
    except (ValueError, TypeError):
        return mime, b""


def _extract_printable_text(raw: bytes) -> str:
    chunks = _PRINTABLE_RE.findall(raw)
    return "\n".join(chunk.decode("ascii", errors="ignore") for chunk in chunks[:500])


def _is_image_attachment(mime: str, extension: str) -> bool:
    return mime.startswith("image/") or extension in _IMAGE_EXTENSIONS


def _is_audio_attachment(mime: str, extension: str) -> bool:
    return (
        mime.startswith("audio/")
        or mime in _AUDIO_MIME_TYPES
        or extension in _AUDIO_EXTENSIONS
    )


def _is_pdf_attachment(mime: str, extension: str) -> bool:
    return mime == _PDF_MIME or extension == ".pdf"


def _is_docx_attachment(mime: str, extension: str) -> bool:
    return mime == _DOCX_MIME or extension == ".docx"


def _is_text_attachment(mime: str, extension: str) -> bool:
    return (
        mime.startswith("text/")
        or mime in _TEXT_MIME_TYPES
        or extension in _TEXT_EXTENSIONS
    )


def _extract_text_attachment(raw: bytes) -> str:
    if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _extract_pdf_text(raw: bytes) -> str:
    reader = None
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
    except ImportError:
        try:
            from PyPDF2 import PdfReader as LegacyPdfReader  # type: ignore[import-untyped]

            reader = LegacyPdfReader(io.BytesIO(raw))
        except ImportError:
            reader = None
        except Exception:
            reader = None
    except Exception:
        reader = None

    if reader is not None:
        pages_text: list[str] = []
        try:
            pages = list(islice(reader.pages, _MAX_PDF_PAGES))
        except Exception:
            pages = []
        for index, page in enumerate(pages):
            try:
                text = page.extract_text() or ""
            except Exception:
                text = f"[Page {index + 1}: text extraction failed]"
            if text.strip():
                pages_text.append(f"--- Page {index + 1} ---\n{text}")
        if pages_text:
            return "\n\n".join(pages_text)

    return _extract_printable_text(raw)


def _extract_docx_section_text(raw: bytes) -> str:
    if ET is None:
        return ""
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError):
        return ""

    paragraphs: list[str] = []
    for paragraph in root.findall(".//w:p", _WORD_NS):
        parts: list[str] = []
        for node in paragraph.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag == "t" and node.text:
                parts.append(node.text)
            elif tag == "tab":
                parts.append("\t")
            elif tag in {"br", "cr"}:
                parts.append("\n")
        text = "".join(parts).strip()
        if text:
            paragraphs.append(text)
    return "\n\n".join(paragraphs)


def _extract_docx_text(raw: bytes) -> str:
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
        xml_names = [
            name
            for name in archive.namelist()
            if name == "word/document.xml"
            or name == "word/footnotes.xml"
            or name == "word/endnotes.xml"
            or name.startswith("word/header")
            or name.startswith("word/footer")
        ]
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        return ""
    sections: list[str] = []
    for name in sorted(xml_names):
        try:
            if archive.getinfo(name).file_size > _MAX_DOCX_XML_BYTES:
                continue
            with archive.open(name) as handle:
                raw_xml = handle.read(_MAX_DOCX_XML_BYTES + 1)
            if len(raw_xml) > _MAX_DOCX_XML_BYTES:
                continue
        except (KeyError, OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            continue
        section_text = _extract_docx_section_text(raw_xml)
        if not section_text:
            continue
        label = name.removeprefix("word/").removesuffix(".xml")
        sections.append(f"--- {label} ---\n{section_text}")
    return "\n\n".join(sections)


def _get_runtime_for_scope(user_id: str | None, project_id: str | None) -> Any:
    from harness.fora.backend.runtime import get_runtime

    try:
        return get_runtime(user_id=user_id, project_id=project_id)
    except TypeError as exc:
        detail = str(exc)
        if "unexpected keyword" not in detail and "positional argument" not in detail:
            raise
        if user_id is not None or project_id is not None:
            raise
        return get_runtime()


def _runtime_reference_scope(
    context: Dict[str, Any],
) -> tuple[ContextStore | None, Path | None]:
    user_id = _normalize_scope_token(context.get("user_id"))
    project_id = _normalize_scope_token(context.get("project_id"))
    try:
        runtime = _get_runtime_for_scope(user_id, project_id)
    except Exception:
        return None, None

    manager = getattr(runtime, "tool_manager", None)
    base_store = getattr(manager, "context_store", None)
    store: ContextStore | None = None
    if isinstance(base_store, ContextStore):
        if _normalize_scope_token(getattr(base_store, "project_id", None)) == project_id:
            store = base_store
        else:
            try:
                store = ContextStore(root=base_store.root, project_id=project_id)
            except Exception:
                store = None

    raw_working_dir = (
        getattr(manager, "working_dir", None)
        or getattr(runtime, "workspace_root", None)
    )
    working_dir: Path | None = None
    if raw_working_dir is not None:
        try:
            working_dir = Path(raw_working_dir).resolve()
        except (OSError, RuntimeError, ValueError):
            working_dir = None
    return store, working_dir


def _file_record_candidates(record: Any) -> set[str]:
    values = {
        str(getattr(record, "file_id", "") or ""),
        str(getattr(record, "title", "") or ""),
        str(getattr(record, "location", "") or ""),
    }
    location_name = Path(str(getattr(record, "location", "") or "")).name
    if location_name:
        values.add(location_name)
    return {value.strip().replace("\\", "/").lower() for value in values if value.strip()}


def _find_file_record(store: ContextStore, token: str) -> Any | None:
    cleaned = _clean_reference_token(token)
    if not cleaned:
        return None
    record = store.get_file_record(cleaned) or store.get_file_record_by_location(cleaned)
    if record is not None:
        return record

    normalized = cleaned.replace("\\", "/").lower()
    matches = [
        item
        for item in store.get_files()
        if normalized in _file_record_candidates(item)
    ]
    return matches[0] if len(matches) == 1 else None


def _resolve_path_under_root(token: str, root: Path | None) -> Path | None:
    if root is None:
        return None
    cleaned = _clean_reference_token(token)
    if not cleaned:
        return None
    try:
        boundary = root.resolve()
        candidate = Path(cleaned).expanduser()
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (boundary / candidate).resolve()
        )
    except (OSError, RuntimeError, ValueError):
        return None
    if not _is_relative_to(resolved, boundary):
        return None
    if not resolved.exists() or not resolved.is_file():
        return None
    return resolved


def _reference_payload_from_path(
    path: Path,
    *,
    filename: str = "",
    media_type: str = "",
) -> Dict[str, Any] | None:
    display_name = str(filename or path.name).strip() or path.name
    guessed_mime, _encoding = mimetypes.guess_type(str(path))
    mime = str(media_type or guessed_mime or "").strip().lower()
    extension = _attachment_extension(display_name or path.name)
    try:
        size_bytes = int(path.stat().st_size)
    except OSError:
        return None

    is_text_like = (
        _is_text_attachment(mime, extension)
        or _is_pdf_attachment(mime, extension)
        or _is_docx_attachment(mime, extension)
    )
    if size_bytes > _MAX_REFERENCE_ATTACHMENT_BYTES and not is_text_like:
        return None

    try:
        with path.open("rb") as handle:
            raw = handle.read(_MAX_REFERENCE_ATTACHMENT_BYTES + 1)
    except OSError:
        return None

    truncated = len(raw) > _MAX_REFERENCE_ATTACHMENT_BYTES
    if truncated:
        raw = raw[:_MAX_REFERENCE_ATTACHMENT_BYTES]
    if not raw:
        return None
    return {
        "filename": display_name,
        "media_type": mime,
        "raw": raw,
        "truncated": truncated,
    }


def _resolve_drawing_reference(token: str) -> Dict[str, Any] | None:
    try:
        from harness.fora.backend.services.drawings_service import (
            DrawingNotFoundError,
            DrawingsService,
            parse_mention_token,
        )
    except Exception:
        return None
    drawing_id = parse_mention_token(token)
    if not drawing_id:
        return None
    try:
        service = DrawingsService()
        record = service.get_drawing(drawing_id)
        raw = service.preview_png(record.id)
    except (DrawingNotFoundError, OSError, ValueError):
        return None
    return {
        "raw": raw,
        "filename": f"{record.name or record.id}.png",
        "media_type": "image/png",
        "truncated": False,
    }


def _resolve_reference_payload(
    token: str,
    *,
    store: ContextStore | None,
    working_dir: Path | None,
) -> Dict[str, Any] | None:
    drawing = _resolve_drawing_reference(token)
    if drawing is not None:
        return drawing
    if store is not None:
        record = _find_file_record(store, token)
        if record is not None:
            resolved = store.resolve_file_location(record)
            if resolved is not None:
                return _reference_payload_from_path(
                    Path(resolved),
                    filename=(
                        str(getattr(record, "title", "") or "").strip()
                        or Path(str(getattr(record, "location", "") or "")).name
                    ),
                    media_type=str(getattr(record, "media_type", "") or ""),
                )

        for root in (store.storage_root, store.root):
            resolved = _resolve_path_under_root(token, Path(root))
            if resolved is not None:
                return _reference_payload_from_path(resolved)

    resolved = _resolve_path_under_root(token, working_dir)
    if resolved is not None:
        return _reference_payload_from_path(resolved)
    return None


def _append_attachment_payload(
    *,
    raw: bytes,
    filename: str,
    media_type: str,
    image_bytes: list[bytes],
    audio_parts: list[Dict[str, Any]],
    attachment_documents: list[Dict[str, Any]],
    total_chars: int,
    source: str = "",
    reference: str = "",
    force_truncated: bool = False,
) -> tuple[int, bool]:
    extension = _attachment_extension(filename)
    effective_mime = str(media_type or "").strip().lower()

    if _is_image_attachment(effective_mime, extension):
        image_bytes.append(raw)
        return total_chars, True

    if _is_audio_attachment(effective_mime, extension):
        fmt = extension.lstrip(".") or "wav"
        if "wav" in effective_mime:
            fmt = "wav"
        elif "webm" in effective_mime:
            fmt = "webm"
        elif "mp3" in effective_mime or "mpeg" in effective_mime:
            fmt = "mp3"
        elif "ogg" in effective_mime:
            fmt = "ogg"
        elif "m4a" in effective_mime or "mp4" in effective_mime:
            fmt = "m4a"
        elif "flac" in effective_mime:
            fmt = "flac"
        elif "aac" in effective_mime:
            fmt = "aac"

        audio_parts.append({
            "filename": filename,
            "media_type": effective_mime or f"audio/{fmt}",
            "format": fmt,
            "base64": base64.b64encode(raw).decode("ascii"),
        })
        return total_chars, True

    if total_chars >= _MAX_TOTAL_TEXT_CHARS:
        return total_chars, False

    if _is_pdf_attachment(effective_mime, extension):
        extracted = _extract_pdf_text(raw)
        file_format = "pdf"
    elif _is_docx_attachment(effective_mime, extension):
        extracted = _extract_docx_text(raw)
        file_format = "docx"
    elif _is_text_attachment(effective_mime, extension):
        extracted = _extract_text_attachment(raw)
        file_format = "text"
    else:
        return total_chars, False

    if not extracted.strip():
        return total_chars, False

    remaining = max(0, _MAX_TOTAL_TEXT_CHARS - total_chars)
    content, truncated = _truncate_text(
        extracted, min(_MAX_TEXT_CHARS_PER_FILE, remaining)
    )
    if not content:
        return total_chars, False

    document: Dict[str, Any] = {
        "filename": filename,
        "media_type": effective_mime,
        "format": file_format,
        "content": content,
        "truncated": bool(truncated or force_truncated),
    }
    if source:
        document["source"] = source
    if reference:
        document["reference"] = reference
    attachment_documents.append(document)
    return total_chars + len(content), True


def _append_attachment_annotation(
    annotations: list[Dict[str, Any]],
    *,
    status: str,
    reason: str,
    source: str,
    reference: str = "",
    filename: str = "",
    media_type: str = "",
) -> None:
    row: Dict[str, Any] = {
        "status": status,
        "reason": reason,
        "source": source,
    }
    if reference:
        row["reference"] = reference
    if filename:
        row["filename"] = filename
    if media_type:
        row["media_type"] = media_type
    annotations.append(row)


def enrich_query_context_with_attachment_parts(
    context_payload: Dict[str, Any] | None,
) -> Dict[str, Any]:
    context = dict(context_payload or {})
    raw_parts = context.get("attachment_parts")

    image_bytes = [
        bytes(blob)
        for blob in list(context.get("image_bytes") or [])
        if isinstance(blob, (bytes, bytearray))
    ]
    audio_parts: list[Dict[str, Any]] = [
        dict(item)
        for item in list(context.get("audio_parts") or [])
        if isinstance(item, dict)
    ]
    attachment_documents: list[Dict[str, Any]] = [
        dict(item)
        for item in list(context.get("attachment_documents") or [])
        if isinstance(item, dict)
    ]
    attachment_annotations: list[Dict[str, Any]] = [
        dict(item)
        for item in list(context.get("attachment_annotations") or [])
        if isinstance(item, dict)
    ]
    total_chars = sum(
        len(str(item.get("content", "") or ""))
        for item in attachment_documents
    )
    direct_attachment_names: set[str] = set()

    if isinstance(raw_parts, list):
        for index, candidate in enumerate(raw_parts[:_MAX_ATTACHMENT_PARTS]):
            if not isinstance(candidate, dict):
                continue
            supplied_mime = str(candidate.get("mime", "") or "").strip().lower()
            filename = (
                str(candidate.get("filename", "") or "").strip()
                or f"attachment-{index + 1}"
            )
            direct_attachment_names.add(filename.lower())
            mime, raw = _decode_data_url(
                str(candidate.get("url", "") or ""), supplied_mime
            )
            if not raw:
                _append_attachment_annotation(
                    attachment_annotations,
                    status="failed",
                    reason="empty_or_invalid_data_url",
                    source="attachment_part",
                    filename=filename,
                    media_type=supplied_mime,
                )
                continue
            total_chars, included = _append_attachment_payload(
                raw=raw,
                filename=filename,
                media_type=mime or supplied_mime,
                image_bytes=image_bytes,
                audio_parts=audio_parts,
                attachment_documents=attachment_documents,
                total_chars=total_chars,
            )
            if not included:
                _append_attachment_annotation(
                    attachment_annotations,
                    status="failed",
                    reason="unsupported_or_binary",
                    source="attachment_part",
                    filename=filename,
                    media_type=mime or supplied_mime,
                )

    reference_tokens = _dedupe_preserving_order(_string_list(context.get("attachment_paths")))
    if reference_tokens:
        store, working_dir = _runtime_reference_scope(context)
        for token in reference_tokens[:_MAX_ATTACHMENT_PARTS]:
            if token.lower() in direct_attachment_names:
                continue
            payload = _resolve_reference_payload(
                token,
                store=store,
                working_dir=working_dir,
            )
            if not payload:
                _append_attachment_annotation(
                    attachment_annotations,
                    status="failed",
                    reason="missing_or_out_of_scope",
                    source="runtime_file_reference",
                    reference=token,
                )
                continue
            total_chars, included = _append_attachment_payload(
                raw=bytes(payload["raw"]),
                filename=str(payload["filename"]),
                media_type=str(payload.get("media_type", "") or ""),
                image_bytes=image_bytes,
                audio_parts=audio_parts,
                attachment_documents=attachment_documents,
                total_chars=total_chars,
                source="runtime_file_reference",
                reference=token,
                force_truncated=bool(payload.get("truncated")),
            )
            if not included:
                _append_attachment_annotation(
                    attachment_annotations,
                    status="failed",
                    reason="unsupported_or_binary",
                    source="runtime_file_reference",
                    reference=token,
                    filename=str(payload["filename"]),
                    media_type=str(payload.get("media_type", "") or ""),
                )

    if image_bytes:
        context["image_bytes"] = image_bytes
        context["has_images"] = True
    if audio_parts:
        context["audio_parts"] = audio_parts
        context["has_audio"] = True
    if attachment_documents:
        context["attachment_documents"] = attachment_documents
    if attachment_annotations:
        context["attachment_annotations"] = attachment_annotations
    return context


__all__ = ["enrich_query_context_with_attachment_parts"]
