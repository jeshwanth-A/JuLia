"""JuLia views runtime management."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Dict, List, Optional, Tuple

from system import CapabilityEnvelope
from system.settings.settings_registry import SettingsRegistry

from ..contracts import BaseViewTemplate, ViewDefinition
from ..templates.base import load_base_view_template
from .view_registry import ViewRegistry


PERSISTENT_VIEW_STATE_KEYS = (
    "camera",
    "visible_parts",
    "layout",
    "panels",
    "sidebar",
    "viewport",
    "render",
)
TRANSIENT_VIEW_STATE_KEYS = ("transient",)


def _coerce_float(
    value: Any,
    default: float,
    *,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
) -> float:
    try:
        candidate = float(value)
    except (TypeError, ValueError):
        candidate = float(default)
    if minimum is not None:
        candidate = max(float(minimum), candidate)
    if maximum is not None:
        candidate = min(float(maximum), candidate)
    return candidate


def _coerce_optional_int(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _coerce_view_type(value: Any) -> "ViewType":
    token = str(value or "PERSPECTIVE").strip().upper()
    return ViewType.__members__.get(token, ViewType.PERSPECTIVE)


@dataclass
class ViewLayoutState:
    """Persistent layout state for the current workspace view."""

    mode: str = "split"
    split_ratio: float = 0.5
    compact: bool = False
    focus_panel: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "split_ratio": self.split_ratio,
            "compact": self.compact,
            "focus_panel": self.focus_panel,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ViewLayoutState":
        payload = data if isinstance(data, dict) else {}
        return cls(
            mode=str(payload.get("mode", "split") or "split"),
            split_ratio=_coerce_float(
                payload.get("split_ratio", 0.5),
                0.5,
                minimum=0.1,
                maximum=0.9,
            ),
            compact=bool(payload.get("compact", False)),
            focus_panel=str(payload.get("focus_panel", "") or ""),
        )


@dataclass
class ViewPanelState:
    """Persistent state for a named workspace panel."""

    visible: bool = True
    collapsed: bool = False
    size: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "visible": self.visible,
            "collapsed": self.collapsed,
            "size": self.size,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ViewPanelState":
        payload = data if isinstance(data, dict) else {}
        return cls(
            visible=bool(payload.get("visible", True)),
            collapsed=bool(payload.get("collapsed", False)),
            size=_coerce_optional_int(payload.get("size")),
        )


@dataclass
class ViewSidebarState:
    """Persistent sidebar state tied to the active view."""

    active_tab: str = "visions"
    pinned: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "active_tab": self.active_tab,
            "pinned": self.pinned,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ViewSidebarState":
        payload = data if isinstance(data, dict) else {}
        return cls(
            active_tab=str(payload.get("active_tab", "visions") or "visions"),
            pinned=bool(payload.get("pinned", True)),
        )


@dataclass
class ViewViewportState:
    """Persistent viewport presentation state."""

    show_grid: bool = False
    highlight_selection: bool = True
    fit_mode: str = "manual"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "show_grid": self.show_grid,
            "highlight_selection": self.highlight_selection,
            "fit_mode": self.fit_mode,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ViewViewportState":
        payload = data if isinstance(data, dict) else {}
        return cls(
            show_grid=bool(payload.get("show_grid", False)),
            highlight_selection=bool(payload.get("highlight_selection", True)),
            fit_mode=str(payload.get("fit_mode", "manual") or "manual"),
        )


@dataclass
class ViewRenderState:
    """Persistent render and presentation toggles for a view."""

    show_edges: bool = False
    show_axes: bool = True
    background_color: str = "#1a1a1a"
    display_mode: str = "shaded"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "show_edges": self.show_edges,
            "show_axes": self.show_axes,
            "background_color": self.background_color,
            "display_mode": self.display_mode,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ViewRenderState":
        payload = data if isinstance(data, dict) else {}
        return cls(
            show_edges=bool(payload.get("show_edges", False)),
            show_axes=bool(payload.get("show_axes", True)),
            background_color=str(
                payload.get("background_color", "#1a1a1a") or "#1a1a1a"
            ),
            display_mode=str(payload.get("display_mode", "shaded") or "shaded"),
        )


@dataclass
class ViewTransientState:
    """Live-only state that should not be persisted in saved views."""

    selection_ids: List[str] = field(default_factory=list)
    hovered_id: str = ""
    is_resizing: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "selection_ids": list(self.selection_ids),
            "hovered_id": self.hovered_id,
            "is_resizing": self.is_resizing,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ViewTransientState":
        payload = data if isinstance(data, dict) else {}
        selection_ids = payload.get("selection_ids", [])
        if not isinstance(selection_ids, list):
            selection_ids = []
        return cls(
            selection_ids=[
                str(item).strip() for item in selection_ids if str(item).strip()
            ],
            hovered_id=str(payload.get("hovered_id", "") or ""),
            is_resizing=bool(payload.get("is_resizing", False)),
        )


def _default_panels() -> Dict[str, ViewPanelState]:
    return {
        "chat": ViewPanelState(visible=True, collapsed=False),
        "context": ViewPanelState(visible=True, collapsed=False),
    }


def _panel_states_from_dict(data: Dict[str, Any]) -> Dict[str, ViewPanelState]:
    payload = data if isinstance(data, dict) else {}
    panel_states: Dict[str, ViewPanelState] = {}
    for key, value in payload.items():
        name = str(key).strip()
        if not name:
            continue
        panel_states[name] = ViewPanelState.from_dict(
            value if isinstance(value, dict) else {}
        )
    if not panel_states:
        panel_states = _default_panels()
    for name, fallback in _default_panels().items():
        panel_states.setdefault(name, deepcopy(fallback))
    return panel_states


class ViewType(Enum):
    """Types of 3D views."""

    PERSPECTIVE = auto()
    ORTHOGRAPHIC = auto()
    FRONT = auto()
    BACK = auto()
    TOP = auto()
    BOTTOM = auto()
    LEFT = auto()
    RIGHT = auto()
    ISOMETRIC = auto()
    SECTION = auto()
    EXPLODED = auto()
    SIMULATION = auto()
    ENVIRONMENT = auto()


@dataclass
class CameraSettings:
    """Camera configuration for a view."""

    position: Tuple[float, float, float] = (10, 10, 10)
    focal_point: Tuple[float, float, float] = (0, 0, 0)
    up_vector: Tuple[float, float, float] = (0, 0, 1)
    parallel_projection: bool = False
    zoom: float = 1.0


@dataclass
class View:
    """A workspace view including persistent and transient presentation state."""

    name: str
    view_type: ViewType = ViewType.PERSPECTIVE
    camera: CameraSettings = field(default_factory=CameraSettings)
    visible_parts: Optional[List[str]] = None
    layout: ViewLayoutState = field(default_factory=ViewLayoutState)
    panels: Dict[str, ViewPanelState] = field(default_factory=_default_panels)
    sidebar: ViewSidebarState = field(default_factory=ViewSidebarState)
    viewport: ViewViewportState = field(default_factory=ViewViewportState)
    render: ViewRenderState = field(default_factory=ViewRenderState)
    transient: ViewTransientState = field(default_factory=ViewTransientState)

    @property
    def show_edges(self) -> bool:
        return self.render.show_edges

    @show_edges.setter
    def show_edges(self, value: bool) -> None:
        self.render.show_edges = bool(value)

    @property
    def show_axes(self) -> bool:
        return self.render.show_axes

    @show_axes.setter
    def show_axes(self, value: bool) -> None:
        self.render.show_axes = bool(value)

    @property
    def background_color(self) -> str:
        return self.render.background_color

    @background_color.setter
    def background_color(self, value: str) -> None:
        self.render.background_color = str(value or "#1a1a1a") or "#1a1a1a"

    @classmethod
    def persistence_scope(cls) -> Dict[str, List[str]]:
        return {
            "persistent": list(PERSISTENT_VIEW_STATE_KEYS),
            "transient": list(TRANSIENT_VIEW_STATE_KEYS),
        }

    def to_persistent_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "view_type": self.view_type.name,
            "camera": {
                "position": self.camera.position,
                "focal_point": self.camera.focal_point,
                "up_vector": self.camera.up_vector,
                "parallel_projection": self.camera.parallel_projection,
                "zoom": self.camera.zoom,
            },
            "visible_parts": (
                list(self.visible_parts) if isinstance(self.visible_parts, list) else None
            ),
            "layout": self.layout.to_dict(),
            "panels": {
                name: panel.to_dict()
                for name, panel in sorted(self.panels.items(), key=lambda item: item[0])
            },
            "sidebar": self.sidebar.to_dict(),
            "viewport": self.viewport.to_dict(),
            "render": self.render.to_dict(),
        }

    def to_dict(self) -> Dict[str, Any]:
        payload = self.to_persistent_dict()
        payload["transient"] = self.transient.to_dict()
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "View":
        payload = data if isinstance(data, dict) else {}
        camera_data = payload.get("camera", {})
        camera = CameraSettings(
            position=tuple(camera_data.get("position", (10, 10, 10))),
            focal_point=tuple(camera_data.get("focal_point", (0, 0, 0))),
            up_vector=tuple(camera_data.get("up_vector", (0, 0, 1))),
            parallel_projection=bool(camera_data.get("parallel_projection", False)),
            zoom=float(camera_data.get("zoom", 1.0)),
        )
        render_payload = payload.get("render", {})
        if not isinstance(render_payload, dict):
            render_payload = {}
        if "show_edges" in payload and "show_edges" not in render_payload:
            render_payload["show_edges"] = payload.get("show_edges")
        if "show_axes" in payload and "show_axes" not in render_payload:
            render_payload["show_axes"] = payload.get("show_axes")
        if "background_color" in payload and "background_color" not in render_payload:
            render_payload["background_color"] = payload.get("background_color")

        visible_parts = payload.get("visible_parts")
        if not isinstance(visible_parts, list):
            visible_parts = None
        else:
            visible_parts = [
                str(item).strip() for item in visible_parts if str(item).strip()
            ]

        return cls(
            name=str(payload.get("name", "Unnamed") or "Unnamed"),
            view_type=_coerce_view_type(payload.get("view_type", "PERSPECTIVE")),
            camera=camera,
            visible_parts=visible_parts,
            layout=ViewLayoutState.from_dict(payload.get("layout", {})),
            panels=_panel_states_from_dict(payload.get("panels", {})),
            sidebar=ViewSidebarState.from_dict(payload.get("sidebar", {})),
            viewport=ViewViewportState.from_dict(payload.get("viewport", {})),
            render=ViewRenderState.from_dict(render_payload),
            transient=ViewTransientState.from_dict(payload.get("transient", {})),
        )


class ViewManager:
    """Manages runtime view registration, activation, and reset flows."""

    def __init__(
        self,
        *,
        capability_envelope: Optional[CapabilityEnvelope] = None,
        allow_user_customization: bool = True,
        allow_agent_customization: bool = True,
        settings_registry: Optional[SettingsRegistry] = None,
    ):
        self._views: Dict[str, View] = {}
        self._active_view: Optional[str] = None
        self._templates: Dict[str, ViewDefinition] = {}
        self._registry = ViewRegistry()
        self._capabilities = capability_envelope or CapabilityEnvelope()
        self._allow_user_customization = bool(allow_user_customization)
        self._allow_agent_customization = bool(allow_agent_customization)
        self._settings_registry = settings_registry
        self._base_template = self._load_protected_base_template()
        self._create_default_views()
        if not self._base_template.state:
            default_base = self.get_view("Isometric") or self.get_active_view()
            if default_base is not None:
                self._set_base_template(default_base)

    def _normalize_actor(self, actor: str) -> str:
        token = str(actor or "user").strip().lower()
        return token or "user"

    def _ensure_customization_allowed(self, actor: str) -> None:
        token = self._normalize_actor(actor)
        if token == "system":
            return
        if token not in {"user", "agent"}:
            raise ValueError(f"Unknown actor '{actor}'")
        if token == "user" and not self._allow_user_customization:
            raise PermissionError("User view customization is disabled")
        if token == "agent" and not self._allow_agent_customization:
            raise PermissionError("Agent view customization is disabled")
        if not self._capabilities.can_manage_visions:
            raise PermissionError(
                f"{token.title()} cannot customize views without can_manage_visions"
            )

    def _to_definition(self, view: View, *, is_base: bool = False) -> ViewDefinition:
        return ViewDefinition(
            view_id=view.name,
            name=view.name,
            view_type=view.view_type.name,
            state=deepcopy(view.to_persistent_dict()),
            is_base=is_base,
        )

    def _register_template(self, definition: ViewDefinition) -> None:
        self._templates[definition.name] = ViewDefinition(
            view_id=definition.view_id,
            name=definition.name,
            view_type=definition.view_type,
            state=deepcopy(definition.state),
            is_base=definition.is_base,
            provenance=definition.provenance,
        )
        self._registry.register(definition)

    def _remove_template(self, name: str) -> None:
        self._templates.pop(name, None)
        self._registry.unregister(name)

    def _load_protected_base_template(self) -> BaseViewTemplate:
        return load_base_view_template()

    def _set_base_template(self, view: View) -> None:
        definition = self._to_definition(view, is_base=True)
        self._base_template = BaseViewTemplate(name=view.name, state=definition.state)

    def _create_default_views(self) -> None:
        self.add_view(
            View(
                name="Isometric",
                view_type=ViewType.ISOMETRIC,
                camera=CameraSettings(
                    position=(500, 500, 500), focal_point=(0, 0, 250)
                ),
            )
        )
        self.add_view(
            View(
                name="Front",
                view_type=ViewType.FRONT,
                camera=CameraSettings(
                    position=(0, -1000, 250),
                    focal_point=(0, 0, 250),
                    parallel_projection=True,
                ),
            )
        )
        self.add_view(
            View(
                name="Top",
                view_type=ViewType.TOP,
                camera=CameraSettings(
                    position=(0, 0, 1000),
                    focal_point=(0, 0, 0),
                    up_vector=(0, 1, 0),
                    parallel_projection=True,
                ),
            )
        )
        self.add_view(
            View(
                name="Right",
                view_type=ViewType.RIGHT,
                camera=CameraSettings(
                    position=(1000, 0, 250),
                    focal_point=(0, 0, 250),
                    parallel_projection=True,
                ),
            )
        )

    def set_capability_envelope(self, capability_envelope: CapabilityEnvelope) -> None:
        self._capabilities = capability_envelope

    def set_settings_registry(
        self, settings_registry: Optional[SettingsRegistry]
    ) -> None:
        self._settings_registry = settings_registry

    def get_settings_snapshot(self) -> Dict[str, Any]:
        if self._settings_registry is None:
            return SettingsRegistry.view_settings_snapshot()
        return SettingsRegistry.view_settings_snapshot(self._settings_registry.load())

    def get_persistence_scope(self) -> Dict[str, List[str]]:
        active = self.get_active_view()
        if active is not None:
            return active.persistence_scope()
        return View.persistence_scope()

    def normalize_persistent_state(self, state: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(state, dict):
            raise ValueError("state must be an object")
        return View.from_dict(state).to_persistent_dict()

    def capture_active_view_state(
        self, *, include_transient: bool = True
    ) -> Dict[str, Any]:
        active_view = self.get_active_view()
        if active_view is None:
            raise RuntimeError("No active view is available")
        return {
            "active_view": self._active_view,
            "view": (
                active_view.to_dict()
                if include_transient
                else active_view.to_persistent_dict()
            ),
            "persistent_state": active_view.to_persistent_dict(),
            "transient_state": active_view.transient.to_dict(),
            "persistence_scope": active_view.persistence_scope(),
            "settings_snapshot": self.get_settings_snapshot(),
        }

    def apply_view_state(
        self,
        state: Dict[str, Any],
        *,
        actor: str = "user",
        activate: bool = True,
        commit_template: bool = False,
    ) -> View:
        self._ensure_customization_allowed(actor)
        if not isinstance(state, dict):
            raise ValueError("state must be an object")
        payload = deepcopy(state)
        fallback_name = self._active_view or "Workspace View"
        name = str(payload.get("name", fallback_name) or fallback_name).strip()
        if not name:
            raise ValueError("state.name cannot be empty")
        payload["name"] = name
        view = View.from_dict(payload)
        has_template = name in self._templates
        self._views[name] = view
        if commit_template or not has_template:
            self._register_template(self._to_definition(view))
        if activate:
            self._active_view = name
        return view

    def set_customization_policy(
        self,
        *,
        allow_user_customization: Optional[bool] = None,
        allow_agent_customization: Optional[bool] = None,
    ) -> None:
        if allow_user_customization is not None:
            self._allow_user_customization = bool(allow_user_customization)
        if allow_agent_customization is not None:
            self._allow_agent_customization = bool(allow_agent_customization)

    def register_view(
        self,
        view: View,
        *,
        actor: str = "user",
        commit_template: bool = True,
    ) -> ViewDefinition:
        self._ensure_customization_allowed(actor)
        name = str(view.name).strip()
        if not name:
            raise ValueError("View name cannot be empty")
        payload = view.to_dict()
        payload["name"] = name
        registered = View.from_dict(payload)
        self._views[name] = registered
        definition = self._to_definition(registered)
        if commit_template:
            self._register_template(definition)
        if self._active_view is None:
            self._active_view = name
        return deepcopy(self._templates.get(name, definition))

    def add_view(self, view: View) -> None:
        self.register_view(view, actor="system", commit_template=True)

    def get_view(self, name: str) -> Optional[View]:
        return self._views.get(name)

    def get_all_views(self) -> List[View]:
        return list(self._views.values())

    def get_view_names(self) -> List[str]:
        return list(self._views.keys())

    def get_view_definition(self, name: str) -> Optional[ViewDefinition]:
        template = self._templates.get(str(name).strip())
        if template is None:
            return None
        return ViewDefinition(
            view_id=template.view_id,
            name=template.name,
            view_type=template.view_type,
            state=deepcopy(template.state),
            is_base=template.is_base,
            provenance=template.provenance,
        )

    def list_view_definitions(self) -> List[ViewDefinition]:
        definitions: List[ViewDefinition] = []
        for name in self.get_view_names():
            definition = self.get_view_definition(name)
            if definition is not None:
                definitions.append(definition)
        return definitions

    def get_view_registry(self) -> ViewRegistry:
        return self._registry

    def set_active_view(self, name: str, *, actor: str = "user") -> bool:
        self._ensure_customization_allowed(actor)
        if name in self._views:
            self._active_view = name
            return True
        return False

    def get_active_view(self) -> Optional[View]:
        if self._active_view:
            return self._views.get(self._active_view)
        return None

    def remove_view(self, name: str, *, actor: str = "user") -> bool:
        self._ensure_customization_allowed(actor)
        if name in self._views:
            del self._views[name]
            self._remove_template(name)
            if self._active_view == name:
                self._active_view = next(iter(self._views.keys()), None)
            return True
        return False

    def reset_view(self, name: str, *, actor: str = "user") -> bool:
        self._ensure_customization_allowed(actor)
        template = self._templates.get(name)
        if template is None:
            return False
        state = deepcopy(template.state)
        state["name"] = name
        self._views[name] = View.from_dict(state)
        return True

    def reset_to_base(self, name: Optional[str] = None, *, actor: str = "user") -> bool:
        self._ensure_customization_allowed(actor)
        target_name = name or self._active_view
        if target_name is None or target_name not in self._views:
            return False
        base_state = deepcopy(self._base_template.state)
        if not isinstance(base_state, dict) or not base_state:
            return False
        base_state["name"] = target_name
        self._views[target_name] = View.from_dict(base_state)
        return True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "views": [view.to_dict() for view in self._views.values()],
            "active_view": self._active_view,
            "view_templates": [
                template.to_dict() for template in self._templates.values()
            ],
            "base_template": self._base_template.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ViewManager":
        manager = cls()
        manager._views.clear()
        manager._templates.clear()
        manager._registry.clear()

        for view_data in data.get("views", []):
            if not isinstance(view_data, dict):
                continue
            view = View.from_dict(view_data)
            manager._views[view.name] = view
            manager._register_template(manager._to_definition(view))

        for raw_template in data.get("view_templates", []):
            if not isinstance(raw_template, dict):
                continue
            name = str(raw_template.get("name", "")).strip()
            state = raw_template.get("state")
            if not name or not isinstance(state, dict):
                continue
            manager._register_template(
                ViewDefinition(
                    view_id=str(raw_template.get("view_id", name)).strip() or name,
                    name=name,
                    view_type=str(
                        raw_template.get("view_type", "PERSPECTIVE") or "PERSPECTIVE"
                    ),
                    state=deepcopy(state),
                    is_base=bool(raw_template.get("is_base", False)),
                )
            )

        base_template = data.get("base_template")
        if isinstance(base_template, dict):
            base_state = base_template.get("state")
            manager._base_template = BaseViewTemplate(
                template_id=str(
                    base_template.get("template_id", "views.base.default")
                    or "views.base.default"
                ),
                name=str(base_template.get("name", "Base View") or "Base View"),
                state=deepcopy(base_state) if isinstance(base_state, dict) else {},
                protected=bool(base_template.get("protected", True)),
            )

        manager._active_view = data.get("active_view")
        if manager._active_view not in manager._views:
            manager._active_view = next(iter(manager._views.keys()), None)

        if not manager._base_template.state:
            fallback = manager.get_view("Isometric") or manager.get_active_view()
            if fallback is not None:
                manager._set_base_template(fallback)

        return manager


__all__ = [
    "CameraSettings",
    "View",
    "ViewLayoutState",
    "ViewManager",
    "ViewPanelState",
    "ViewRenderState",
    "ViewSidebarState",
    "ViewTransientState",
    "ViewType",
    "ViewViewportState",
]
