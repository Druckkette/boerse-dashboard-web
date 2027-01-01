"""Regenerate the shared tooltip/glossary data from the reviewed Markdown."""
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[2]
source = root / "docs/dashboard-tooltip-glossar.md"
output = root / "frontend/src/lib/glossary"
entries, aliases = [], {}
category = ""
for line in source.read_text().splitlines():
    if line.startswith("## "):
        category = line[3:]
    match = re.fullmatch(r"\| \*\*(.*?)\*\* \| (.*?) \|", line)
    if match:
        label, description = match.groups()
        entries.append(dict(id=f"begriff-{len(entries) + 1}", label=label,
                            description=description, category=category))
    elif category == "Abweichende Signalnamen in der Oberfläche":
        match = re.fullmatch(r"\| (.*?) \| (.*?) \|", line)
        if match and match[1] != "Oberflächenbezeichnung" and not match[1].startswith("---"):
            aliases[match[1]] = match[2]
if not entries or len({entry["label"] for entry in entries}) != len(entries):
    raise ValueError("Glossar fehlt oder enthält identische Eintragsnamen")
for filename, value in [("entries.json", entries), ("aliases.json", aliases)]:
    (output / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
print(f"{len(entries)} Erklärungen und {len(aliases)} Namenszuordnungen übernommen.")
