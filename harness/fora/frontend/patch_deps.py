import re

with open('src/components/workspace/AgentChatPanel.tsx', 'r', encoding='utf-8') as f:
    text = f.read()

# Add to the dependency array
old_deps = '''        buildActiveCanvasContinuationContext,
        activeQueryMode,
        chatMemoryNotes,
        executionMode,
        sendShell,
      ],'''

new_deps = '''        buildActiveCanvasContinuationContext,
        activeQueryMode,
        chatMemoryNotes,
        executionMode,
        accessScope,
        memoryScope,
        sendShell,
      ],'''

text = text.replace(old_deps, new_deps)
with open('src/components/workspace/AgentChatPanel.tsx', 'w', encoding='utf-8') as f:
    f.write(text)
