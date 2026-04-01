"""
Chair - A complete parametric chair defined in Universal Code.

This serves as the template for how all models should be defined.
It demonstrates:
- Parametric dimensions with ranges
- Hierarchical assembly (Chair contains Legs, Seat, Back)
- Material assignment
- Physics constraints

The chair can be fully customized via parameters while maintaining
structural integrity through constraints.
"""

import cadquery as cq
from ..core import Part, Assembly, Param, Material, Constraint


class ChairLeg(Part):
    """
    A single chair leg.

    The leg is a rectangular prism with chamfered edges.
    Position is controlled by offset parameters.
    """

    height = Param(45, min=30, max=60, unit="cm", description="Leg height")
    thickness = Param(
        4, min=2, max=8, unit="cm", description="Leg thickness (square cross-section)"
    )

    # Position offset (set by parent assembly)
    offset_x = Param(
        0, min=-100, max=100, unit="cm", description="X offset from center"
    )
    offset_y = Param(
        0, min=-100, max=100, unit="cm", description="Y offset from center"
    )

    def build(self) -> cq.Workplane:
        """Build the leg as a chamfered rectangular prism."""
        # Access parameters via _params dict to avoid class attribute shadowing
        h = self._params["height"].value * 10  # Convert cm to mm
        t = self._params["thickness"].value * 10
        ox = self._params["offset_x"].value * 10
        oy = self._params["offset_y"].value * 10

        # Square leg with chamfered edges for aesthetics
        leg = (
            cq.Workplane("XY")
            .rect(t, t)
            .extrude(h)
            .edges("|Z")
            .chamfer(max(1, t * 0.08))  # Chamfer vertical edges
            .translate((ox, oy, 0))
        )
        return leg


class ChairSeat(Part):
    """
    The seat of the chair.

    A rectangular slab with rounded corners and filleted top edge.
    """

    width = Param(45, min=35, max=60, unit="cm", description="Seat width (X dimension)")
    depth = Param(40, min=30, max=50, unit="cm", description="Seat depth (Y dimension)")
    thickness = Param(3, min=2, max=5, unit="cm", description="Seat thickness")
    height = Param(
        45, min=30, max=60, unit="cm", description="Height from ground to seat top"
    )

    def build(self) -> cq.Workplane:
        """Build the seat as a rounded rectangular slab."""
        # Access parameters via _params dict
        w = self._params["width"].value * 10  # Convert cm to mm
        d = self._params["depth"].value * 10
        t = self._params["thickness"].value * 10
        h = self._params["height"].value * 10

        # Rounded rectangle seat with filleted top edge
        fillet_radius = min(15, w * 0.08, d * 0.08)
        top_fillet = max(1, t * 0.15)

        seat = (
            cq.Workplane("XY")
            .rect(w, d)
            .extrude(t)
            .edges("|Z")
            .fillet(max(1, fillet_radius))  # Round the corners
            .edges(">Z")
            .fillet(top_fillet)  # Round top edge for comfort
            .translate((0, 0, h - t))  # Position at correct height
        )
        return seat


class ChairBack(Part):
    """
    The backrest of the chair.

    A vertical panel attached to the back of the seat.
    Slightly curved for ergonomics (approximated as flat in this version).
    """

    width = Param(45, min=35, max=60, unit="cm", description="Back width")
    height = Param(35, min=25, max=50, unit="cm", description="Back height above seat")
    thickness = Param(2.5, min=1.5, max=4, unit="cm", description="Back thickness")
    seat_height = Param(
        45, min=30, max=60, unit="cm", description="Seat height (for positioning)"
    )
    seat_depth = Param(
        40, min=30, max=50, unit="cm", description="Seat depth (for positioning)"
    )
    tilt = Param(5, min=0, max=15, unit="deg", description="Backward tilt angle")

    def build(self) -> cq.Workplane:
        """Build the back as a vertical panel."""
        # Access parameters via _params dict
        w = self._params["width"].value * 10  # Convert cm to mm
        h = self._params["height"].value * 10
        t = self._params["thickness"].value * 10
        sh = self._params["seat_height"].value * 10
        sd = self._params["seat_depth"].value * 10
        tilt = self._params["tilt"].value

        # Back panel - positioned at rear of seat
        # Y offset: back of seat is at -depth/2, panel center is at that - thickness/2
        y_pos = -sd / 2 + t / 2
        z_pos = sh + h / 2  # Centered vertically above seat

        fillet_radius = max(1, min(10, w * 0.05, h * 0.05))

        back = (
            cq.Workplane("XZ")
            .rect(w, h)
            .extrude(t)
            .edges("|Y")
            .fillet(fillet_radius)  # Round edges
            .translate((0, y_pos, z_pos))
        )
        if tilt:
            back = back.rotate((0, y_pos, sh), (1, y_pos, sh), tilt)
        return back


class Chair(Assembly):
    """
    A complete parametric chair.

    This is the Universal Code definition - it contains all
    information needed to generate, test, and manufacture the chair.

    Components:
    - 4 legs (ChairLeg)
    - 1 seat (ChairSeat)
    - 1 backrest (ChairBack)

    Constraints:
    - Legs fixed to ground
    - Seat supports 120kg load
    - Back connected to seat

    Example:
        # Create default chair
        chair = Chair()

        # Create custom chair
        chair = Chair(seat_width=50, seat_height=48)

        # Update parameters
        chair.update_params(seat_width=55)
    """

    # Primary parameters (user-facing)
    seat_width = Param(45, min=35, max=60, unit="cm", description="Width of the seat")
    seat_depth = Param(
        40, min=30, max=50, unit="cm", description="Depth of the seat (front to back)"
    )
    seat_height = Param(
        45, min=30, max=60, unit="cm", description="Height from floor to seat surface"
    )
    seat_thickness = Param(
        3, min=2, max=5, unit="cm", description="Thickness of the seat slab"
    )

    back_height = Param(
        35, min=25, max=50, unit="cm", description="Height of the backrest above seat"
    )
    back_thickness = Param(
        2.5, min=1.5, max=4, unit="cm", description="Thickness of the backrest"
    )
    back_tilt = Param(
        5, min=0, max=15, unit="deg", description="Backward tilt angle of backrest"
    )

    leg_thickness = Param(
        4, min=2, max=8, unit="cm", description="Cross-section size of each leg"
    )

    # Material
    material = Material.WOOD_OAK

    def __init__(self, **kwargs):
        """Initialize chair with optional parameter overrides."""
        super().__init__(**kwargs)
        self._build_parts()
        self._build_constraints()

    def _build_parts(self):
        """Create all child parts based on current parameters."""
        # Clear existing parts
        self._parts.clear()

        # Get current parameter values via _params dict
        sw = self._params["seat_width"].value
        sd = self._params["seat_depth"].value
        sh = self._params["seat_height"].value
        st = self._params["seat_thickness"].value
        bh = self._params["back_height"].value
        bt = self._params["back_thickness"].value
        btilt = self._params["back_tilt"].value
        lt = self._params["leg_thickness"].value

        # Seat
        self.seat = ChairSeat(
            width=sw,
            depth=sd,
            thickness=st,
            height=sh,
        )
        self.add_part("seat", self.seat)

        # Back
        self.back = ChairBack(
            width=sw * 0.95,  # Slightly narrower than seat
            height=bh,
            thickness=bt,
            seat_height=sh,
            seat_depth=sd,
            tilt=btilt,
        )
        self.add_part("back", self.back)

        # Four legs - positioned at corners with inset from edge
        leg_inset_mm = lt * 10 + 10  # Inset from edge in mm
        half_w = sw / 2 - leg_inset_mm / 10  # Convert back to cm for offset
        half_d = sd / 2 - leg_inset_mm / 10

        positions = [
            (-half_w, -half_d, "back_left"),
            (half_w, -half_d, "back_right"),
            (-half_w, half_d, "front_left"),
            (half_w, half_d, "front_right"),
        ]

        self.legs = []
        for ox, oy, name in positions:
            leg = ChairLeg(
                height=sh - st,  # Legs go up to bottom of seat
                thickness=lt,
                offset_x=ox,
                offset_y=oy,
            )
            self.legs.append(leg)
            self.add_part(f"leg_{name}", leg)

    def _build_constraints(self):
        """Add physics constraints."""
        self._constraints.clear()

        # Legs are fixed to ground (stability)
        self.add_constraint(Constraint.fixed_to_ground(*self.legs))

        # Seat supports weight (load capacity)
        self.add_constraint(Constraint.supports(self.seat, load=120))  # 120 kg

        # Back connected to seat
        self.add_constraint(Constraint.connects(self.back, self.seat))

        # Legs connected to seat
        for leg in self.legs:
            self.add_constraint(Constraint.connects(leg, self.seat))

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
        sw = self._params["seat_width"].value
        sd = self._params["seat_depth"].value
        sh = self._params["seat_height"].value
        st = self._params["seat_thickness"].value
        bh = self._params["back_height"].value
        bt = self._params["back_thickness"].value
        lt = self._params["leg_thickness"].value

        return {
            "material": self.material.props.name,
            "parts": [
                {
                    "name": "Seat",
                    "quantity": 1,
                    "dimensions": f"{sw}cm x {sd}cm x {st}cm",
                },
                {
                    "name": "Backrest",
                    "quantity": 1,
                    "dimensions": f"{sw * 0.95:.1f}cm x {bh}cm x {bt}cm",
                },
                {
                    "name": "Leg",
                    "quantity": 4,
                    "dimensions": f"{lt}cm x {lt}cm x {sh - st:.1f}cm",
                },
            ],
        }
