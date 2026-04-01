"""
JuLia - Universal Code 3D Modeling System

Unified query-driven workflow:
- Query + response as the primary conversation flow
- Vision assets (images/files/sketches/models) as reusable context
- Context manager for vagueness capture and fast turn previews

The core innovation is the Universal Code - a Python DSL that encodes
everything needed to generate, test, and manufacture 3D objects.
"""

__version__ = "0.1.0"
__author__ = "JuLia Team"

from .core import (
    Param,
    Part,
    Assembly,
    Material,
    MaterialProperties,
    Constraint,
    ConstraintType,
    UniversalCodeBuilder,
    TestStore,
    ComputeBridge,
)

from .models import Chair

__all__ = [
    # Version info
    "__version__",
    "__author__",
    # Core DSL
    "Param",
    "Part",
    "Assembly",
    # Materials and Constraints
    "Material",
    "MaterialProperties",
    "Constraint",
    "ConstraintType",
    # Builder
    "UniversalCodeBuilder",
    "TestStore",
    "ComputeBridge",
    # Models
    "Chair",
]
