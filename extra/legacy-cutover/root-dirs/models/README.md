# Models Module

**Model Definitions in Universal Code**

This module contains complete 3D model definitions using the Universal Code DSL. Each model serves as both a functional design and a template for creating new models.

---

## Files

| File | Description |
|------|-------------|
| `chair.py` | Complete parametric chair (4 legs, seat, backrest) |

---

## Chair Model

The Chair is the primary example model demonstrating all features of the Universal Code system.

### Structure

```
Chair (Assembly)
├── ChairSeat (Part)
├── ChairBack (Part)
└── ChairLeg x 4 (Part)
    ├── leg_back_left
    ├── leg_back_right
    ├── leg_front_left
    └── leg_front_right
```

### Parameters

| Parameter | Default | Range | Unit | Description |
|-----------|---------|-------|------|-------------|
| `seat_width` | 45 | 35-60 | cm | Width of the seat |
| `seat_depth` | 40 | 30-50 | cm | Depth of the seat (front to back) |
| `seat_height` | 45 | 30-60 | cm | Height from floor to seat surface |
| `seat_thickness` | 3 | 2-5 | cm | Thickness of the seat slab |
| `back_height` | 35 | 25-50 | cm | Height of backrest above seat |
| `back_thickness` | 2.5 | 1.5-4 | cm | Thickness of the backrest |
| `back_tilt` | 5 | 0-15 | deg | Backward tilt angle |
| `leg_thickness` | 4 | 2-8 | cm | Cross-section size of each leg |

### Usage

```python
from vision_forge.models import Chair
from vision_forge.core import UniversalCodeBuilder

# Create with defaults
chair = Chair()

# Create with custom parameters
chair = Chair(
    seat_width=50,
    seat_height=48,
    leg_thickness=5,
)

# Update parameters after creation
chair.update_params(
    seat_width=55,
    back_height=40,
)

# Build geometry
builder = UniversalCodeBuilder(chair)
solid = builder.build()

# Export
builder.export_step("my_chair.step")
builder.export_stl("my_chair.stl")

# Get bill of materials
bom = chair.get_bill_of_materials()
print(f"Material: {bom['material']}")
for part in bom['parts']:
    print(f"  {part['quantity']}x {part['name']}: {part['dimensions']}")
```

### Material

Default material is `Material.WOOD_OAK`. Can be changed:

```python
from vision_forge.core import Material

chair = Chair()
chair.material = Material.WOOD_WALNUT
chair.material = Material.STEEL  # Metal chair
```

### Constraints

The Chair includes physics constraints:

```python
# Legs are fixed to ground (stability analysis)
Constraint.fixed_to_ground(leg1, leg2, leg3, leg4)

# Seat supports 120 kg load
Constraint.supports(seat, load=120)

# Back is connected to seat
Constraint.connects(back, seat)

# Each leg is connected to seat
Constraint.connects(leg, seat)
```

---

## Sub-Parts

### ChairLeg

A single square leg with chamfered edges.

```python
from vision_forge.models.chair import ChairLeg

leg = ChairLeg(
    height=42,      # cm
    thickness=4,    # cm
    offset_x=15,    # cm from center
    offset_y=12,    # cm from center
)
```

### ChairSeat

Rectangular seat slab with rounded corners.

```python
from vision_forge.models.chair import ChairSeat

seat = ChairSeat(
    width=45,       # cm
    depth=40,       # cm
    thickness=3,    # cm
    height=45,      # cm (from ground)
)
```

### ChairBack

Vertical backrest panel.

```python
from vision_forge.models.chair import ChairBack

back = ChairBack(
    width=43,        # cm
    height=35,       # cm
    thickness=2.5,   # cm
    seat_height=45,  # cm (for positioning)
    seat_depth=40,   # cm (for positioning)
    tilt=5,          # degrees backward tilt
)
```

---

## Creating New Models

### Step 1: Define the Parts

Create separate `Part` classes for each component:

```python
# models/table.py
import cadquery as cq
from ..core import Part, Param

class TableTop(Part):
    """Flat rectangular table top."""
    
    width = Param(120, min=60, max=200, unit="cm")
    depth = Param(80, min=40, max=150, unit="cm")
    thickness = Param(3, min=2, max=6, unit="cm")
    
    def build(self) -> cq.Workplane:
        w = self._params["width"].value * 10  # cm to mm
        d = self._params["depth"].value * 10
        t = self._params["thickness"].value * 10
        
        return (
            cq.Workplane("XY")
            .rect(w, d)
            .extrude(t)
            .edges("|Z").fillet(10)
        )


class TableLeg(Part):
    """Square table leg."""
    
    height = Param(70, min=50, max=90, unit="cm")
    thickness = Param(6, min=4, max=10, unit="cm")
    offset_x = Param(0, min=-100, max=100, unit="cm")
    offset_y = Param(0, min=-100, max=100, unit="cm")
    
    def build(self) -> cq.Workplane:
        h = self._params["height"].value * 10
        t = self._params["thickness"].value * 10
        ox = self._params["offset_x"].value * 10
        oy = self._params["offset_y"].value * 10
        
        return (
            cq.Workplane("XY")
            .rect(t, t)
            .extrude(h)
            .translate((ox, oy, 0))
        )
```

### Step 2: Create the Assembly

```python
from ..core import Assembly, Param, Material, Constraint

class Table(Assembly):
    """Four-legged table with rectangular top."""
    
    # Primary parameters
    width = Param(120, min=60, max=200, unit="cm")
    depth = Param(80, min=40, max=150, unit="cm")
    height = Param(75, min=60, max=90, unit="cm")
    top_thickness = Param(3, min=2, max=6, unit="cm")
    leg_thickness = Param(6, min=4, max=10, unit="cm")
    
    material = Material.WOOD_OAK
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._build_parts()
        self._build_constraints()
        
    def _build_parts(self):
        self._parts.clear()
        
        w = self._params["width"].value
        d = self._params["depth"].value
        h = self._params["height"].value
        tt = self._params["top_thickness"].value
        lt = self._params["leg_thickness"].value
        
        # Table top
        self.top = TableTop(width=w, depth=d, thickness=tt)
        self.top_solid = self.top.build().translate((0, 0, h * 10))
        self.add_part("top", self.top)
        
        # Legs
        inset = lt * 10 + 20  # mm inset from edge
        half_w = (w * 10 / 2) - inset
        half_d = (d * 10 / 2) - inset
        
        positions = [
            (-half_w/10, -half_d/10),
            (half_w/10, -half_d/10),
            (-half_w/10, half_d/10),
            (half_w/10, half_d/10),
        ]
        
        self.legs = []
        for i, (ox, oy) in enumerate(positions):
            leg = TableLeg(
                height=h - tt,
                thickness=lt,
                offset_x=ox,
                offset_y=oy,
            )
            self.legs.append(leg)
            self.add_part(f"leg_{i}", leg)
            
    def _build_constraints(self):
        self._constraints.clear()
        self.add_constraint(Constraint.fixed_to_ground(*self.legs))
        self.add_constraint(Constraint.supports(self.top, load=50))
        
    def update_params(self, **kwargs):
        for name, value in kwargs.items():
            if name in self._params:
                self._params[name].value = value
        self._build_parts()
        self._build_constraints()
        self._solid = None
```

### Step 3: Register in __init__.py

```python
# models/__init__.py
from .chair import Chair, ChairLeg, ChairSeat, ChairBack
from .table import Table, TableTop, TableLeg

__all__ = [
    "Chair", "ChairLeg", "ChairSeat", "ChairBack",
    "Table", "TableTop", "TableLeg",
]
```

---

## Design Guidelines

### 1. Units

- Define parameters in **centimeters** for user-friendly values
- Convert to **millimeters** in `build()` (CadQuery uses mm)
- Multiply by 10: `value_mm = self._params["x"].value * 10`

### 2. Coordinate System

- **X**: Width (left-right)
- **Y**: Depth (front-back)
- **Z**: Height (bottom-top)
- Origin at center of model footprint, Z=0 at floor

### 3. Part Positioning

- Child parts should build at origin
- Use `offset_x`, `offset_y` parameters for positioning
- Apply translation in `build()`: `.translate((ox, oy, z))`

### 4. Filleting/Chamfering

- Always use `max(1, calculated_value)` to avoid zero-radius errors
- Fillet radius must be less than half the smallest dimension

### 5. Bill of Materials

Implement `get_bill_of_materials()` for manufacturing:

```python
def get_bill_of_materials(self) -> dict:
    return {
        "material": self.material.props.name,
        "parts": [
            {"name": "Top", "quantity": 1, "dimensions": "120x80x3 cm"},
            {"name": "Leg", "quantity": 4, "dimensions": "6x6x72 cm"},
        ]
    }
```

---

## Future Models

Planned models to implement:

- [ ] Table (dining, coffee, side)
- [ ] Shelf / Bookcase
- [ ] Cabinet
- [ ] Desk
- [ ] Stool
- [ ] Bed frame
- [ ] Drawer
