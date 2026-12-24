#!/usr/bin/env python3
"""Check dependencies that a change adds for the first time.

A package name invented by a code assistant can be registered by an attacker
("slopsquatting"), and a freshly published package had no time to be vetted.
Every dependency that is new compared with the base commit must exist in its
registry and must have been first published at least --min-age-days ago.

    python3 check.py --base <sha> [--min-age-days 14] [--enforce true|false]

Covers package.json (npm), composer.json (Packagist), requirements*.txt and
pyproject.toml (PyPI). Version bumps of existing dependencies are not checked
here: Dependabot's cooldown covers those.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request

NAME = {
    "npm": re.compile(r"^(@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$", re.I),
    "composer": re.compile(r"^[a-z0-9]+([_.-][a-z0-9]+)*/[a-z0-9]+((?:[_.]|-{1,2})[a-z0-9]+)*$"),
    "pypi": re.compile(r"^[a-z0-9]([a-z0-9._-]*[a-z0-9])?$", re.I),
}
SKIP_DIRS = ("node_modules/", "vendor/", ".venv/", "venv/")
NPM_SECTIONS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
NPM_LOCAL = ("file:", "link:", "workspace:", "portal:")
REGISTRIES = ("https://registry.npmjs.org/", "https://repo.packagist.org/p2/", "https://pypi.org/pypi/")
REQ_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")


def kind_of(path: str) -> str | None:
    if any(f"/{d}" in f"/{path}" for d in SKIP_DIRS):
        return None
    name = path.rsplit("/", 1)[-1]
    if name == "package.json":
        return "npm"
    if name == "composer.json":
        return "composer"
    if name == "pyproject.toml" or re.fullmatch(r"requirements[\w.-]*\.txt", name):
        return "pypi"
    return None


def normalise(kind: str, name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower() if kind == "pypi" else name.lower()


def parse(path: str, text: str) -> set[str]:
    """Dependency names declared in one manifest. Unparsable text yields an empty set."""
    kind, name = kind_of(path), path.rsplit("/", 1)[-1]
    found: set[str] = set()
    try:
        if kind == "npm":
            data = json.loads(text)
            for section in NPM_SECTIONS:
                for dep, spec in (data.get(section) or {}).items():
                    if not str(spec).startswith(NPM_LOCAL):
                        found.add(dep)
        elif kind == "composer":
            data = json.loads(text)
            for section in ("require", "require-dev"):
                found |= {dep for dep in (data.get(section) or {}) if "/" in dep}
        elif name == "pyproject.toml":
            project = tomllib.loads(text).get("project") or {}
            specs = list(project.get("dependencies") or [])
            for group in (project.get("optional-dependencies") or {}).values():
                specs += group
            for spec in specs:
                m = REQ_NAME.match(str(spec).strip())
                if m:
                    found.add(m[1])
        elif kind == "pypi":
            for line in text.splitlines():
                line = line.split("#")[0].strip()
                if not line or line.startswith("-") or "://" in line:
                    continue
                m = REQ_NAME.match(line)
                if m:
                    found.add(m[1])
    except (json.JSONDecodeError, tomllib.TOMLDecodeError, AttributeError, TypeError):
        return set()
    return {normalise(kind, dep) for dep in found} if kind else set()


def registry_url(kind: str, name: str) -> str:
    if kind == "npm":
        return "https://registry.npmjs.org/" + urllib.parse.quote(name, safe="@")
    if kind == "composer":
        return "https://repo.packagist.org/p2/" + urllib.parse.quote(name, safe="/") + ".json"
    return "https://pypi.org/pypi/" + urllib.parse.quote(name, safe="") + "/json"


def first_published(kind: str, name: str, data: dict) -> dt.datetime | None:
    stamps: list[str] = []
    if kind == "npm":
        stamps = [(data.get("time") or {}).get("created", "")]
    elif kind == "composer":
        stamps = [v.get("time", "") for v in (data.get("packages") or {}).get(name, [])]
    else:
        stamps = [f.get("upload_time_iso_8601", "") for files in (data.get("releases") or {}).values() for f in files]
    times = []
    for stamp in stamps:
        try:
            when = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        except ValueError:
            continue
        times.append(when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc))
    return min(times) if times else None


def fetch(url: str) -> tuple[int, dict | None]:
    """(status, json). Status 0 = the registry could not be reached."""
    if not url.startswith(REGISTRIES):
        raise ValueError("not a registry URL")
    req = urllib.request.Request(url, headers={"User-Agent": "new-deps-check", "Accept": "application/json"})
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected -- only the three https registries above, checked two lines up
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return 0, None


def judge(kind: str, name: str, min_age_days: int, now: dt.datetime, fetcher=fetch) -> tuple[str, str]:
    """('ok' | 'bad' | 'unknown', reason)."""
    if not NAME[kind].match(name):
        return "bad", "not a valid package name"
    status, data = fetcher(registry_url(kind, name))
    if status == 404:
        return "bad", "does not exist in the registry"
    if status != 200 or not isinstance(data, dict):
        return "unknown", f"registry not reachable (status {status})"
    born = first_published(kind, name, data)
    if born is None:
        return "bad", "has no published version"
    age = (now - born).days
    if age < min_age_days:
        return "bad", f"first published {age} day(s) ago, minimum is {min_age_days}"
    return "ok", f"first published {age} days ago"


def git(*args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    return proc.returncode, proc.stdout


def added_dependencies(base: str) -> dict[tuple[str, str], list[str]]:
    """{(kind, name): [manifest, ...]} for dependencies that the base commit does not have."""
    code, out = git("diff", "--name-only", "--diff-filter=AM", base, "HEAD")
    if code != 0:
        raise RuntimeError("git diff against the base commit failed")
    added: dict[tuple[str, str], list[str]] = {}
    for path in out.splitlines():
        kind = kind_of(path)
        if not kind:
            continue
        code, new = git("show", f"HEAD:{path}")
        if code != 0:
            continue
        code, old = git("show", f"{base}:{path}")
        before = parse(path, old) if code == 0 else set()
        for dep in sorted(parse(path, new) - before):
            added.setdefault((kind, dep), []).append(path)
    return added


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--base", default="")
    p.add_argument("--min-age-days", type=int, default=14)
    p.add_argument("--enforce", default="false", choices=["true", "false"])
    args = p.parse_args(argv)
    enforce = args.enforce == "true"
    if not re.fullmatch(r"[0-9a-f]{40}", args.base) or set(args.base) == {"0"} \
            or git("cat-file", "-e", f"{args.base}^{{commit}}")[0] != 0:
        print("::notice::No base commit to compare with (schedule, manual run or first push). Nothing checked.")
        return 0
    added = added_dependencies(args.base)
    if not added:
        print("No new dependencies in this change.")
        return 0
    now = dt.datetime.now(dt.timezone.utc)
    bad = 0
    for (kind, name), paths in sorted(added.items()):
        verdict, reason = judge(kind, name, args.min_age_days, now)
        where = ", ".join(paths)
        if verdict == "ok":
            print(f"ok   {kind} {name}: {reason} ({where})")
        elif verdict == "unknown":
            print(f"::warning file={paths[0]}::New dependency {kind} {name}: {reason}. Check it by hand.")
        else:
            bad += 1
            level = "error" if enforce else "warning"
            print(f"::{level} file={paths[0]}::New dependency {kind} {name} {reason}.")
    return 1 if bad and enforce else 0


if __name__ == "__main__":
    sys.exit(main())
