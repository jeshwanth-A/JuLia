# JuLia Reports

The `dev/reports/` package contains report-generation primitives used for
manufacturing-style documentation and export flows.

## What it includes

- `report_generator.py`: `ReportType`, `ReportSection`, `Report`, and
  `ReportGenerator`

## Current capabilities

- Build structured report objects with nested sections
- Render HTML documents for display or export
- Serialize reports to JSON
- Generate baseline manufacturing and bill-of-materials style outputs from a
  model object when the expected attributes are present

## Main entry points

```python
from dev.reports.report_generator import ReportGenerator

generator = ReportGenerator(model)
report = generator.generate_manufacturing_report()
html = report.to_html()
payload = report.to_dict()
```

## Notes

- The current implementation is intentionally lightweight and template-driven
- Generated content depends on the shape of the supplied model object
- This package is a report/output surface, not the core runtime contract
