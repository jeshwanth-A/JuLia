"""Live project state shared with the ReAct prompt."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional


logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class ParamSnapshot:
    value: float
    min: Optional[float]
    max: Optional[float]
    unit: str


@dataclass
class TestSnapshot:
    name: str
    status: str
    metrics: Dict[str, Any]
    test_id: str = ""
    created_at: str = field(default_factory=_utc_now)


class ProjectState:
    """Maintains a compact snapshot of the active design session."""

    def __init__(self):
        self.model_name: str = ""
        self.parameters: Dict[str, ParamSnapshot] = {}
        self.material: str = ""
        self.bounding_box: Dict[str, List[float]] = {
            "min": [0.0, 0.0, 0.0],
            "max": [0.0, 0.0, 0.0],
            "size": [0.0, 0.0, 0.0],
        }
        self.constraints: List[str] = []
        self.test_history: List[TestSnapshot] = []
        self.decisions: List[str] = []
        self.current_turn_attached_files: int = 0
        self.unresolved_clarifications: int = 0

    def to_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        if self.model_name:
            result["model_name"] = self.model_name
        if self.parameters:
            result["parameters"] = {
                name: asdict(snapshot) for name, snapshot in self.parameters.items()
            }
        if self.material:
            result["material"] = self.material
        if any(v != 0.0 for v in self.bounding_box.get("max", [0, 0, 0])):
            result["bounding_box"] = dict(self.bounding_box)
        if self.constraints:
            result["constraints"] = list(self.constraints)
        if self.test_history:
            result["test_history"] = [asdict(item) for item in self.test_history]
        if self.decisions:
            result["decisions"] = list(self.decisions)
        if self.current_turn_attached_files:
            result["current_turn_attached_files"] = int(self.current_turn_attached_files)
        if self.unresolved_clarifications:
            result["unresolved_clarifications"] = int(self.unresolved_clarifications)
        return result

    def to_prompt_json(self) -> str:
        """Return compact JSON for prompt injection."""
        return json.dumps(
            self.to_dict(),
            separators=(",", ":"),
            ensure_ascii=True,
            default=str,
        )

    def update_context_counts(
        self, attached_visions: int, unresolved_questions: int
    ) -> None:
        self.current_turn_attached_files = max(0, int(attached_visions))
        self.unresolved_clarifications = max(0, int(unresolved_questions))

    def update_from_builder(self, builder: Any) -> None:
        """Refresh model fields from a UniversalCodeBuilder instance."""
        if builder is None:
            return

        model = getattr(builder, "model", None)
        if model is not None:
            raw_name = type(model).__name__
            # Filter out internal/fallback class names
            if not raw_name.startswith("_"):
                self.model_name = raw_name

        snapshots: Dict[str, ParamSnapshot] = {}
        try:
            params = builder.get_params()
        except Exception:
            params = {}

        if isinstance(params, dict):
            for name, param in params.items():
                if param is None:
                    continue
                try:
                    value = float(getattr(param, "value", 0.0))
                except Exception:
                    value = 0.0
                min_value = getattr(param, "min", None)
                max_value = getattr(param, "max", None)
                snapshots[str(name)] = ParamSnapshot(
                    value=value,
                    min=float(min_value)
                    if isinstance(min_value, (int, float))
                    else None,
                    max=float(max_value)
                    if isinstance(max_value, (int, float))
                    else None,
                    unit=str(getattr(param, "unit", "mm") or "mm"),
                )
        self.parameters = snapshots

        material = getattr(model, "material", None)
        material_name = getattr(material, "name", None)
        if isinstance(material_name, str) and material_name.strip():
            self.material = material_name

        try:
            (xmin, ymin, zmin), (xmax, ymax, zmax) = builder.get_bounding_box()
            sx, sy, sz = builder.get_size()
            self.bounding_box = {
                "min": [float(xmin), float(ymin), float(zmin)],
                "max": [float(xmax), float(ymax), float(zmax)],
                "size": [float(sx), float(sy), float(sz)],
            }
        except (TypeError, ValueError, AttributeError, RuntimeError) as exc:
            logger.debug("Unable to capture model bounding box: %s", exc)

        model_constraints = getattr(model, "get_constraints", None)
        if callable(model_constraints):
            try:
                values = model_constraints()
                if isinstance(values, list):
                    self.constraints = [str(item)[:180] for item in values[:20]]
            except (TypeError, ValueError, AttributeError, RuntimeError) as exc:
                logger.debug("Unable to capture model constraints: %s", exc)

    def record_test(self, result: Dict[str, Any]) -> None:
        status = str(result.get("status", "unknown"))
        test_name = str(
            result.get("test_name")
            or result.get("name")
            or result.get("test_id")
            or "test"
        )
        test_id = str(result.get("test_id") or "")
        raw_metrics = result.get("metrics")
        metrics: Dict[str, Any] = raw_metrics if isinstance(raw_metrics, dict) else {}
        self.test_history.append(
            TestSnapshot(
                name=test_name, status=status, metrics=metrics, test_id=test_id
            )
        )
        self.test_history = self.test_history[-24:]

    def record_decision(self, text: str) -> None:
        note = " ".join(str(text).split())[:500]
        if not note:
            return
        if not self.decisions or self.decisions[-1] != note:
            self.decisions.append(note)
        self.decisions = self.decisions[-40:]

    def get_critical_tests(self, limit: int = 3) -> List[str]:
        """Return recent failed tests first, then most recent unique tests."""
        failed: List[str] = []
        recent: List[str] = []
        for item in reversed(self.test_history):
            token = item.test_id or item.name
            if not token:
                continue
            if item.status.lower() == "failed" and token not in failed:
                failed.append(token)
            if token not in recent:
                recent.append(token)

        ordered = failed + [token for token in recent if token not in failed]
        return ordered[: max(1, int(limit))]
