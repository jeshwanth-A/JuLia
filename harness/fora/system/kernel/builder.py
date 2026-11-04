"""
Universal Code Builder — Generates 3D geometry from Universal Code.

This module bridges the Universal Code DSL and the cadquery B-Rep engine.
It handles:
- Building complete models from Universal Code definitions
- Parameter management and updates
- Export to various formats (STEP, STL)
- Mesh generation for visualization
"""

from typing import TYPE_CHECKING, Dict, Tuple, Optional
import numpy as np

if TYPE_CHECKING:
    import cadquery as cq
    from .universal_code import Part, Param


class UniversalCodeBuilder:
    """
    Builds 3D geometry from Universal Code definitions using cadquery.

    This is the main interface between the Universal Code DSL and
    the 3D geometry engine.

    Example:
        chair = Chair(seat_width=50)
        builder = UniversalCodeBuilder(chair)

        # Get mesh for visualization
        mesh = builder.to_pyvista_mesh()

        # Update parameters
        builder.set_param("seat_width", 55)
        mesh = builder.to_pyvista_mesh()  # Rebuilds with new value

        # Export
        builder.export_step("chair.step")
    """

    def __init__(self, model: "Part"):
        """
        Initialize builder with a Universal Code model.

        Args:
            model: A Part or Assembly instance
        """
        self.model = model
        self._mesh_cache: Optional[Tuple[np.ndarray, np.ndarray]] = None
        self._mesh_tolerance: float = 0.1

    def build(self) -> "cq.Workplane":
        """
        Build the complete model.

        Returns:
            Workplane containing the solid
        """
        return self.model.get_solid()

    def rebuild(self) -> "cq.Workplane":
        """
        Force rebuild the model.

        Clears all caches and rebuilds from scratch.

        Returns:
            CadQuery Workplane containing the solid
        """
        self._mesh_cache = None
        return self.model.rebuild()

    def get_params(self) -> Dict[str, "Param"]:
        """
        Get all parameters from the model.

        Returns:
            Dictionary of parameter name to Param object
        """
        return self.model.get_params()

    def set_param(self, name: str, value: float):
        """
        Set a parameter value.

        This invalidates caches and will trigger rebuild on next access.

        Args:
            name: Parameter name
            value: New value (will be clamped to param's min/max)
        """
        try:
            self.model.set_param(name, value)
        finally:
            self._mesh_cache = None

    def set_params(self, **kwargs):
        """
        Set multiple parameters at once.

        Args:
            **kwargs: Parameter name-value pairs
        """
        try:
            for name, value in kwargs.items():
                self.model.set_param(name, value)
        finally:
            self._mesh_cache = None

    def to_mesh(self, tolerance: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
        """
        Get mesh representation for visualization.

        Args:
            tolerance: Tessellation tolerance (lower = finer mesh)

        Returns:
            Tuple of (vertices, faces) as numpy arrays
        """
        # Use cache if tolerance matches
        if self._mesh_cache is not None and self._mesh_tolerance == tolerance:
            return self._mesh_cache

        mesh = self.model.to_mesh(tolerance)
        self._mesh_cache = mesh
        self._mesh_tolerance = tolerance
        return mesh

    def to_mesh_data(self, tolerance: float = 0.1) -> Dict[str, list]:
        """
        Return flattened mesh data payload for web clients.

        Args:
            tolerance: Tessellation tolerance (lower = finer mesh)

        Returns:
            Dictionary containing flattened vertices, normals, and face indices.
        """
        vertices, faces = self.to_mesh(tolerance)
        vertices_array = np.asarray(vertices, dtype=float)
        faces_array = np.asarray(faces, dtype=np.int64)

        normals = np.zeros_like(vertices_array, dtype=float)
        if len(faces_array) and len(vertices_array):
            triangles = vertices_array[faces_array]
            face_normals = np.cross(
                triangles[:, 1] - triangles[:, 0],
                triangles[:, 2] - triangles[:, 0],
            )
            lengths = np.linalg.norm(face_normals, axis=1)
            valid = lengths > 1e-12
            face_normals[valid] = face_normals[valid] / lengths[valid, None]

            for index, face in enumerate(faces_array):
                normals[face] += face_normals[index]

            normal_lengths = np.linalg.norm(normals, axis=1)
            valid_normals = normal_lengths > 1e-12
            normals[valid_normals] = (
                normals[valid_normals] / normal_lengths[valid_normals, None]
            )

        return {
            "vertices": vertices_array.reshape(-1).astype(float).tolist(),
            "normals": normals.reshape(-1).astype(float).tolist(),
            "faces": faces_array.reshape(-1).astype(int).tolist(),
        }

    def to_pyvista_mesh(self, tolerance: float = 0.1):
        """
        Get PyVista mesh for visualization.

        Args:
            tolerance: Tessellation tolerance

        Returns:
            pyvista.PolyData mesh
        """
        return self.model.to_pyvista_mesh(tolerance)

    def export_step(self, filename: str):
        """
        Export to STEP format.

        STEP preserves the exact B-Rep geometry and is suitable for:
        - Engineering and manufacturing software
        - CNC machining
        - Engineering analysis

        Args:
            filename: Output file path (should end in .step or .stp)
        """
        import cadquery as cq

        solid = self.build()
        cq.exporters.export(solid, filename)
        print(f"Exported STEP to: {filename}")

    def export_stl(self, filename: str, tolerance: float = 0.01):
        """
        Export to STL format.

        STL is a tessellated mesh format suitable for:
        - 3D printing
        - Visualization
        - Game engines

        Args:
            filename: Output file path (should end in .stl)
            tolerance: Tessellation tolerance (lower = more triangles)
        """
        import cadquery as cq

        solid = self.build()
        cq.exporters.export(solid, filename, tolerance=tolerance)
        print(f"Exported STL to: {filename}")

    def export_obj(self, filename: str, tolerance: float = 0.01):
        """
        Export to OBJ format.

        OBJ is a common mesh format supported by most 3D software.

        Args:
            filename: Output file path (should end in .obj)
            tolerance: Tessellation tolerance
        """
        vertices, faces = self.to_mesh(tolerance)

        with open(filename, "w") as f:
            f.write("# JuLia OBJ Export\n")
            f.write(f"# Vertices: {len(vertices)}, Faces: {len(faces)}\n\n")

            # Write vertices
            for v in vertices:
                f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")

            f.write("\n")

            # Write faces (OBJ uses 1-based indexing)
            for face in faces:
                f.write(f"f {face[0] + 1} {face[1] + 1} {face[2] + 1}\n")

        print(f"Exported OBJ to: {filename}")

    def get_bounding_box(
        self,
    ) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
        """
        Get the bounding box of the model.

        Returns:
            Tuple of (min_point, max_point) where each point is (x, y, z)
        """
        solid = self.build()
        bb = solid.val().BoundingBox()
        return ((bb.xmin, bb.ymin, bb.zmin), (bb.xmax, bb.ymax, bb.zmax))

    def get_center(self) -> Tuple[float, float, float]:
        """
        Get the center point of the model's bounding box.

        Returns:
            (x, y, z) center point
        """
        (xmin, ymin, zmin), (xmax, ymax, zmax) = self.get_bounding_box()
        return ((xmin + xmax) / 2, (ymin + ymax) / 2, (zmin + zmax) / 2)

    def get_size(self) -> Tuple[float, float, float]:
        """
        Get the size of the model's bounding box.

        Returns:
            (width, depth, height) dimensions
        """
        (xmin, ymin, zmin), (xmax, ymax, zmax) = self.get_bounding_box()
        return (xmax - xmin, ymax - ymin, zmax - zmin)
