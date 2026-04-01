# JuLia Views

The `views/` package owns JuLia's serializable workspace-view contracts,
protected base templates, and reset-safe runtime view management.

## What it includes

- `contracts.py`: `ViewDefinition`, `BaseViewTemplate`, and reset guarantees
- `runtime/view_manager.py`: persistent/transient view state, active-view
  lifecycle, and reset behavior
- `runtime/view_registry.py`: runtime registration of view templates
- `templates/base/base_view.json`: protected base view template used by reset
  flows
- `view_manager.py`: compatibility import wrapper

## State model

Persistent view state includes:

- camera
- visible parts
- layout
- panels
- sidebar
- viewport
- render settings

Transient view state includes selection and other live interaction flags. It is
kept out of saved views by design.

## Runtime guarantees

- Resetting a view restores its last committed template state
- Resetting to base uses the protected base template and does not mutate that
  template
- View persistence is scoped explicitly so stale transient state is not written
  into saved views

## Typical usage

```python
from views.runtime.view_manager import ViewManager

manager = ViewManager()
active = manager.get_active_view()
names = manager.get_view_names()
```

For the canonical runtime contract, see `extra/docs/julia.md`.
