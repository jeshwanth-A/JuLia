# Core Module

**The Universal Code DSL Engine**

This module contains the foundational classes that power JuLia's parametric 3D modeling system.

---

## Files

| File | Purpose |
|------|---------|
| `universal_code.py` | `Param`, `Part`, `Assembly` base classes |
| `primitives.py` | `Material`, `MaterialProperties`, `Constraint`, `ConstraintType` |
| `builder.py` | `UniversalCodeBuilder` - CadQuery geometry generation |

---

## Class Reference

### Param (universal_code.py)

A parametric value with constraints and metadata. Captures the "vagueness" of a design.

```python
from vision_forge.core import Param

# Full specification
width = Param(
    default=45,           # Default value
    min=35,               # Minimum allowed (optional)
    max=60,               # Maximum allowed (optional)
    unit="cm",            # Display unit (default: "mm")
    step=1.0,             # Slider step size
    description="Width"   # Human-readable description
)

# Properties
width.value              # Current value (or default if not set)
width.default            # Default value
width.min, width.max     # Bounds

# Methods
width.value = 50         # Set value (clamped to bounds)
width.reset()            # Reset to default
width.to_dict()          # Serialize to dictionary
width.copy()             # Create a copy
```

### Part (universal_code.py)

Base class for a single 3D component. Subclass this to define your own parts.

```python
from vision_forge.core import Part, Param
import cadquery as cq

class Cylinder(Part):
    # Define parameters as class attributes
    radius = Param(10, min=5, max=50, unit="mm")
    height = Param(30, min=10, max=100, unit="mm")
    
    def build(self) -> cq.Workplane:
        """Override this to define geometry."""
        r = self._params["radius"].value
        h = self._params["height"].value
        return cq.Workplane("XY").circle(r).extrude(h)
```

**Key Methods:**

| Method | Description |
|--------|-------------|
| `build()` | Override to define CadQuery geometry |
| `get_solid()` | Get built solid (builds if needed) |
| `rebuild()` | Force rebuild |
| `invalidate()` | Clear cache, rebuild on next access |
| `get_params()` | Get all parameters as dict |
| `set_param(name, value)` | Set a parameter value |
| `to_mesh(tolerance)` | Convert to (vertices, faces) arrays |
| `to_pyvista_mesh(tolerance)` | Convert to PyVista PolyData |

**Important Pattern:**

Access parameters inside `build()` via `self._params["name"].value`, NOT via `self.name`. This avoids shadowing by class-level `Param` definitions:

```python
# CORRECT
def build(self):
    r = self._params["radius"].value
    
# WRONG - will fail
def build(self):
    r = self.radius  # Returns Param object, not float!
```

### Assembly (universal_code.py)

Collection of Parts with constraints. Extends `Part`.

```python
from vision_forge.core import Assembly, Constraint

class Table(Assembly):
    width = Param(120, min=80, max=200, unit="cm")
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Add child parts
        self.top = TableTop(width=self._params["width"].value)
        self.add_part("top", self.top)
        
        # Add legs
        for i, (x, y) in enumerate(leg_positions):
            leg = Leg(offset_x=x, offset_y=y)
            self.add_part(f"leg_{i}", leg)
        
        # Add constraints
        self.add_constraint(Constraint.supports(self.top, load=50))
```

**Key Methods:**

| Method | Description |
|--------|-------------|
| `add_part(name, part)` | Add a child part |
| `get_part(name)` | Get child part by name |
| `get_parts()` | Get all parts as dict |
| `add_constraint(constraint)` | Add a physics constraint |
| `get_constraints()` | Get all constraints |
| `build()` | Build and union all child parts |

---

### Material (primitives.py)

Predefined materials with physical properties.

```python
from vision_forge.core import Material

# Available materials
Material.WOOD_OAK
Material.WOOD_PINE
Material.WOOD_WALNUT
Material.WOOD_MAPLE
Material.STEEL
Material.STEEL_STAINLESS
Material.ALUMINUM
Material.ALUMINUM_6061
Material.BRASS
Material.COPPER
Material.PLASTIC_ABS
Material.PLASTIC_PLA
Material.PLASTIC_NYLON
Material.PLASTIC_ACRYLIC
Material.CARBON_FIBER
Material.FIBERGLASS

# Access properties
props = Material.WOOD_OAK.props
props.density           # kg/m³
props.youngs_modulus    # GPa
props.yield_strength    # MPa
props.thermal_conductivity  # W/(m*K)
props.color             # Hex color string
props.roughness         # 0-1 for rendering
props.name              # Human-readable name
```

### MaterialProperties (primitives.py)

Custom material definition.

```python
from vision_forge.core.primitives import MaterialProperties

custom = MaterialProperties(
    density=1200,
    youngs_modulus=5.0,
    yield_strength=60,
    thermal_conductivity=0.2,
    color="#FF5500",
    roughness=0.5,
    name="Custom Composite"
)
```

### Constraint (primitives.py)

Physics/assembly constraints between parts.

```python
from vision_forge.core import Constraint

# Factory methods
Constraint.fixed_to_ground(leg1, leg2, leg3, leg4)
Constraint.supports(seat, load=120)  # kg
Constraint.connects(part1, part2)
Constraint.distance(part1, part2, distance=50)  # mm
Constraint.parallel(part1, part2)
Constraint.perpendicular(part1, part2)
Constraint.angle(part1, part2, angle=45)  # degrees
Constraint.coincident(part1, part2)
```

### ConstraintType (primitives.py)

Enum of constraint types:

```python
from vision_forge.core import ConstraintType

ConstraintType.FIXED_TO_GROUND
ConstraintType.SUPPORTS
ConstraintType.CONNECTS
ConstraintType.PARALLEL_TO
ConstraintType.PERPENDICULAR_TO
ConstraintType.DISTANCE
ConstraintType.ANGLE
ConstraintType.COINCIDENT
ConstraintType.TANGENT
ConstraintType.CONCENTRIC
```

---

### UniversalCodeBuilder (builder.py)

Builds CadQuery geometry from Universal Code models.

```python
from vision_forge.core import UniversalCodeBuilder
from vision_forge.models import Chair

# Create model and builder
chair = Chair(seat_width=50)
builder = UniversalCodeBuilder(chair)

# Build geometry
solid = builder.build()         # Get CadQuery Workplane
solid = builder.rebuild()       # Force rebuild

# Parameters
params = builder.get_params()   # Get all parameters
builder.set_param("seat_width", 55)
builder.set_params(seat_width=55, seat_height=48)

# Mesh for visualization
vertices, faces = builder.to_mesh(tolerance=0.1)
pv_mesh = builder.to_pyvista_mesh(tolerance=0.1)

# Export
builder.export_step("model.step")
builder.export_stl("model.stl", tolerance=0.01)
builder.export_obj("model.obj", tolerance=0.01)

# Bounding box info
(min_pt, max_pt) = builder.get_bounding_box()
center = builder.get_center()
(width, depth, height) = builder.get_size()
```

---

## How Parameter Inheritance Works

When you define a Part with Param class attributes:

1. The `PartMeta` metaclass collects all `Param` instances into `_param_definitions`
2. On `__init__`, instance copies are created in `self._params`
3. Any kwargs passed to `__init__` override the defaults
4. Access values via `self._params["name"].value` in `build()`

```python
class MyPart(Part):
    width = Param(10)  # Class attribute, stored in _param_definitions
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)  # Creates self._params with copies
        
    def build(self):
        w = self._params["width"].value  # Instance value
```

---

## Adding a New Part

1. Create a new file or add to existing model file
2. Subclass `Part`
3. Define `Param` class attributes
4. Implement `build()` returning a CadQuery Workplane

```python
# my_models/box.py
import cadquery as cq
from vision_forge.core import Part, Param

class Box(Part):
    """A simple parametric box."""
    
    width = Param(100, min=10, max=500, unit="mm", description="Box width")
    depth = Param(100, min=10, max=500, unit="mm", description="Box depth")
    height = Param(50, min=10, max=200, unit="mm", description="Box height")
    fillet = Param(5, min=0, max=20, unit="mm", description="Corner fillet radius")
    
    def build(self) -> cq.Workplane:
        w = self._params["width"].value
        d = self._params["depth"].value
        h = self._params["height"].value
        f = self._params["fillet"].value
        
        box = cq.Workplane("XY").rect(w, d).extrude(h)
        
        if f > 0:
            box = box.edges().fillet(f)
            
        return box
```

---

## CadQuery Reference

Common CadQuery operations used in `build()`:

```python
import cadquery as cq

# Start a workplane
wp = cq.Workplane("XY")  # XY, XZ, YZ

# 2D sketching
wp.rect(width, height)
wp.circle(radius)
wp.polygon(n_sides, diameter)
wp.moveTo(x, y).lineTo(x2, y2).close()

# 3D operations
wp.extrude(distance)
wp.revolve(angle, axis)
wp.sweep(path)
wp.loft([profiles])

# Edge/face selection
wp.edges("|Z")      # Edges parallel to Z
wp.edges(">Z")      # Top edges
wp.edges("<Z")      # Bottom edges
wp.faces(">Z")      # Top face

# Modifications
wp.fillet(radius)
wp.chamfer(distance)

# Boolean operations
wp.union(other)
wp.cut(other)
wp.intersect(other)

# Positioning
wp.translate((x, y, z))
wp.rotate((0, 0, 0), (0, 0, 1), angle)
```

---

## Troubleshooting

### "TypeError: unsupported operand type(s) for *: 'Param' and 'int'"

You're accessing `self.param_name` instead of `self._params["param_name"].value` in `build()`.

### Geometry not updating after parameter change

Make sure to call `invalidate()` or `rebuild()` after changing parameters, or use `set_param()` which does this automatically.

### Union fails with "BRepAlgoAPI error"

Usually means the solids don't overlap or touch. Ensure parts are positioned correctly before union.
