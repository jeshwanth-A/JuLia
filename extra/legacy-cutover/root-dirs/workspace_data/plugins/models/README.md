# Model Plugins

Place Python files in this directory to add custom model classes.

## Contract

- File extension: `.py`
- Export one or more classes that subclass `Part` or `Assembly`

Example:

```python
from vision_forge.core import Assembly, Param


class Bench(Assembly):
    width = Param(120, min=60, max=240, unit="cm")

    def build(self):
        raise NotImplementedError
```

The plugin loader will scan this directory and register discovered subclasses.
