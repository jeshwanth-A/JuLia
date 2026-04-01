"""
Shelf - A parametric bookshelf/storage unit defined in Universal Code.

Demonstrates a more complex assembly with:
- Multiple shelves at configurable heights
- Vertical side panels
- Optional back panel
- Adjustable number of shelves

This model shows how the Universal Code pattern handles
variable-count parts and more complex configurations.
"""

import cadquery as cq
from ..core import Part, Assembly, Param, Material, Constraint


class ShelfPanel(Part):
    """
    A single shelf panel (horizontal shelf surface).

    Each shelf is a rectangular slab with optional edge profile.
    """

    width = Param(80, min=40, max=200, unit="cm", description="Shelf width (X)")
    depth = Param(30, min=15, max=60, unit="cm", description="Shelf depth (Y)")
    thickness = Param(2, min=1, max=4, unit="cm", description="Shelf thickness")

    # Positioning
    offset_z = Param(0, min=0, max=250, unit="cm", description="Height from floor")

    def build(self) -> cq.Workplane:
        """Build the shelf as a rectangular slab."""
        w = self._params["width"].value * 10  # Convert cm to mm
        d = self._params["depth"].value * 10
        t = self._params["thickness"].value * 10
        oz = self._params["offset_z"].value * 10

        # Simple shelf with slight edge chamfer
        shelf = (
            cq.Workplane("XY")
            .rect(w, d)
            .extrude(t)
            .edges(">Z")
            .chamfer(max(0.5, t * 0.1))
            .translate((0, 0, oz))
        )
        return shelf


class SidePanel(Part):
    """
    Vertical side panel of the shelf unit.

    Provides structural support and contains the shelves.
    """

    height = Param(180, min=60, max=250, unit="cm", description="Unit height")
    depth = Param(30, min=15, max=60, unit="cm", description="Panel depth (Y)")
    thickness = Param(2, min=1, max=4, unit="cm", description="Panel thickness")

    # Positioning (left or right side)
    offset_x = Param(0, min=-100, max=100, unit="cm", description="X position")

    def build(self) -> cq.Workplane:
        """Build the side panel as a vertical slab."""
        h = self._params["height"].value * 10
        d = self._params["depth"].value * 10
        t = self._params["thickness"].value * 10
        ox = self._params["offset_x"].value * 10

        # Vertical panel
        panel = (
            cq.Workplane("XZ")
            .rect(d, h)
            .extrude(t)
            .edges("|Y")
            .chamfer(max(0.5, t * 0.1))
            .translate((ox, 0, h / 2))
        )
        return panel


class BackPanel(Part):
    """
    Optional back panel for stability and aesthetics.

    Thin panel that spans the width and height of the unit.
    """

    width = Param(80, min=40, max=200, unit="cm", description="Back panel width")
    height = Param(180, min=60, max=250, unit="cm", description="Back panel height")
    thickness = Param(0.5, min=0.3, max=1.5, unit="cm", description="Panel thickness")
    depth = Param(
        30, min=15, max=60, unit="cm", description="Unit depth (for positioning)"
    )

    def build(self) -> cq.Workplane:
        """Build the back panel."""
        w = self._params["width"].value * 10
        h = self._params["height"].value * 10
        t = self._params["thickness"].value * 10
        d = self._params["depth"].value * 10

        # Back panel at rear of unit
        panel = (
            cq.Workplane("XZ")
            .rect(w, h)
            .extrude(t)
            .translate((0, -d / 2 + t / 2, h / 2))
        )
        return panel


class Shelf(Assembly):
    """
    A complete parametric bookshelf/storage unit.

    This is a more complex Universal Code definition demonstrating:
    - Variable number of parts (configurable shelf count)
    - Optional components (back panel)
    - Derived dimensions (shelf spacing calculated from height/count)

    Components:
    - 2 side panels (left and right)
    - N shelves (configurable, default 5)
    - 1 back panel (optional)

    Constraints:
    - Fixed to ground (or wall-mounted option)
    - Each shelf supports 25kg
    - Shelves connected to side panels

    Example:
        # Create default shelf
        shelf = Shelf()

        # Create tall bookshelf with 7 shelves
        shelf = Shelf(height=220, shelf_count=7)

        # Update parameters
        shelf.update_params(width=100, depth=35)
    """

    # Primary parameters
    width = Param(80, min=40, max=200, unit="cm", description="Total width of unit")
    height = Param(180, min=60, max=250, unit="cm", description="Total height of unit")
    depth = Param(
        30, min=15, max=60, unit="cm", description="Depth of shelves (front to back)"
    )
    shelf_thickness = Param(
        2, min=1, max=4, unit="cm", description="Thickness of shelf panels"
    )
    side_thickness = Param(
        2, min=1, max=4, unit="cm", description="Thickness of side panels"
    )
    shelf_count = Param(
        5,
        min=2,
        max=10,
        unit="count",
        description="Number of shelves (including top/bottom)",
    )
    has_back = Param(
        1, min=0, max=1, unit="bool", description="Include back panel (0=no, 1=yes)"
    )

    # Material
    material = Material.WOOD_OAK

    def __init__(self, **kwargs):
        """Initialize shelf with optional parameter overrides."""
        super().__init__(**kwargs)
        self._build_parts()
        self._build_constraints()

    def _build_parts(self):
        """Create all child parts based on current parameters."""
        self._parts.clear()

        # Get current parameter values
        width = self._params["width"].value
        height = self._params["height"].value
        depth = self._params["depth"].value
        shelf_t = self._params["shelf_thickness"].value
        side_t = self._params["side_thickness"].value
        shelf_count = int(self._params["shelf_count"].value)
        has_back = self._params["has_back"].value >= 0.5

        # Internal width (between side panels)
        inner_width = width - 2 * side_t

        # Side panels (left and right)
        self.left_side = SidePanel(
            height=height,
            depth=depth,
            thickness=side_t,
            offset_x=-width / 2 + side_t / 2,
        )
        self.add_part("side_left", self.left_side)

        self.right_side = SidePanel(
            height=height,
            depth=depth,
            thickness=side_t,
            offset_x=width / 2 - side_t / 2,
        )
        self.add_part("side_right", self.right_side)

        # Shelves - evenly distributed
        # First shelf at bottom, last at top
        self.shelves = []
        for i in range(shelf_count):
            # Calculate height for this shelf
            if shelf_count > 1:
                shelf_z = (height - shelf_t) * i / (shelf_count - 1)
            else:
                shelf_z = 0

            shelf = ShelfPanel(
                width=inner_width,
                depth=depth,
                thickness=shelf_t,
                offset_z=shelf_z,
            )
            self.shelves.append(shelf)
            self.add_part(f"shelf_{i + 1}", shelf)

        # Optional back panel
        self.back = None
        if has_back:
            self.back = BackPanel(
                width=inner_width,
                height=height - shelf_t,  # Leave room for top shelf
                thickness=0.5,
                depth=depth,
            )
            self.add_part("back", self.back)

    def _build_constraints(self):
        """Add physics constraints."""
        self._constraints.clear()

        # Side panels fixed to ground
        self.add_constraint(Constraint.fixed_to_ground(self.left_side, self.right_side))

        # Each shelf supports weight
        for shelf in self.shelves:
            self.add_constraint(Constraint.supports(shelf, load=25))  # 25 kg per shelf

        # Shelves connected to side panels
        for shelf in self.shelves:
            self.add_constraint(Constraint.connects(shelf, self.left_side))
            self.add_constraint(Constraint.connects(shelf, self.right_side))

        # Back panel connected to sides (if present)
        if self.back:
            self.add_constraint(Constraint.connects(self.back, self.left_side))
            self.add_constraint(Constraint.connects(self.back, self.right_side))

    def update_params(self, **kwargs):
        """
        Update parameters and rebuild parts.

        Args:
            **kwargs: Parameter name-value pairs
        """
        for name, value in kwargs.items():
            if name in self._params:
                self._params[name].value = value

        # Rebuild parts with new values
        self._build_parts()
        self._build_constraints()
        self._solid = None  # Invalidate cache

    def get_material_color(self) -> str:
        """Get the material color for visualization."""
        return self.material.props.color

    def get_bill_of_materials(self) -> dict:
        """
        Generate bill of materials for manufacturing.

        Returns:
            Dictionary with part counts and dimensions
        """
        width = self._params["width"].value
        height = self._params["height"].value
        depth = self._params["depth"].value
        shelf_t = self._params["shelf_thickness"].value
        side_t = self._params["side_thickness"].value
        shelf_count = int(self._params["shelf_count"].value)
        has_back = self._params["has_back"].value >= 0.5

        inner_width = width - 2 * side_t

        parts = [
            {
                "name": "Side Panel",
                "quantity": 2,
                "dimensions": f"{side_t}cm x {depth}cm x {height}cm",
            },
            {
                "name": "Shelf",
                "quantity": shelf_count,
                "dimensions": f"{inner_width:.1f}cm x {depth}cm x {shelf_t}cm",
            },
        ]

        if has_back:
            parts.append(
                {
                    "name": "Back Panel",
                    "quantity": 1,
                    "dimensions": f"{inner_width:.1f}cm x {height - shelf_t:.1f}cm x 0.5cm",
                }
            )

        return {
            "material": self.material.props.name,
            "parts": parts,
        }
