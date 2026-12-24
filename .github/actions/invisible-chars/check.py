#!/usr/bin/env python3
"""Fail on invisible Unicode characters in tracked text files.

Bidi controls, zero-width characters and Unicode tag characters can hide
instructions from a human reviewer while an AI agent or a compiler still reads
them ("rules file backdoor", Trojan Source). Prints file:line:col and the code
point only, never the surrounding text.

    python3 check.py [--enforce true|false] [--root DIR]

Exceptions: one glob per line in `.invisibleignore` (# comments allowed).
"""
from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
import unicodedata
from pathlib import Path

BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
ZERO_WIDTH = {0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF}
TAGS = set(range(0xE0000, 0xE0080))
SUSPECT = BIDI | ZERO_WIDTH | TAGS
IGNORE_FILE = ".invisibleignore"
MAX_SHOWN = 200


def is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return cp >= 0x1F000 or 0x2600 <= cp <= 0x27BF or cp in (0xFE0F, 0x200D) or 0x1F3FB <= cp <= 0x1F3FF


def scan_text(text: str) -> list[tuple[int, int, int]]:
    """(line, column, code point) of every suspect character, both 1-based."""
    found = []
    for line_no, line in enumerate(text.split("\n"), 1):
        for col, ch in enumerate(line, 1):
            cp = ord(ch)
            if cp not in SUSPECT:
                continue
            # A byte order mark at the very start of a file is harmless.
            if cp == 0xFEFF and line_no == 1 and col == 1:
                continue
            # Zero-width joiner inside an emoji sequence (family, profession, flag).
            if cp == 0x200D and col > 1 and is_emoji(line[col - 2]):
                continue
            found.append((line_no, col, cp))
    return found


def describe(cp: int) -> str:
    return f"U+{cp:04X} {unicodedata.name(chr(cp), 'UNNAMED')}"


def load_ignore(root: Path) -> list[str]:
    path = root / IGNORE_FILE
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8", "replace").split("\0") if p]


def scan_repo(root: Path) -> list[tuple[str, int, int, int]]:
    ignore = load_ignore(root)
    results = []
    for rel in tracked_files(root):
        if any(fnmatch.fnmatch(rel, pattern) for pattern in ignore):
            continue
        path = root / rel
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue  # binary
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue  # not UTF-8 text: the characters we look for cannot be in it
        results += [(rel, line, col, cp) for line, col, cp in scan_text(text)]
    return results


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--enforce", default="false", choices=["true", "false"])
    p.add_argument("--root", default=".")
    args = p.parse_args(argv)
    enforce = args.enforce == "true"
    findings = scan_repo(Path(args.root))
    level = "error" if enforce else "warning"
    for rel, line, col, cp in findings[:MAX_SHOWN]:
        print(f"::{level} file={rel},line={line},col={col}::Invisible character {describe(cp)}")
    if len(findings) > MAX_SHOWN:
        print(f"... and {len(findings) - MAX_SHOWN} more")
    if not findings:
        print("No invisible characters in tracked text files.")
        return 0
    print(f"{len(findings)} invisible character(s). Remove them or list the file in {IGNORE_FILE}.")
    return 1 if enforce else 0


if __name__ == "__main__":
    sys.exit(main())
