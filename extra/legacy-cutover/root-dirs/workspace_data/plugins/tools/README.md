# Tool Plugins

Place Python files in this directory to register custom agent tools.

## Contract

- File extension: `.py`
- Entry function: `register(tool_manager)`

Example:

```python
from vision_forge.core.tool_manager import ToolDefinition, ParamSchema


def register(tool_manager):
    def handler(args):
        return {"message": "hello", "args": dict(args)}

    tool_manager.register(
        ToolDefinition(
            name="hello_tool",
            description="Example plugin tool",
            parameters={
                "name": ParamSchema(type="string", required=False),
            },
            handler=handler,
            category="general",
        )
    )
```
