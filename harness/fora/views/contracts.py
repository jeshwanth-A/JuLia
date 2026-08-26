"""View contracts for definitions, templates, and reset guarantees."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict

from system import ProvenanceMetadata


@dataclass
class ViewDefinition:
    """Contract for a named view with serializable state."""

    view_id: str
    name: str
    view_type: str = "PERSPECTIVE"
    state: Dict[str, Any] = field(default_factory=dict)
    is_base: bool = False
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="views.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "view_id": self.view_id,
            "name": self.name,
            "view_type": self.view_type,
            "state": dict(self.state),
            "is_base": bool(self.is_base),
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class BaseViewTemplate:
    """Protected base template used by view reset operations."""

    template_id: str = "views.base.default"
    name: str = "Base View"
    state: Dict[str, Any] = field(default_factory=dict)
    protected: bool = True
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="views.template.base")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "template_id": self.template_id,
            "name": self.name,
            "state": dict(self.state),
            "protected": bool(self.protected),
            "provenance": self.provenance.to_dict(),
        }


@dataclass(frozen=True)
class ViewResetGuarantees:
    """Contract describing behavior guarantees for view reset actions."""

    reset_view: str = (
        "reset_view restores a view to its last committed template while "
        "preserving manager-level registrations"
    )
    reset_to_base: str = (
        "reset_to_base restores the active view state from BaseViewTemplate and "
        "does not mutate protected base templates"
    )

    def to_dict(self) -> Dict[str, str]:
        return {
            "reset_view": self.reset_view,
            "reset_to_base": self.reset_to_base,
        }


RESET_GUARANTEES = ViewResetGuarantees()


__all__ = [
    "BaseViewTemplate",
    "RESET_GUARANTEES",
    "ViewDefinition",
    "ViewResetGuarantees",
]
