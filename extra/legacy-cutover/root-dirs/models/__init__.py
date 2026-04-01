"""
JuLia Models - Example Universal Code Definitions

This module contains example models that demonstrate how to define
3D objects using the Universal Code DSL.

Available Models:
- Chair: Parametric chair with seat, back, and 4 legs
- Table: Parametric table with tabletop, 4 legs, and optional aprons
- Shelf: Parametric bookshelf with configurable shelf count
"""

from .chair import Chair, ChairLeg, ChairSeat, ChairBack
from .table import Table, TableLeg, TableTop, TableApron
from .shelf import Shelf, ShelfPanel, SidePanel, BackPanel

__all__ = [
    # Chair
    "Chair",
    "ChairLeg",
    "ChairSeat",
    "ChairBack",
    # Table
    "Table",
    "TableLeg",
    "TableTop",
    "TableApron",
    # Shelf
    "Shelf",
    "ShelfPanel",
    "SidePanel",
    "BackPanel",
]
