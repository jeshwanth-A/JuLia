"""
Universal Code DSL - The heart of JuLia

All models are defined using this DSL. The Universal Code contains:
- Parameters (with ranges, units, vagueness tolerance)
- Materials (with physics properties)
- Build instructions (procedural geometry)
- Constraints (physics relationships)

This is the foundation for capturing vague human intent and
transforming it into precise, manufacturable 3D geometry.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional, Dict, List, TYPE_CHECKING
from copy import deepcopy

if TYPE_CHECKING:
    import cadquery as cq


@dataclass
class Param:
    """
    A parametric value with constraints and metadata.

    Captures the "vagueness" of a design by allowing ranges.
    The value can be adjusted within min/max bounds.

    Example:
        seat_width = Param(45, min=35, max=60, unit="cm", description="Seat width")
    """

    default: float
    min: Optional[float] = None
    max: Optional[float] = None
    unit: str = "mm"
    description: str = ""
    step: float = 1.0

    _value: Optional[float] = field(default=None, repr=False, compare=False)

    @property
    def value(self) -> float:
        """Get current value, or default if not set."""
        return self._value if self._value is not None else self.default

    @value.setter
    def value(self, v: float):
        """Set value, clamping to min/max bounds."""
        if self.min is not None and v < self.min:
            v = self.min
        if self.max is not None and v > self.max:
            v = self.max
        self._value = v

    def reset(self):
        """Reset to default value."""
        self._value = None

    def to_dict(self) -> dict:
        """Serialize to dictionary."""
        return {
            "value": self.value,
            "default": self.default,
            "min": self.min,
            "max": self.max,
            "unit": self.unit,
            "description": self.description,
            "step": self.step,
        }

    def copy(self) -> "Param":
        """Create a copy of this parameter."""
        return Param(
            default=self.default,
            min=self.min,
            max=self.max,
            unit=self.unit,
            description=self.description,
            step=self.step,
            _value=self._value,
        )


class PartMeta(type):
    """Metaclass to collect Param definitions from class attributes."""

    def __new__(mcs, name: str, bases: tuple, namespace: dict):
        # Collect params from this class
        params: Dict[str, Param] = {}

        # First, inherit params from base classes
        for base in bases:
            if hasattr(base, "_param_definitions"):
                params.update(base._param_definitions)

        # Then, collect params defined in this class
        for key, value in namespace.items():
            if isinstance(value, Param):
                params[key] = value

        namespace["_param_definitions"] = params
        return super().__new__(mcs, name, bases, namespace)


class Part(metaclass=PartMeta):
    """
    Base class for a single 3D part.

    A Part is a single solid body defined by parameters and a build() method.
    Subclasses should:
    1. Define Param class attributes for dimensions
    2. Override build() to return a CadQuery Workplane

    Example:
        class Leg(Part):
            height = Param(45, min=30, max=60, unit="cm")
            thickness = Param(4, min=2, max=8, unit="cm")

            def build(self) -> cq.Workplane:
                return cq.Workplane("XY").rect(self.thickness, self.thickness).extrude(self.height)
    """

    _param_definitions: Dict[str, Param]
    _solid: Optional["cq.Workplane"] = None

    def __init__(self, **kwargs):
        """
        Initialize part with optional parameter overrides.

        Args:
            **kwargs: Parameter values to override defaults
        """
        # Create instance copies of Param objects
        self._params: Dict[str, Param] = {}
        for name, param_def in self._param_definitions.items():
            param = param_def.copy()
            if name in kwargs:
                param.value = kwargs[name]
            self._params[name] = param

        self._solid = None

    def __getattr__(self, name: str) -> Any:
        """Allow accessing parameter values as attributes."""
        if name.startswith("_"):
            raise AttributeError(name)
        if "_params" in self.__dict__ and name in self._params:
            return self._params[name].value
        raise AttributeError(f"'{type(self).__name__}' has no attribute '{name}'")

    def set_param(self, name: str, value: float):
        """Set a parameter value and invalidate cached solid."""
        if name in self._params:
            self._params[name].value = value
            self._solid = None  # Invalidate cache

    def get_param(self, name: str) -> Optional[Param]:
        """Get a parameter by name."""
        return self._params.get(name)

    def get_params(self) -> Dict[str, Param]:
        """Get all parameters."""
        return self._params.copy()

    def build(self) -> "cq.Workplane":
        """
        Build the part geometry. Override in subclasses.

        Returns:
            CadQuery Workplane containing the solid
        """
        raise NotImplementedError("Subclasses must implement build()")

    def get_solid(self) -> "cq.Workplane":
        """Get the built solid, building if necessary."""
        if self._solid is None:
            self._solid = self.build()
        return self._solid

    def rebuild(self) -> "cq.Workplane":
        """Force rebuild the solid."""
        self._solid = self.build()
        return self._solid

    def invalidate(self):
        """Invalidate the cached solid, forcing rebuild on next access."""
        self._solid = None

    def to_mesh(self, tolerance: float = 0.1):
        """
        Convert to triangular mesh for visualization.

        Args:
            tolerance: Tessellation tolerance (lower = finer mesh)

        Returns:
            Tuple of (vertices, faces) as numpy arrays
        """
        import numpy as np

        solid = self.get_solid()
        shape = solid.val()
        tess = shape.tessellate(tolerance)
        vertices = np.array([(v.x, v.y, v.z) for v in tess[0]])
        faces = np.array(tess[1])
        return vertices, faces

    def to_pyvista_mesh(self, tolerance: float = 0.1):
        """
        Convert to PyVista mesh for visualization.

        Args:
            tolerance: Tessellation tolerance

        Returns:
            pyvista.PolyData mesh
        """
        import numpy as np
        import pyvista as pv

        vertices, faces = self.to_mesh(tolerance)

        # Convert to PyVista face format (prepend count to each face)
        n_faces = len(faces)
        pv_faces = np.column_stack([np.full(n_faces, 3), faces]).flatten()

        return pv.PolyData(vertices, pv_faces)


class Assembly(Part):
    """
    A collection of Parts assembled together.

    An Assembly can contain multiple Parts and sub-Assemblies,
    with constraints defining their relationships.

    Example:
        class Chair(Assembly):
            seat_width = Param(45, min=35, max=60, unit="cm")

            def __init__(self, **kwargs):
                super().__init__(**kwargs)
                self.add_part("seat", Seat(width=self.seat_width))
                self.add_part("leg_1", Leg())
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._parts: Dict[str, Part] = {}
        self._constraints: List[Any] = []

    def add_part(self, name: str, part: Part):
        """Add a child part to the assembly."""
        self._parts[name] = part
        self._solid = None  # Invalidate cache

    def get_part(self, name: str) -> Optional[Part]:
        """Get a child part by name."""
        return self._parts.get(name)

    def get_parts(self) -> Dict[str, Part]:
        """Get all child parts."""
        return self._parts.copy()

    def add_constraint(self, constraint: Any):
        """Add a physics/assembly constraint."""
        self._constraints.append(constraint)

    def get_constraints(self) -> List[Any]:
        """Get all constraints."""
        return self._constraints.copy()

    def build(self) -> "cq.Workplane":
        """Build all parts and union them together."""
        result = None
        for name, part in self._parts.items():
            solid = part.get_solid()
            if result is None:
                result = solid
            else:
                try:
                    result = result.union(solid)
                except Exception as e:
                    print(f"Warning: Could not union part '{name}': {e}")
        return result

    def invalidate(self):
        """Invalidate this assembly and all child parts."""
        super().invalidate()
        for part in self._parts.values():
            part.invalidate()
