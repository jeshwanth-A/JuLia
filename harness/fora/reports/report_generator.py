"""
JuLia Report Generator - Create Stage Reports

This module generates manufacturing reports, assembly instructions,
and documentation for 3D models.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum, auto


class ReportType(Enum):
    """Types of reports that can be generated."""

    MANUFACTURING = auto()
    ASSEMBLY = auto()
    BILL_OF_MATERIALS = auto()
    QUALITY_CHECKLIST = auto()
    COST_ESTIMATE = auto()


@dataclass
class ReportSection:
    """A section of a report."""

    id: str
    title: str
    content: str  # HTML content
    subsections: List["ReportSection"] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "subsections": [s.to_dict() for s in self.subsections],
        }


@dataclass
class Report:
    """
    A complete report document.

    Reports contain sections with rich HTML content,
    suitable for display and export.
    """

    title: str
    report_type: ReportType
    sections: List[ReportSection] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def add_section(self, section: ReportSection):
        """Add a section to the report."""
        self.sections.append(section)

    def get_section(self, section_id: str) -> Optional[ReportSection]:
        """Get a section by ID."""
        for section in self.sections:
            if section.id == section_id:
                return section
            for subsection in section.subsections:
                if subsection.id == section_id:
                    return subsection
        return None

    def to_html(self) -> str:
        """Generate complete HTML document."""
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>{self.title}</title>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    max-width: 900px;
                    margin: 0 auto;
                    padding: 20px;
                    color: #333;
                }}
                h1 {{ color: #2c3e50; border-bottom: 2px solid #3498db; }}
                h2 {{ color: #34495e; }}
                table {{ border-collapse: collapse; width: 100%; }}
                th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                th {{ background-color: #3498db; color: white; }}
                tr:nth-child(even) {{ background-color: #f2f2f2; }}
            </style>
        </head>
        <body>
            <h1>{self.title}</h1>
            <p><em>Generated: {self.created_at.strftime("%Y-%m-%d %H:%M")}</em></p>
        """

        for section in self.sections:
            html += f"<h2>{section.title}</h2>\n"
            html += section.content + "\n"

            for subsection in section.subsections:
                html += f"<h3>{subsection.title}</h3>\n"
                html += subsection.content + "\n"

        html += "</body></html>"
        return html

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "report_type": self.report_type.name,
            "sections": [s.to_dict() for s in self.sections],
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
        }


class ReportGenerator:
    """
    Generates reports from models and test results.

    Creates various types of documentation for manufacturing,
    assembly, and quality assurance.
    """

    def __init__(self, model: Any = None):
        self.model = model

    def set_model(self, model: Any):
        """Set the model to generate reports for."""
        self.model = model

    def generate_manufacturing_report(self) -> Report:
        """Generate a manufacturing report."""
        report = Report(
            title="Manufacturing Report",
            report_type=ReportType.MANUFACTURING,
        )

        # Overview section
        overview = ReportSection(
            id="overview",
            title="Overview",
            content=self._generate_overview(),
        )
        report.add_section(overview)

        # Materials section
        materials = ReportSection(
            id="materials",
            title="Materials",
            content=self._generate_materials(),
        )
        report.add_section(materials)

        # Cut list section
        cutlist = ReportSection(
            id="cutlist",
            title="Cut List",
            content=self._generate_cutlist(),
        )
        report.add_section(cutlist)

        # Assembly section
        assembly = ReportSection(
            id="assembly",
            title="Assembly Instructions",
            content=self._generate_assembly(),
        )
        report.add_section(assembly)

        return report

    def generate_bom_report(self) -> Report:
        """Generate a bill of materials report."""
        report = Report(
            title="Bill of Materials",
            report_type=ReportType.BILL_OF_MATERIALS,
        )

        bom_section = ReportSection(
            id="bom",
            title="Parts List",
            content=self._generate_bom(),
        )
        report.add_section(bom_section)

        return report

    def _generate_overview(self) -> str:
        """Generate overview content."""
        if self.model and hasattr(self.model, "get_bill_of_materials"):
            bom = self.model.get_bill_of_materials()
            material_name = bom.get("material", "Unknown")
            parts_count = len(bom.get("parts", []))
        else:
            material_name = "Unknown"
            parts_count = 0

        return f"""
        <p>This manufacturing report provides all information needed to 
        produce the designed item.</p>
        
        <h3>Quick Facts</h3>
        <table>
            <tr><td><b>Material</b></td><td>{material_name}</td></tr>
            <tr><td><b>Total Parts</b></td><td>{parts_count}</td></tr>
            <tr><td><b>Report Date</b></td><td>{datetime.now().strftime("%Y-%m-%d")}</td></tr>
        </table>
        """

    def _generate_materials(self) -> str:
        """Generate materials content."""
        if self.model and hasattr(self.model, "material"):
            props = self.model.material.props
            return f"""
            <h3>Primary Material: {props.name}</h3>
            <table>
                <tr><th>Property</th><th>Value</th></tr>
                <tr><td>Density</td><td>{props.density} kg/m3</td></tr>
                <tr><td>Young's Modulus</td><td>{props.youngs_modulus} GPa</td></tr>
                <tr><td>Yield Strength</td><td>{props.yield_strength} MPa</td></tr>
            </table>
            """
        return "<p>Material information not available.</p>"

    def _generate_cutlist(self) -> str:
        """Generate cut list content."""
        if self.model and hasattr(self.model, "get_bill_of_materials"):
            bom = self.model.get_bill_of_materials()
            parts = bom.get("parts", [])

            rows = ""
            for part in parts:
                rows += f"""
                <tr>
                    <td>{part["name"]}</td>
                    <td>{part["quantity"]}</td>
                    <td>{part["dimensions"]}</td>
                </tr>
                """

            return f"""
            <table>
                <tr>
                    <th>Part</th>
                    <th>Quantity</th>
                    <th>Dimensions</th>
                </tr>
                {rows}
            </table>
            """
        return "<p>Cut list not available.</p>"

    def _generate_assembly(self) -> str:
        """Generate assembly instructions."""
        return """
        <ol>
            <li>Prepare all parts according to cut list</li>
            <li>Sand all surfaces to 180 grit</li>
            <li>Dry fit all joints to verify fit</li>
            <li>Apply glue and assemble</li>
            <li>Clamp and allow to cure 24 hours</li>
            <li>Final sand to 220 grit</li>
            <li>Apply finish as specified</li>
        </ol>
        """

    def _generate_bom(self) -> str:
        """Generate bill of materials table."""
        return self._generate_cutlist()

    def export_html(self, report: Report, filepath: str):
        """Export report to HTML file."""
        html = report.to_html()
        with open(filepath, "w") as f:
            f.write(html)

    def export_json(self, report: Report, filepath: str):
        """Export report to JSON file."""
        import json

        with open(filepath, "w") as f:
            json.dump(report.to_dict(), f, indent=2)
