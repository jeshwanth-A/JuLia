from __future__ import annotations

import base64
import io
from types import SimpleNamespace
import zipfile

import harness.fora.backend.services.query_attachment_service as attachment_service
from harness.fora.backend.services.query_attachment_service import (
    enrich_query_context_with_attachment_parts,
)
from system.storage.context_store import ContextStore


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


def _runtime_for(store: ContextStore, working_dir):
    return SimpleNamespace(
        tool_manager=SimpleNamespace(
            context_store=store,
            working_dir=working_dir,
        )
    )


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


def test_enrich_query_context_extracts_runtime_file_references(
    monkeypatch,
    tmp_path,
) -> None:
    store = ContextStore(root=tmp_path / "runtime", project_id="project-1")
    referenced_file = store.files_dir / "brief.md"
    referenced_file.write_text("# Brief\nUse the attached file body.", encoding="utf-8")
    record = store.register_file(referenced_file, title="brief.md", source="test")
    monkeypatch.setattr(
        attachment_service,
        "_get_runtime_for_scope",
        lambda user_id, project_id: _runtime_for(store, tmp_path / "work"),
    )

    context = enrich_query_context_with_attachment_parts(
        {
            "user_id": "user-1",
            "project_id": "project-1",
            "attachment_paths": [record.location],
        }
    )

    documents = context["attachment_documents"]
    assert len(documents) == 1
    assert documents[0]["filename"] == "brief.md"
    assert documents[0]["format"] == "text"
    assert documents[0]["source"] == "runtime_file_reference"
    assert documents[0]["reference"] == record.location
    assert "Use the attached file body." in documents[0]["content"]


def test_enrich_query_context_extracts_working_directory_image_references(
    monkeypatch,
    tmp_path,
) -> None:
    store = ContextStore(root=tmp_path / "runtime")
    working_dir = tmp_path / "work"
    working_dir.mkdir()
    image = working_dir / "diagram.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\nmock-diagram")
    monkeypatch.setattr(
        attachment_service,
        "_get_runtime_for_scope",
        lambda user_id, project_id: _runtime_for(store, working_dir),
    )

    context = enrich_query_context_with_attachment_parts(
        {
            "user_id": "user-1",
            "attachment_paths": ["diagram.png"],
        }
    )

    assert context["has_images"] is True
    assert context["image_bytes"] == [b"\x89PNG\r\n\x1a\nmock-diagram"]
    assert "attachment_documents" not in context


def test_enrich_query_context_reports_missing_and_unsupported_attachments() -> None:
    context = enrich_query_context_with_attachment_parts(
        {
            "attachment_parts": [
                {
                    "mime": "application/octet-stream",
                    "filename": "archive.bin",
                    "url": _data_url("application/octet-stream", b"\x00\x01\x02\x03"),
                }
            ],
            "attachment_paths": ["missing.md"],
        }
    )

    assert "attachment_documents" not in context
    annotations = context["attachment_annotations"]
    assert {
        (row["source"], row["reason"], row.get("filename") or row.get("reference"))
        for row in annotations
    } == {
        ("attachment_part", "unsupported_or_binary", "archive.bin"),
        ("runtime_file_reference", "missing_or_out_of_scope", "missing.md"),
    }


def test_enrich_query_context_reports_path_traversal_reference_as_out_of_scope(
    monkeypatch,
    tmp_path,
) -> None:
    store = ContextStore(root=tmp_path / "runtime")
    working_dir = tmp_path / "work"
    working_dir.mkdir()
    (tmp_path / "secret.md").write_text("Do not leak this.", encoding="utf-8")
    monkeypatch.setattr(
        attachment_service,
        "_get_runtime_for_scope",
        lambda user_id, project_id: _runtime_for(store, working_dir),
    )

    context = enrich_query_context_with_attachment_parts(
        {
            "user_id": "user-1",
            "project_id": "project-1",
            "attachment_paths": ["../secret.md"],
        }
    )

    assert "attachment_documents" not in context
    assert context["attachment_annotations"] == [
        {
            "status": "failed",
            "reason": "missing_or_out_of_scope",
            "source": "runtime_file_reference",
            "reference": "../secret.md",
        }
    ]


def test_enrich_query_context_resolves_drawing_mentions(monkeypatch, tmp_path) -> None:
    from harness.fora.backend.services.drawings_service import DrawingsService, mention_token

    service = DrawingsService(tmp_path)
    drawing = service.create_drawing({"name": "Board", "scope": "session", "session_id": "ses-1"})
    monkeypatch.setattr(
        "harness.fora.backend.services.drawings_service.DrawingsService",
        lambda: service,
    )

    context = enrich_query_context_with_attachment_parts(
        {"attachment_paths": [mention_token(drawing.id)]}
    )

    assert context["has_images"] is True
    assert len(context["image_bytes"]) == 1
    assert context["image_bytes"][0].startswith(b"\x89PNG")


def test_enrich_query_context_extracts_audio_attachments() -> None:
    context = enrich_query_context_with_attachment_parts(
        {
            "attachment_parts": [
                {
                    "mime": "audio/wav",
                    "filename": "voice-1.wav",
                    "url": _data_url("audio/wav", b"RIFF....WAVEfmt "),
                },
                {
                    "mime": "audio/webm",
                    "filename": "voice-2.webm",
                    "url": _data_url("audio/webm", b"\x1a\x45\xdf\xa3webm-data"),
                },
            ]
        }
    )

    assert context.get("has_audio") is True
    audio_parts = context.get("audio_parts")
    assert isinstance(audio_parts, list)
    assert len(audio_parts) == 2
    assert audio_parts[0]["filename"] == "voice-1.wav"
    assert audio_parts[0]["format"] == "wav"
    assert audio_parts[1]["filename"] == "voice-2.webm"
    assert audio_parts[1]["format"] == "webm"
