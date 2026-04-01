"""
Table - A parametric table defined in Universal Code.

Demonstrates the same pattern as Chair but with different geometry:
- Rectangular tabletop with optional rounded corners
- Four legs positioned at corners
- Configurable apron (support rails under the tabletop)

This model shows how the Universal Code pattern scales to different
furniture types while maintaining consistency.
"""

import cadquery as cq
from ..core import Part, Assembly, Param, Material, Constraint


class TableLeg(Part):
    """
    A single table leg.

    Table legs are taller and thicker than chair legs.
    They support the tabletop and optional apron.
    """

    height = Param(72, min=50, max=110, unit="cm", description="Leg height")
    thickness = Param(
        6, min=3, max=12, unit="cm", description="Leg thickness (square cross-section)"
    )

    # Position offset (set by parent assembly)
    offset_x = Param(
        0, min=-200, max=200, unit="cm", description="X offset from center"
    )
    offset_y = Param(
        0, min=-200, max=200, unit="cm", description="Y offset from center"
    )

    def build(self) -> cq.Workplane:
        """Build the leg as a tapered rectangular prism."""
        h = self._params["height"].value * 10  # Convert cm to mm
        t = self._params["thickness"].value * 10
        ox = self._params["offset_x"].value * 10
        oy = self._params["offset_y"].value * 10

        # Simple rectangular leg (loft doesn't work well with chamfer)
        # Use a straight leg with chamfered edges
        leg = (
            cq.Workplane("XY")
            .rect(t, t)
            .extrude(h)
            .edges("|Z")
            .chamfer(max(1, t * 0.05))  # Subtle chamfer on vertical edges
            .translate((ox, oy, 0))
        )
        return leg


class TableTop(Part):
    """
    The tabletop surface.

    A rectangular slab with optional rounded corners and
    a subtle edge profile for aesthetics.
    """

    length = Param(
        150, min=80, max=300, unit="cm", description="Table length (X dimension)"
    )
    width = Param(
        90, min=60, max=150, unit="cm", description="Table width (Y dimension)"
    )
    thickness = Param(4, min=2, max=8, unit="cm", description="Tabletop thickness")
    height = Param(
        75, min=50, max=110, unit="cm", description="Height from floor to top surface"
    )
    corner_radius = Param(
        2, min=0, max=10, unit="cm", description="Corner rounding radius"
    )

    def build(self) -> cq.Workplane:
        """Build the tabletop as a rounded rectangular slab."""
        l = self._params["length"].value * 10  # Convert cm to mm
        w = self._params["width"].value * 10
        t = self._params["thickness"].value * 10
        h = self._params["height"].value * 10
        cr = self._params["corner_radius"].value * 10

        # Build tabletop with rounded corners
        if cr > 0:
            top = (
                cq.Workplane("XY")
                .rect(l, w)
                .extrude(t)
                .edges("|Z")
                .fillet(min(cr, l * 0.2, w * 0.2))  # Rounded corners
                .edges(">Z")
                .fillet(max(1, t * 0.1))  # Subtle top edge profile
                .translate((0, 0, h - t))  # Position at correct height
            )
        else:
            top = (
                cq.Workplane("XY")
                .rect(l, w)
                .extrude(t)
                .edges(">Z")
                .chamfer(max(1, t * 0.1))  # Chamfered edge if no rounding
                .translate((0, 0, h - t))
            )
        return top


class TableApron(Part):
    """
    Support rail under the tabletop.

    Aprons connect the legs and provide structural support.
    There are typically 4 aprons (2 long sides, 2 short sides).
    """

    length = Param(100, min=30, max=280, unit="cm", description="Apron length")
    height = Param(8, min=4, max=15, unit="cm", description="Apron height")
    thickness = Param(2, min=1, max=4, unit="cm", description="Apron thickness")

    # Positioning
    offset_x = Param(0, min=-200, max=200, unit="cm", description="X position")
    offset_y = Param(0, min=-200, max=200, unit="cm", description="Y position")
    offset_z = Param(0, min=0, max=110, unit="cm", description="Z position (bottom)")
    rotation = Param(0, min=0, max=90, unit="deg", description="Rotation around Z axis")

    def build(self) -> cq.Workplane:
        """Build the apron as a rectangular beam."""
        l = self._params["length"].value * 10
        h = self._params["height"].value * 10
        t = self._params["thickness"].value * 10
        ox = self._params["offset_x"].value * 10
        oy = self._params["offset_y"].value * 10
        oz = self._params["offset_z"].value * 10
        rot = self._params["rotation"].value

        # Simple rectangular beam with chamfered edges
        apron = cq.Workplane("XY").box(l, t, h).edges("|Z").chamfer(max(0.5, t * 0.1))

        # Rotate if needed (for side aprons)
        if rot != 0:
            apron = apron.rotate((0, 0, 0), (0, 0, 1), rot)

        apron = apron.translate((ox, oy, oz + h / 2))
        return apron


class Table(Assembly):
    """
    A complete parametric table.

    This is the Universal Code definition for a dining/work table.
    It demonstrates how assemblies can have different configurations.

    Components:
    - 1 tabletop (TableTop)
    - 4 legs (TableLeg)
    - 4 aprons (TableApron) - optional structural support

    Constraints:
    - Legs fixed to ground
    - Tabletop supports 50kg distributed load
    - Aprons connected to legs and tabletop

    Example:
        # Create default table
        table = Table()

        # Create custom dining table
        table = Table(length=180, width=100, height=76)

        # Update parameters
        table.update_params(length=200)
    """

    # Primary parameters (user-facing)
    length = Param(
        150, min=80, max=300, unit="cm", description="Table length (X dimension)"
    )
    width = Param(
        90, min=60, max=150, unit="cm", description="Table width (Y dimension)"
    )
    height = Param(
        75, min=50, max=110, unit="cm", description="Height from floor to top surface"
    )
    top_thickness = Param(4, min=2, max=8, unit="cm", description="Tabletop thickness")
    corner_radius = Param(
        2, min=0, max=10, unit="cm", description="Corner rounding radius"
    )
    leg_thickness = Param(
        6, min=3, max=12, unit="cm", description="Leg cross-section size"
    )
    has_aprons = Param(
        1, min=0, max=1, unit="bool", description="Include aprons (0=no, 1=yes)"
    )
    apron_height = Param(8, min=4, max=15, unit="cm", description="Apron rail height")

    # Material
    material = Material.WOOD_OAK

    def __init__(self, **kwargs):
        """Initialize table with optional parameter overrides."""
        super().__init__(**kwargs)
        self._build_parts()
        self._build_constraints()

    def _build_parts(self):
        """Create all child parts based on current parameters."""
        self._parts.clear()

        # Get current parameter values
        length = self._params["length"].value
        width = self._params["width"].value
        height = self._params["height"].value
        top_t = self._params["top_thickness"].value
        corner_r = self._params["corner_radius"].value
        leg_t = self._params["leg_thickness"].value
        has_aprons = self._params["has_aprons"].value >= 0.5
        apron_h = self._params["apron_height"].value

        # Tabletop
        self.top = TableTop(
            length=length,
            width=width,
            thickness=top_t,
            height=height,
            corner_radius=corner_r,
        )
        self.add_part("top", self.top)

        # Calculate leg positions - inset from corners
        leg_inset = leg_t + 2  # Inset from edge in cm
        half_l = length / 2 - leg_inset
        half_w = width / 2 - leg_inset

        # Four legs
        positions = [
            (-half_l, -half_w, "back_left"),
            (half_l, -half_w, "back_right"),
            (-half_l, half_w, "front_left"),
            (half_l, half_w, "front_right"),
        ]

        leg_height = height - top_t  # Legs go up to bottom of tabletop

        self.legs = []
        for ox, oy, name in positions:
            leg = TableLeg(
                height=leg_height,
                thickness=leg_t,
                offset_x=ox,
                offset_y=oy,
            )
            self.legs.append(leg)
            self.add_part(f"leg_{name}", leg)

        # Optional aprons
        self.aprons = []
        if has_aprons:
            apron_z = height - top_t - apron_h - 2  # Position just below tabletop
            apron_t = 2  # Apron thickness in cm

            # Long aprons (along X axis, front and back)
            apron_length_x = length - 2 * leg_inset - leg_t
            for y_pos, name in [(half_w, "front"), (-half_w, "back")]:
                apron = TableApron(
                    length=apron_length_x,
                    height=apron_h,
                    thickness=apron_t,
                    offset_x=0,
                    offset_y=y_pos,
                    offset_z=apron_z,
                    rotation=0,
                )
                self.aprons.append(apron)
                self.add_part(f"apron_{name}", apron)

            # Short aprons (along Y axis, left and right)
            apron_length_y = width - 2 * leg_inset - leg_t
            for x_pos, name in [(-half_l, "left"), (half_l, "right")]:
                apron = TableApron(
                    length=apron_length_y,
                    height=apron_h,
                    thickness=apron_t,
                    offset_x=x_pos,
                    offset_y=0,
                    offset_z=apron_z,
                    rotation=90,
                )
                self.aprons.append(apron)
                self.add_part(f"apron_{name}", apron)

    def _build_constraints(self):
        """Add physics constraints."""
        self._constraints.clear()

        # Legs are fixed to ground
        self.add_constraint(Constraint.fixed_to_ground(*self.legs))

        # Tabletop supports distributed load
        self.add_constraint(Constraint.supports(self.top, load=50))  # 50 kg

        # Legs connected to tabletop
        for leg in self.legs:
            self.add_constraint(Constraint.connects(leg, self.top))

        # Aprons connected only to their nearest leg pair
        apron_leg_pairs = {
            "apron_front": ("leg_front_left", "leg_front_right"),
            "apron_back": ("leg_back_left", "leg_back_right"),
            "apron_left": ("leg_front_left", "leg_back_left"),
            "apron_right": ("leg_front_right", "leg_back_right"),
        }
        for apron_name, leg_names in apron_leg_pairs.items():
            apron = self.get_part(apron_name)
            if apron is None:
                continue
            for leg_name in leg_names:
                leg = self.get_part(leg_name)
                if leg is not None:
                    self.add_constraint(Constraint.connects(apron, leg))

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
        length = self._params["length"].value
        width = self._params["width"].value
        height = self._params["height"].value
        top_t = self._params["top_thickness"].value
        leg_t = self._params["leg_thickness"].value
        apron_h = self._params["apron_height"].value
        has_aprons = self._params["has_aprons"].value >= 0.5

        leg_height = height - top_t

        parts = [
            {
                "name": "Tabletop",
                "quantity": 1,
                "dimensions": f"{length}cm x {width}cm x {top_t}cm",
            },
            {
                "name": "Leg",
                "quantity": 4,
                "dimensions": f"{leg_t}cm x {leg_t}cm x {leg_height:.1f}cm",
            },
        ]

        if has_aprons:
            leg_inset = leg_t + 2
            apron_length_x = length - 2 * leg_inset - leg_t
            apron_length_y = width - 2 * leg_inset - leg_t
            parts.extend(
                [
                    {
                        "name": "Long Apron",
                        "quantity": 2,
                        "dimensions": f"{apron_length_x:.1f}cm x 2cm x {apron_h}cm",
                    },
                    {
                        "name": "Short Apron",
                        "quantity": 2,
                        "dimensions": f"{apron_length_y:.1f}cm x 2cm x {apron_h}cm",
                    },
                ]
            )

        return {
            "material": self.material.props.name,
            "parts": parts,
        }
