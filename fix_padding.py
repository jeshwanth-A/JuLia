import re

with open("dev/frontend/src/components/workspace/Sidebar.tsx", "r", encoding="utf-8") as f:
    content = f.read()

content = content.replace(
    'style={{ paddingLeft: "38px" }}',
    'style={{ paddingLeft: "42px" }}'
)

with open("dev/frontend/src/components/workspace/Sidebar.tsx", "w", encoding="utf-8") as f:
    f.write(content)

with open("dev/frontend/src/components/workspace/ContextPanel.tsx", "r", encoding="utf-8") as f:
    content = f.read()

content = content.replace(
    'style={{ paddingRight: "38px" }}',
    'style={{ paddingRight: "42px" }}'
)

with open("dev/frontend/src/components/workspace/ContextPanel.tsx", "w", encoding="utf-8") as f:
    f.write(content)

