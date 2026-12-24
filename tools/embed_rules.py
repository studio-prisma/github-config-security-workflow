#!/usr/bin/env python3
"""Embed rules/*.yaml into security.yml.

    python tools/embed_rules.py            # rewrite the block
    python tools/embed_rules.py --check    # exit 1 if the block would change

A reusable workflow cannot read files of its own repository at run time, so the
rules travel inside the workflow file. rules/ stays the place to edit and to
test them (`semgrep --test rules/`). Standard library only.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "security.yml"
RULES = ROOT / "rules"
BEGIN, END = "# >>> own semgrep rules", "# <<< own semgrep rules"
HEREDOC_END = "OWN_RULES"


def merged() -> list[str]:
    """One rule file: the `rules:` key once, then the items of every file."""
    lines = ["rules:"]
    ids: set[str] = set()
    for path in sorted(RULES.glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        head, _, body = text.partition("\n")
        if head.strip() != "rules:":
            raise SystemExit(f"{path.name}: first line must be 'rules:'")
        for rule_id in re.findall(r"^  - id: (\S+)$", body, re.M):
            if rule_id in ids:
                raise SystemExit(f"duplicate rule id: {rule_id}")
            ids.add(rule_id)
        for line in body.rstrip("\n").split("\n"):
            if line.strip() == HEREDOC_END or "${{" in line or "\t" in line:
                raise SystemExit(f"{path.name}: line not allowed inside the workflow: {line!r}")
            lines.append(line.rstrip())
    if not ids:
        raise SystemExit("no rules found")
    return lines


def render(text: str) -> str:
    m = re.search(rf"^(?P<indent>[ ]*){re.escape(BEGIN)}.*?{re.escape(END)}", text, re.S | re.M)
    if not m:
        raise SystemExit("marker block not found in security.yml")
    indent = m["indent"]
    block = "\n".join(indent + line if line else "" for line in [BEGIN, *merged(), END])
    return text[:m.start()] + block + text[m.end():]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    text = WORKFLOW.read_text(encoding="utf-8")
    new = render(text)
    if args.check:
        print("up to date" if new == text else "security.yml: embedded rules differ from rules/. Run tools/embed_rules.py.")
        return 0 if new == text else 1
    WORKFLOW.write_text(new, encoding="utf-8", newline="\n")
    print("rules embedded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
