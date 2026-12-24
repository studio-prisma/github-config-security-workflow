#!/usr/bin/env python3
"""Regenerate the hash-pinned Semgrep requirements inside security.yml.

    python tools/semgrep_lock.py            # rewrite the block
    python tools/semgrep_lock.py --check    # exit 1 if the block would change
    python tools/semgrep_lock.py --print    # print the pinned list, no network

Resolves `semgrep==<SEMGREP_VERSION>` for Linux x86_64 and the Python version of
the workflow with `uv pip compile`, ignoring everything published in the last
14 days. Hashes come from the PyPI JSON API and are limited to the wheels the
runner can install, so the block stays readable. Needs uv and network access;
run it on a developer machine, never in CI.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "security.yml"
BEGIN, END = "# >>> semgrep requirements", "# <<< semgrep requirements"
COOLDOWN_DAYS = 14
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.!+_-]+)$")


def setting(text: str, key: str) -> str:
    m = re.search(rf'{key}:\s*"([^"]+)"', text)
    if not m:
        raise SystemExit(f"{key} not found in security.yml")
    return m[1]


def resolve(version: str, python: str, cutoff: str) -> list[tuple[str, str]]:
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "in.txt", Path(tmp) / "out.txt"
        src.write_text(f"semgrep=={version}\n", encoding="utf-8")
        subprocess.run(["uv", "pip", "compile", str(src), "--python-version", python,
                        "--python-platform", "x86_64-unknown-linux-gnu", "--exclude-newer", cutoff,
                        "--no-header", "--no-annotate", "--quiet", "-o", str(out)], check=True)
        pins = []
        for line in out.read_text(encoding="utf-8").splitlines():
            m = PIN.match(line.strip())
            if not m:
                raise SystemExit(f"unexpected line from uv: {line!r}")
            pins.append((m[1], m[2]))
    return pins


def usable(filename: str, python: str) -> bool:
    """Wheels the runner can install: pure Python, or built for this CPython on manylinux x86_64."""
    if not filename.endswith(".whl"):
        return False
    tag = "cp" + python.replace(".", "")
    parts = filename[:-4].split("-")
    py, abi, platform = parts[-3], parts[-2], parts[-1]
    if platform == "any":
        return True
    if "x86_64" not in platform or "manylinux" not in platform:
        return False
    return tag in py.split(".") or abi == "abi3" or (abi == "none" and any(p.startswith(("py3", "cp3")) for p in py.split(".")))


def hashes(name: str, version: str, python: str) -> list[str]:
    url = f"https://pypi.org/pypi/{urllib.parse.quote(name, safe='')}/{urllib.parse.quote(version, safe='')}/json"
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected -- fixed https host, name and version come from uv's output and are URL-quoted
    with urllib.request.urlopen(url, timeout=30) as resp:  # noqa: S310
        data = json.loads(resp.read())
    found = sorted(f["digests"]["sha256"] for f in data["urls"] if usable(f["filename"], python))
    if not found:
        raise SystemExit(f"{name}=={version}: no wheel for Linux x86_64 / Python {python}")
    return found


def block(pins: list[tuple[str, str]], python: str, indent: str) -> str:
    lines = [BEGIN]
    for name, version in pins:
        digests = hashes(name, version, python)
        entry = f"{name}=={version}" + "".join(f" \\\n{indent}    --hash=sha256:{d}" for d in digests)
        lines.append(entry)
    lines.append(END)
    return "\n".join(indent + line if line else line for line in lines)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true")
    p.add_argument("--print", action="store_true", dest="show")
    args = p.parse_args()
    text = WORKFLOW.read_text(encoding="utf-8")
    m = re.search(rf"^(?P<indent>[ ]*){re.escape(BEGIN)}.*?{re.escape(END)}", text, re.S | re.M)
    if not m:
        raise SystemExit("marker block not found in security.yml")
    if args.show:
        # The same list the workflow installs, for jobs of this repository that need Semgrep.
        print("\n".join(line[len(m["indent"]):] if line.startswith(m["indent"]) else line
                        for line in m[0].split("\n")))
        return 0
    python = setting(text, "SEMGREP_PYTHON")
    cutoff = (dt.date.today() - dt.timedelta(days=COOLDOWN_DAYS)).isoformat() + "T00:00:00Z"
    pins = resolve(setting(text, "SEMGREP_VERSION"), python, cutoff)
    new = text[:m.start()] + block(pins, python, m["indent"]) + text[m.end():]
    if args.check:
        print("up to date" if new == text else "security.yml: semgrep requirements are stale")
        return 0 if new == text else 1
    WORKFLOW.write_text(new, encoding="utf-8", newline="\n")
    print(f"{len(pins)} packages pinned (nothing newer than {cutoff[:10]}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
