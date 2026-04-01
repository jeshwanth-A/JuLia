"""Attachment decoding helpers for JuLia agent queries."""

from __future__ import annotations

import base64
import io
import re
import zipfile
from typing import Any, Dict, Tuple
from urllib.parse import unquote_to_bytes
from xml.etree import ElementTree as ET


_DATA_URL_RE = re.compile(
    r"^data:(?P<mime>[^;,]+)?(?P<params>(?:;[^,]+)*?),(?P<data>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_PRINTABLE_RE = re.compile(rb"[\x20-\x7e]{4,}")
_WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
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
_MAX_ATTACHMENT_PARTS = 8
_MAX_TEXT_CHARS_PER_FILE = 12000
_MAX_TOTAL_TEXT_CHARS = 32000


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
    match = _DATA_URL_RE.match(str(url or "").strip())
    if not match:
        return supplied_mime, b""
    mime = str(supplied_mime or match.group("mime") or "").strip().lower()
    params = str(match.group("params") or "")
    payload = str(match.group("data") or "")
    try:
        if ";base64" in params.lower():
            return mime, base64.b64decode(payload, validate=False)
        return mime, unquote_to_bytes(payload)
    except (ValueError, TypeError):
        return mime, b""


def _extract_printable_text(raw: bytes) -> str:
    chunks = _PRINTABLE_RE.findall(raw)
    return "\n".join(chunk.decode("ascii", errors="ignore") for chunk in chunks[:500])


def _is_image_attachment(mime: str, extension: str) -> bool:
    return mime.startswith("image/") or extension in _IMAGE_EXTENSIONS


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
    for encoding in ("utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "latin-1"):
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
        for index, page in enumerate(reader.pages):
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
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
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
    except (OSError, zipfile.BadZipFile):
        return ""

    xml_names = [
        name
        for name in archive.namelist()
        if name == "word/document.xml"
        or name == "word/footnotes.xml"
        or name == "word/endnotes.xml"
        or name.startswith("word/header")
        or name.startswith("word/footer")
    ]
    sections: list[str] = []
    for name in sorted(xml_names):
        try:
            raw_xml = archive.read(name)
        except KeyError:
            continue
        section_text = _extract_docx_section_text(raw_xml)
        if not section_text:
            continue
        label = name.removeprefix("word/").removesuffix(".xml")
        sections.append(f"--- {label} ---\n{section_text}")
    return "\n\n".join(sections)


def enrich_query_context_with_attachment_parts(
    context_payload: Dict[str, Any] | None,
) -> Dict[str, Any]:
    context = dict(context_payload or {})
    raw_parts = context.get("attachment_parts")
    if not isinstance(raw_parts, list) or not raw_parts:
        return context

    image_bytes = [
        bytes(blob)
        for blob in list(context.get("image_bytes") or [])
        if isinstance(blob, (bytes, bytearray))
    ]
    attachment_documents: list[Dict[str, Any]] = []
    total_chars = 0

    for index, candidate in enumerate(raw_parts[:_MAX_ATTACHMENT_PARTS]):
        if not isinstance(candidate, dict):
            continue
        supplied_mime = str(candidate.get("mime", "") or "").strip().lower()
        filename = (
            str(candidate.get("filename", "") or "").strip()
            or f"attachment-{index + 1}"
        )
        mime, raw = _decode_data_url(str(candidate.get("url", "") or ""), supplied_mime)
        if not raw:
            continue

        extension = _attachment_extension(filename)
        effective_mime = mime or supplied_mime

        if _is_image_attachment(effective_mime, extension):
            image_bytes.append(raw)
            continue

        if total_chars >= _MAX_TOTAL_TEXT_CHARS:
            break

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
            continue

        if not extracted.strip():
            continue

        remaining = max(0, _MAX_TOTAL_TEXT_CHARS - total_chars)
        content, truncated = _truncate_text(
            extracted, min(_MAX_TEXT_CHARS_PER_FILE, remaining)
        )
        if not content:
            continue

        attachment_documents.append(
            {
                "filename": filename,
                "media_type": effective_mime,
                "format": file_format,
                "content": content,
                "truncated": truncated,
            }
        )
        total_chars += len(content)

    if image_bytes:
        context["image_bytes"] = image_bytes
        context["has_images"] = True
    if attachment_documents:
        context["attachment_documents"] = attachment_documents
    return context


__all__ = ["enrich_query_context_with_attachment_parts"]
