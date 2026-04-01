"""
Primitives for the Universal Code DSL.

Materials define physical properties for physics simulation and manufacturing.
Constraints define physics relationships between parts.
"""

from dataclasses import dataclass
from enum import Enum, auto
from typing import List, Optional, Any, Union


@dataclass
class MaterialProperties:
    """
    Physical properties of a material.

    These properties are used for:
    - Physics simulation (stress analysis, deformation)
    - Manufacturing (tool selection, machining parameters)
    - Visualization (color, roughness for rendering)
    """

    density: float  # kg/m^3
    youngs_modulus: float  # GPa (stiffness)
    yield_strength: float  # MPa (max stress before deformation)
    thermal_conductivity: float  # W/(m*K)
    color: str = "#808080"  # Hex color for visualization
    roughness: float = 0.5  # Surface roughness (0-1)
    name: str = "Unknown"

    def __repr__(self):
        return f"MaterialProperties({self.name})"


class Material(Enum):
    """
    Common materials with predefined properties.

    Use these for quick material assignment. For custom materials,
    create a MaterialProperties instance directly.
    """

    # Woods
    WOOD_OAK = MaterialProperties(
        density=750,
        youngs_modulus=12,
        yield_strength=40,
        thermal_conductivity=0.17,
        color="#8B4513",
        roughness=0.7,
        name="Oak Wood",
    )
    WOOD_PINE = MaterialProperties(
        density=500,
        youngs_modulus=9,
        yield_strength=35,
        thermal_conductivity=0.12,
        color="#DEB887",
        roughness=0.7,
        name="Pine Wood",
    )
    WOOD_WALNUT = MaterialProperties(
        density=650,
        youngs_modulus=11,
        yield_strength=45,
        thermal_conductivity=0.14,
        color="#5D432C",
        roughness=0.6,
        name="Walnut Wood",
    )
    WOOD_MAPLE = MaterialProperties(
        density=700,
        youngs_modulus=12.5,
        yield_strength=48,
        thermal_conductivity=0.16,
        color="#F5DEB3",
        roughness=0.6,
        name="Maple Wood",
    )

    # Metals
    STEEL = MaterialProperties(
        density=7850,
        youngs_modulus=200,
        yield_strength=250,
        thermal_conductivity=50,
        color="#71797E",
        roughness=0.3,
        name="Steel",
    )
    STEEL_STAINLESS = MaterialProperties(
        density=8000,
        youngs_modulus=193,
        yield_strength=215,
        thermal_conductivity=16,
        color="#C0C0C0",
        roughness=0.25,
        name="Stainless Steel",
    )
    ALUMINUM = MaterialProperties(
        density=2700,
        youngs_modulus=70,
        yield_strength=270,
        thermal_conductivity=205,
        color="#A9A9A9",
        roughness=0.4,
        name="Aluminum",
    )
    ALUMINUM_6061 = MaterialProperties(
        density=2700,
        youngs_modulus=68.9,
        yield_strength=276,
        thermal_conductivity=167,
        color="#B8B8B8",
        roughness=0.35,
        name="Aluminum 6061-T6",
    )
    BRASS = MaterialProperties(
        density=8500,
        youngs_modulus=100,
        yield_strength=200,
        thermal_conductivity=120,
        color="#B5A642",
        roughness=0.35,
        name="Brass",
    )
    COPPER = MaterialProperties(
        density=8960,
        youngs_modulus=117,
        yield_strength=70,
        thermal_conductivity=401,
        color="#B87333",
        roughness=0.4,
        name="Copper",
    )

    # Plastics
    PLASTIC_ABS = MaterialProperties(
        density=1050,
        youngs_modulus=2.3,
        yield_strength=40,
        thermal_conductivity=0.17,
        color="#2F4F4F",
        roughness=0.6,
        name="ABS Plastic",
    )
    PLASTIC_PLA = MaterialProperties(
        density=1240,
        youngs_modulus=3.5,
        yield_strength=50,
        thermal_conductivity=0.13,
        color="#4169E1",
        roughness=0.55,
        name="PLA Plastic",
    )
    PLASTIC_NYLON = MaterialProperties(
        density=1150,
        youngs_modulus=2.5,
        yield_strength=75,
        thermal_conductivity=0.25,
        color="#F5F5DC",
        roughness=0.5,
        name="Nylon",
    )
    PLASTIC_ACRYLIC = MaterialProperties(
        density=1180,
        youngs_modulus=3.0,
        yield_strength=70,
        thermal_conductivity=0.19,
        color="#E0FFFF",
        roughness=0.2,
        name="Acrylic",
    )

    # Composites
    CARBON_FIBER = MaterialProperties(
        density=1600,
        youngs_modulus=70,
        yield_strength=600,
        thermal_conductivity=7,
        color="#1C1C1C",
        roughness=0.3,
        name="Carbon Fiber",
    )
    FIBERGLASS = MaterialProperties(
        density=1850,
        youngs_modulus=35,
        yield_strength=200,
        thermal_conductivity=0.35,
        color="#E8E8E8",
        roughness=0.45,
        name="Fiberglass",
    )

    @property
    def props(self) -> MaterialProperties:
        """Get the material properties."""
        return self.value


class ConstraintType(Enum):
    """Types of physics/assembly constraints."""

    FIXED_TO_GROUND = auto()  # Part is immovable
    SUPPORTS = auto()  # Part supports a load
    CONNECTS = auto()  # Two parts are connected
    PARALLEL_TO = auto()  # Parts are parallel
    PERPENDICULAR_TO = auto()  # Parts are perpendicular
    DISTANCE = auto()  # Fixed distance between parts
    ANGLE = auto()  # Fixed angle between parts
    COINCIDENT = auto()  # Parts share a point/edge/face
    TANGENT = auto()  # Parts are tangent
    CONCENTRIC = auto()  # Parts share center axis


@dataclass
class Constraint:
    """
    A physics or assembly constraint between parts.

    Constraints define relationships that must be maintained:
    - Physical (load bearing, stability)
    - Geometric (parallel, perpendicular, distance)
    - Assembly (connected, coincident)
    """

    constraint_type: ConstraintType
    parts: List[Any]
    value: Optional[float] = None  # e.g., load in kg, distance in mm, angle in degrees
    description: str = ""

    @classmethod
    def fixed_to_ground(cls, *parts, description: str = "Fixed to ground"):
        """Create constraint: parts are fixed to ground (immovable)."""
        return cls(ConstraintType.FIXED_TO_GROUND, list(parts), description=description)

    @classmethod
    def supports(cls, part: Any, load: float, description: str = ""):
        """
        Create constraint: part supports a load.

        Args:
            part: The part that bears the load
            load: Load in kg
        """
        desc = description or f"Supports {load}kg load"
        return cls(ConstraintType.SUPPORTS, [part], value=load, description=desc)

    @classmethod
    def connects(cls, part1: Any, part2: Any, description: str = "Connected"):
        """Create constraint: two parts are connected/joined."""
        return cls(ConstraintType.CONNECTS, [part1, part2], description=description)

    @classmethod
    def distance(cls, part1: Any, part2: Any, distance: float, description: str = ""):
        """
        Create constraint: fixed distance between parts.

        Args:
            distance: Distance in mm
        """
        desc = description or f"Distance: {distance}mm"
        return cls(
            ConstraintType.DISTANCE, [part1, part2], value=distance, description=desc
        )

    @classmethod
    def parallel(cls, part1: Any, part2: Any, description: str = "Parallel"):
        """Create constraint: parts are parallel."""
        return cls(ConstraintType.PARALLEL_TO, [part1, part2], description=description)

    @classmethod
    def perpendicular(cls, part1: Any, part2: Any, description: str = "Perpendicular"):
        """Create constraint: parts are perpendicular."""
        return cls(
            ConstraintType.PERPENDICULAR_TO, [part1, part2], description=description
        )

    @classmethod
    def angle(cls, part1: Any, part2: Any, angle: float, description: str = ""):
        """
        Create constraint: fixed angle between parts.

        Args:
            angle: Angle in degrees
        """
        desc = description or f"Angle: {angle} degrees"
        return cls(ConstraintType.ANGLE, [part1, part2], value=angle, description=desc)

    @classmethod
    def coincident(cls, part1: Any, part2: Any, description: str = "Coincident"):
        """Create constraint: parts share a point/edge/face."""
        return cls(ConstraintType.COINCIDENT, [part1, part2], description=description)

    def __repr__(self):
        parts_str = ", ".join(type(p).__name__ for p in self.parts)
        return f"Constraint({self.constraint_type.name}, [{parts_str}], value={self.value})"


# Type alias for material specification
MaterialSpec = Union[Material, MaterialProperties]


def get_material_props(material: MaterialSpec) -> MaterialProperties:
    """
    Get MaterialProperties from either a Material enum or MaterialProperties instance.

    Args:
        material: Either a Material enum value or MaterialProperties instance

    Returns:
        MaterialProperties instance
    """
    if isinstance(material, Material):
        return material.props
    elif isinstance(material, MaterialProperties):
        return material
    else:
        raise TypeError(
            f"Expected Material or MaterialProperties, got {type(material)}"
        )
