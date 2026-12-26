# github-config-security-workflow

[Deutsche Fassung](README.de.md)

A reusable GitHub Actions workflow that runs an identity gate and four security
scanners and makes each of them a blocking check:

| Check | Fails on | Exceptions |
|---|---|---|
| Identity | private names (from a secret pattern) or public/private IPv4 addresses in any tracked file | IPv4 only: `.identityignore` |
| [gitleaks](https://github.com/gitleaks/gitleaks) | any finding in the full git history | `.gitleaks.toml`, `.gitleaksignore` |
| [TruffleHog](https://github.com/trufflesecurity/trufflehog) | keys that are verified live as still valid | none: rotate the key |
| [Trivy](https://github.com/aquasecurity/trivy) | HIGH/CRITICAL with a fix available (dependencies, misconfiguration, optional image) | `.trivyignore.yaml` with `statement` and `expired_at` |
| [Semgrep](https://github.com/semgrep/semgrep) | **new** findings against the previous commit or the PR base; rule packs for the languages in the repository are added automatically | `# nosemgrep: <rule-id>` with a reason |

## Requirements

- GitHub Actions on `ubuntu-latest`
- a `validate.yml` with an aggregating gate job (recommended)
- a secret `IDENTITY_PATTERN` (repository or organization) for the identity gate

## Usage

Add a job to the calling repository's workflow and list it in the gate's `needs`:

```yaml
jobs:
  security:
    uses: studio-prisma/github-config-security-workflow/.github/workflows/security.yml@<commit-sha> # vX.Y.Z
    with:
      dockerfile: Dockerfile                    # omit = no image scan
    secrets:
      identity-pattern: ${{ secrets.IDENTITY_PATTERN }}
```

Always pin to the **commit** of a release tag, never to a branch. Dependabot
(`github-actions` ecosystem) proposes updates.

### Inputs

| Input | Default | Meaning |
|---|---|---|
| `semgrep-rules` | `p/security-audit` | Semgrep rule packs that always run, space separated |
| `semgrep-language-packs` | `true` | add the packs for the languages found: PHP (`p/php`, `p/phpcs-security-audit`), Python, JavaScript, TypeScript, Dockerfile, workflows (`p/github-actions`) |
| `semgrep-own-rules` | `true` | add the rules from `rules/` of this repository (see below) |
| `semgrep-exclude-rules` | empty | Semgrep rule ids that do not run in this repository, space separated, full ids as Semgrep prints them. For rules that only produce false positives there |
| `semgrep-full-scan-blocks` | `false` | A full scan without a baseline (schedule, manual run, first push of a branch) fails on any finding. Switch on once the repository has no open findings; mark accepted ones with `nosemgrep` and a reason. |
| `semgrep-timeout` | `30` | Seconds one rule may spend on one file. Timeouts are listed in the job summary; a blocking full scan fails on them. |
| `sarif-upload` | `false` | upload the results of a full scan to GitHub code scanning. The calling job needs `permissions: security-events: write`; code scanning must be available (public repositories) |
| `identity-check` | `true` | run the identity gate. `false` only in private repositories, where private names are allowed |
| `dockerfile` | empty | Dockerfile to build and scan; empty skips the image scan |
| `docker-context` | `.` | build context for the image scan |

| Secret | Meaning |
|---|---|
| `identity-pattern` | extended regex of names that must never appear (case-insensitive). Missing = the identity job fails, except on pull requests from forks, which receive no secrets |

## Identity gate

The pattern lives in a secret so that the list of names is not itself published.
On a hit the job prints `file:line` only, never the matching text, because the
log of a public repository is public too.

IPv4 addresses are allowed only from the documentation ranges (RFC 5737:
`192.0.2.x`, `198.51.100.x`, `203.0.113.x`), loopback, `0.0.0.0` and netmasks.
Private ranges count as findings, they reveal internal networks. Files that
contain four-part version numbers or example fixtures can be listed in
`.identityignore` (one glob per line); that file exempts them from the IPv4 check
only. The name check has no exceptions.

## Behaviour without a baseline

Scheduled runs, manual runs and the first push of a branch have nothing to
compare against. Semgrep then scans everything and only reports; the other
checks block as usual. Existing Semgrep findings therefore never block a change,
new ones always do.

## Workflow lint

A composite action for the lint job, pinned to the commit of a release tag as
well:

```yaml
      - name: actionlint
        uses: studio-prisma/github-config-security-workflow/.github/actions/actionlint@<commit-sha> # vX.Y.Z
```

It downloads actionlint from the official release and verifies the checksum.

## Own rules and results

`rules/` holds Semgrep rules for mistakes the public packs do not catch: a shell call with a
variable, `unserialize()` on request input, request input in osTicket's `db_query()` without
`db_input()`, a secret-looking variable in a log, request input concatenated into an LLM prompt.
Every rule has cases that must match and cases that must not (`semgrep --test rules/`). The rules
are embedded into `security.yml` by `tools/embed_rules.py`, because a reusable workflow cannot read
files of its own repository.

A full scan (schedule, manual run, first push of a branch) keeps its results as artifact
`semgrep-sarif` at the run. With `sarif-upload: true` they also go to code scanning. Scans against
a baseline write no SARIF: a diff would close every alert that is not part of it.

## Additional checks

Three more composite actions for the lint job. Each takes `enforce` (default `"false"`:
findings are reported as warnings and the step stays green). Set `enforce: "true"` once
the repository is clean.

```yaml
      - name: zizmor
        uses: studio-prisma/github-config-security-workflow/.github/actions/zizmor@<commit-sha> # vX.Y.Z
      - name: Invisible characters
        uses: studio-prisma/github-config-security-workflow/.github/actions/invisible-chars@<commit-sha> # vX.Y.Z
      - name: New dependencies
        uses: studio-prisma/github-config-security-workflow/.github/actions/new-deps@<commit-sha> # vX.Y.Z
```

| Action | Reports | Exceptions |
|---|---|---|
| `zizmor` | workflow and action problems from [zizmor](https://github.com/zizmorcore/zizmor): template injection, excessive permissions, persisted credentials. Runs offline, `min-severity` defaults to `medium` | `.github/zizmor.yml` |
| `invisible-chars` | bidi controls, zero-width and Unicode tag characters in tracked text files. They can hide instructions from a reviewer while an AI agent still reads them | `.invisibleignore`, one glob per line |
| `new-deps` | dependencies a change adds for the first time (`package.json`, `composer.json`, `requirements*.txt`, `pyproject.toml`) that do not exist in the registry or were first published less than `min-age-days` (14) ago | none: wait, or pick another package |

`new-deps` needs the base commit, so check out with `fetch-depth: 0`. It asks
registry.npmjs.org, repo.packagist.org and pypi.org; a registry that cannot be reached is a
warning, never a failure.

### Fewer billed minutes

`already-tested` answers one question on a push to the main branch: has a green pull request
run tested exactly this git tree within the last 24 hours? If so, the output `same` is `true`
and the other jobs can be skipped. On any doubt or error it is `false` and everything runs.
It needs `actions: read` and a job named `Gate` that fails unless every other job succeeded;
the usage example is at the top of its `action.yml`.

Together with `if: ${{ github.event.pull_request.draft != true }}` on every job and
`ready_for_review` in the `pull_request` types, a draft costs nothing and a change is tested
once, before the merge. Give the gate another name on drafts, as `validate.yml` here does.
Otherwise a skipped required check can count as passed.

## Supply chain

- scanner versions are pinned and at least two weeks old when adopted
- binaries are verified against the checksum file of their release
- no third-party actions; only `actions/checkout` and `actions/setup-python`, both pinned to commit SHAs
- Semgrep and all of its dependencies are installed with `pip --require-hashes`; the list lives in
  `security.yml` and is regenerated with `tools/semgrep_lock.py`
- checkouts do not keep the token (`persist-credentials: false`)
- the workflow requests `contents: read`; the only secret it accepts is the
  identity pattern, used in one step

Known limits: the checksum file comes from the same release as the binary, so it
protects against corrupted downloads, not against a compromised release.
The Semgrep rule packs are fetched from the Semgrep registry at run time and are
not pinned; an outage of the registry fails the Semgrep job.

## License

[MIT](LICENSE)
