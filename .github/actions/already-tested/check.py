#!/usr/bin/env python3
"""Has a green pull request run already tested exactly this git tree?

Writes same=true or same=false to GITHUB_OUTPUT. Every error (API down, field
missing, unreadable time) means false, so the full set of jobs runs. The exit
code is always 0: an API outage must not turn the main branch red.
Read-only, needs `actions: read`.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request

GATE = "Gate"  # fails on pull requests unless every job it needs succeeded


def workflow_file(ref):
    """owner/repo/.github/workflows/validate.yml@refs/heads/main -> validate.yml"""
    match = re.fullmatch(r"[^@]+/\.github/workflows/([A-Za-z0-9_.-]+\.ya?ml)@.+", ref)
    if not match:
        raise ValueError("unexpected workflow reference")
    return match[1]


def candidates(runs, tree, repo, now, max_age):
    """Green pull request runs of this repository with the same tree, young enough."""
    found = []
    for run in runs:
        if (run.get("event") != "pull_request" or run.get("conclusion") != "success"
                or (run.get("head_repository") or {}).get("full_name") != repo
                or (run.get("head_commit") or {}).get("tree_id") != tree):
            continue
        age = now - dt.datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
        if dt.timedelta(0) <= age <= max_age:
            found.append(run)
    return found


def already_tested(get, workflow, tree, repo, now, max_age):
    runs = get(f"/actions/workflows/{workflow}/runs?event=pull_request&status=success&per_page=50")
    for run in candidates(runs["workflow_runs"], tree, repo, now, max_age):
        jobs = get(f"/actions/runs/{int(run['id'])}/jobs?per_page=100")["jobs"]
        # A run can be green although jobs were skipped. The gate must have run.
        if any(j.get("name") == GATE and j.get("conclusion") == "success" for j in jobs):
            return run
    return None


def github(repo, token):
    def get(path):
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}{path}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        )
        # Fixed host, https only, repository name checked against a pattern.
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.load(resp)
    return get


def main():
    same = "false"
    try:
        repo = os.environ["GITHUB_REPOSITORY"]
        if not re.fullmatch(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", repo):
            raise ValueError("unexpected repository name")
        max_age = dt.timedelta(hours=int(os.environ.get("MAX_AGE_HOURS", "24")))
        tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], check=True,
                              capture_output=True, text=True).stdout.strip()
        run = already_tested(github(repo, os.environ["GH_TOKEN"]),
                             workflow_file(os.environ["GITHUB_WORKFLOW_REF"]),
                             tree, repo, dt.datetime.now(dt.timezone.utc), max_age)
        if run:
            same = "true"
            print(f"State {tree[:8]} was tested in run {int(run['id'])}, the other jobs are skipped.")
        else:
            print(f"State {tree[:8]} was not tested yet, everything runs.")
    except Exception as exc:  # broad on purpose: when in doubt, test
        same = "false"
        print(f"::warning::Check not possible ({type(exc).__name__}), everything runs.")
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as out:
        out.write(f"same={same}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
