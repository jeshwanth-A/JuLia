"""File runtime record contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .core import ProvenanceMetadata, RUNTIME_SCHEMA_NAMES_V1, _utc_now


@dataclass
class FileRecord:
    """Durable file metadata contract."""

    file_id: str
    title: str
    location: str
    source: str = "local"
    role: str = "file"
    description: str = ""
    notes: str = ""
    preview: str = ""
    tags: List[str] = field(default_factory=list)
    favorite: bool = False
    archived: bool = False
    media_type: str = ""
    size_bytes: int = 0
    query_id: Optional[str] = None
    related_vision_ids: List[str] = field(default_factory=list)
    source_tool_name: str = ""
    project_id: Optional[str] = None
    storage_mode: str = "managed"
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.storage")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["file_record"],
            "file_id": self.file_id,
            "title": self.title,
            "location": self.location,
            "source": self.source,
            "role": self.role,
            "description": self.description,
            "notes": self.notes,
            "preview": self.preview,
            "tags": list(self.tags),
            "favorite": bool(self.favorite),
            "archived": bool(self.archived),
            "media_type": self.media_type,
            "size_bytes": int(self.size_bytes),
            "query_id": self.query_id,
            "related_vision_ids": list(self.related_vision_ids),
            "source_tool_name": self.source_tool_name,
            "project_id": self.project_id,
            "storage_mode": self.storage_mode,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }

__all__ = ["FileRecord"]
