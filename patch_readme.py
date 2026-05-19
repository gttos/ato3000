import re

with open("README.md", "r") as f:
    content = f.read()

# Make sure Phase 0 is checked
content = content.replace("| 0 — Esqueleto | ⬜ |", "| 0 — Esqueleto | ✅ |")

with open("README.md", "w") as f:
    f.write(content)
