"""Vision runtime record contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .core import ProvenanceMetadata, RUNTIME_SCHEMA_NAMES_V1, _utc_now


@dataclass
class VisionRecord:
    """Durable vision metadata contract."""

    vision_id: str
    kind: str
    title: str
    source: str
    location: str
    preview: str = ""
    description: str = ""
    notes: str = ""
    role: str = "reference"
    thumbnail_ref: str = ""
    tags: List[str] = field(default_factory=list)
    favorite: bool = False
    archived: bool = False
    query_id: Optional[str] = None
    parent_vision_id: Optional[str] = None
    source_file_id: Optional[str] = None
    source_tool_name: str = ""
    project_id: Optional[str] = None
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.storage")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["vision_record"],
            "vision_id": self.vision_id,
            "kind": self.kind,
            "title": self.title,
            "source": self.source,
            "location": self.location,
            "preview": self.preview,
            "description": self.description,
            "notes": self.notes,
            "role": self.role,
            "thumbnail_ref": self.thumbnail_ref,
            "tags": list(self.tags),
            "favorite": bool(self.favorite),
            "archived": bool(self.archived),
            "query_id": self.query_id,
            "parent_vision_id": self.parent_vision_id,
            "source_file_id": self.source_file_id,
            "source_tool_name": self.source_tool_name,
            "project_id": self.project_id,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }

__all__ = ["VisionRecord"]
