Phase 1: Fix Settings Save 500 Error - Backend Migration
Problem: SettingsTab.tsx sends PATCH to http://localhost:4096/config (OpenCode server). When OpenCode isn't running or rejects the payload, you get "Save failed - Failed to save config (500)".
Solution: Rewrite SettingsTab to use JuLia's own /api/settings backend.
| # | Task | Files |
|---|------|-------|
| 1.1 | Extend SettingsRegistry to support new schema fields: LLM providers (API keys, base URLs), LLM model selection, agent config, permissions, theme, compaction, MCP servers | core/settings_registry.py |
| 1.2 | Add corresponding plugin settings schema entries in base-tools/plugin.json or create a new base-ai plugin for AI/LLM settings | plugins/installed/base-tools/plugin.json or new plugin |
| 1.3 | Update SettingsService to handle the new fields (provider keys, model routing, permissions) | apps/api/services/settings_service.py |
| 1.4 | Remove auth dependency from settings routes (or add a dev-bypass header) so local development works without login | apps/api/routers/deps.py, apps/api/routers/settings.py |
| 1.5 | Completely rewrite SettingsTab.tsx to use GET/PATCH /api/settings and GET /api/settings/schema from JuLia backend (port 8000) instead of OpenCode (port 4096) | apps/web/src/components/workspace/SettingsTab.tsx |
| 1.6 | Add an "AI" section in Settings with: LLM provider API keys, default model selection, agent model overrides, permissions (choose/toggle per tool) | Same file |
---
Phase 2: Fix QueryBar - Fixed Bottom Left
Problem: QueryBar currently floats between "middle" and "bottom" positions and is part of the scrollable flow. User wants it always pinned to the bottom-left.
| # | Task | Files |
|---|------|-------|
| 2.1 | Restructure AgentChatPanel layout: make messages area flex: 1; overflow-y: auto and QueryBar area flex-shrink: 0 (pinned bottom, never scrolls) | apps/web/src/components/workspace/AgentChatPanel.tsx |
| 2.2 | Remove the "middle/bottom" toggle state and the position-change buttons (the arrow buttons that move QueryBar up/down) | Same file |
| 2.3 | When no conversation exists, show a centered welcome/empty state in the messages area, but QueryBar stays fixed at the bottom regardless | Same file |
| 2.4 | Ensure QueryBar is visually disconnected from the right panel scroll (it already is, just confirming) | CSS/layout verification |
---
Phase 3: Restructure Right Panel - Tools Tab
Problem: Currently Tools tab has "Visions" and "Input" sub-tabs + a read-only OpenCode tools list. Needs to become: Visions section + System/Vision tool sub-tabs with interactive controls.
| # | Task | Files |
|---|------|-------|
| 3.1 | Remove the "Input" sub-tab entirely from ToolsTab | apps/web/src/components/workspace/ToolsTab.tsx |
| 3.2 | Keep "Visions" section at the top with add (+) and draw buttons (no separate input section, no search bar for inputs) | Same file |
| 3.3 | Replace the "OpenCode Tools" read-only list with two sub-tabs: System and Vision | Same file |
| 3.4 | Each tool in the list gets interactive controls based on its type: Choose (dropdown/select from options), Toggle (on/off switch for enable/disable), Configure (expandable settings panel with parameters) | Same file |
| 3.5 | Fetch tool definitions from JuLia's backend (new endpoint, see Phase 4) instead of OpenCode's /experimental/tool/ids | Same file |
| 3.6 | Remove model selection from file card clicks (that was for 3D model selection, keep file cards for vision context only) | Same file |
New Tools Tab layout:
┌─────────────────────────┐
│ Visions                 │
│ [+ Add] [Draw]          │
│ ┌───┐ ┌───┐ ┌───┐      │
│ │ 🖼 │ │ 🖼 │ │ 🖼 │      │  ← Vision context files grid
│ └───┘ └───┘ └───┘      │
├─────────────────────────┤
│ [System] [Vision]       │  ← Sub-tab buttons
├─────────────────────────┤
│ read_file    [✓] [⚙]   │
│ write_file   [✓] [⚙]   │  ← Toggle + Configure per tool
│ run_script   [✓] [⚙]   │
│ ...                     │
└─────────────────────────┘
---
Phase 4: Tool Schema - System/Vision Categories + API
Problem: No backend classification of tools into System/Vision, no API to expose tool config to frontend.
| # | Task | Files |
|---|------|-------|
| 4.1 | Add tool_type field to ToolDefinition dataclass: "system" or "vision" | core/tools/tool_manager.py |
| 4.2 | Categorize all 20+ built-in tools: System = read_file, write_file, run_script, install_package, web_search, read_url, memory_store, run_test, run_custom_test, generate_test_code, format_adapter, search_store, install_store_package, search_tests, suggest_parameter_fix. Vision = generate_model, generate_image, capture_viewport, fetch_reference, export_model, set_parameter, get_model_info | Same file |
| 4.3 | Add interaction_type field: "choose", "toggle", or "configure" to each tool definition, determining what UI controls it gets | Same file |
| 4.4 | Create new API endpoint GET /api/tools that returns all tools with their tool_type, interaction_type, enabled, parameters, and schema | New file: apps/api/routers/tools.py |
| 4.5 | Create PATCH /api/tools/{tool_id} endpoint to enable/disable tools and update their configuration | Same file |
| 4.6 | Update get_tool_schemas() to include the new metadata in its output | core/tools/schema_builder.py |
| 4.7 | Allow AI to register new vision tools programmatically via a register_vision_tool built-in tool, so AI can create tools that create visions | core/tools/tool_manager.py |
---
Phase 5: End-to-End AI Integration
Problem: Multiple things need to work together for AI chat + tools to function properly.
| # | Task | Files |
|---|------|-------|
| 5.1 | Ensure AgentChatPanel properly connects to the AI backend through the OpenCode WebSocket for message sending/receiving (this already works but verify after settings migration) | apps/web/src/hooks/OpenCodeProvider.tsx |
| 5.2 | Wire up tool enable/disable state from the new Tools UI back to the agent's tool set, so disabled tools aren't sent to the LLM | core/tools/tool_manager.py, frontend |
| 5.3 | Connect vision tool outputs (generated images, captured viewports) to the Visions section in the right panel, so AI-generated visuals appear automatically | ToolsTab.tsx, WebSocket events |
| 5.4 | Make the "Draw" button send the drawn image as vision context to the AI query (this partially works, verify and fix) | AgentChatPanel.tsx, DrawModal |
| 5.5 | Test end-to-end: send a message, AI calls a tool, tool result appears, vision outputs show in Visions | Manual testing |
---
Summary of Changes by File
| File | Changes |
|------|---------|
| SettingsTab.tsx | Complete rewrite - use JuLia API, add AI section with LLM model selection |
| ToolsTab.tsx | Major refactor - remove Input tab, add System/Vision sub-tabs with Choose/Toggle/Configure |
| AgentChatPanel.tsx | Moderate - fix QueryBar to bottom, remove position toggle |
| core/tools/tool_manager.py | Moderate - add tool_type, interaction_type fields, categorize tools |
| core/settings_registry.py | Moderate - extend schema for AI/LLM settings |
| apps/api/routers/tools.py | New file - tools API endpoints |
| apps/api/services/settings_service.py | Minor - handle new settings fields |
| apps/api/routers/deps.py | Minor - fix auth for local dev |
| ContextPanel.tsx | Minor - no structural changes needed |
