from __future__ import annotations

import base64
import io
import zipfile

from dev.backend.services.query_attachment_service import (
    enrich_query_context_with_attachment_parts,
)


def _data_url(mime: str, raw: bytes) -> str:
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _docx_bytes(*paragraphs: str) -> bytes:
    body = "".join(
        f"<w:p><w:r><w:t>{paragraph}</w:t></w:r></w:p>" for paragraph in paragraphs
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body>"
        "</w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", document_xml)
    return buffer.getvalue()


def test_enrich_query_context_extracts_text_and_image_attachments() -> None:
    context = enrich_query_context_with_attachment_parts(
        {
            "attachment_parts": [
                {
                    "mime": "text/markdown",
                    "filename": "notes.md",
                    "url": _data_url("text/markdown", b"# Notes\nShip the fix."),
                },
                {
                    "mime": "image/png",
                    "filename": "diagram.png",
                    "url": _data_url("image/png", b"\x89PNG\r\n\x1a\nmock-image"),
                },
            ]
        }
    )

    assert context["has_images"] is True
    assert len(context["image_bytes"]) == 1
    documents = context["attachment_documents"]
    assert len(documents) == 1
    assert documents[0]["filename"] == "notes.md"
    assert documents[0]["format"] == "text"
    assert "Ship the fix." in documents[0]["content"]


def test_enrich_query_context_extracts_docx_attachments() -> None:
    context = enrich_query_context_with_attachment_parts(
        {
            "attachment_parts": [
                {
                    "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "filename": "brief.docx",
                    "url": _data_url(
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        _docx_bytes(
                            "Executive summary", "Ship the scoped attachment fix"
                        ),
                    ),
                }
            ]
        }
    )

    documents = context["attachment_documents"]
    assert len(documents) == 1
    assert documents[0]["filename"] == "brief.docx"
    assert documents[0]["format"] == "docx"
    assert "Executive summary" in documents[0]["content"]
    assert "Ship the scoped attachment fix" in documents[0]["content"]


def test_enrich_query_context_extracts_pdf_fallback_text() -> None:
    context = enrich_query_context_with_attachment_parts(
        {
            "attachment_parts": [
                {
                    "mime": "application/pdf",
                    "filename": "report.pdf",
                    "url": _data_url(
                        "application/pdf",
                        b"%PDF-1.4\n1 0 obj\n(Attachment PDF summary)\n%%EOF",
                    ),
                }
            ]
        }
    )

    documents = context["attachment_documents"]
    assert len(documents) == 1
    assert documents[0]["filename"] == "report.pdf"
    assert documents[0]["format"] == "pdf"
    assert "Attachment PDF summary" in documents[0]["content"]
