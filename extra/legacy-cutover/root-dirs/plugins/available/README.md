# JuLia Plugin Development

Create a plugin folder under `plugins/installed/<plugin-id>/` with:

- `plugin.json` manifest
- `main.py` with `register(...)` and optional `unregister(...)`

Supported plugin types:

- tool
- model
- memory
- router
- card
- loop
- provider
- preset
