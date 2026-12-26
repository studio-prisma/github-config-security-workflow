# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [SemVer](https://semver.org/).

## [Unreleased]

## [1.6.0] - 2026-12-26

### Added

- Composite action `already-tested`: tells a push to the main branch whether a green pull request
  run already tested exactly this git tree, so the other jobs can be skipped. When in doubt,
  everything runs.

### Changed

- `validate.yml`: draft pull requests no longer start any job; checks start with "Ready for review".

## [1.5.1] - 2026-12-26

### Added

- Input `semgrep-timeout` (default `30`): seconds one rule may spend on one file. Semgrep's own
  default of 5 seconds is tight for large hand-written files.
- Rules that timed out are listed in the job summary and as warnings. Semgrep reports them only
  in its JSON output, so they were invisible before.

### Changed

- With `semgrep-full-scan-blocks`, a full scan in which a rule timed out fails: the file was
  not checked, so "0 findings" would not be reliable.

## [1.5.0] - 2026-12-25

### Added

- Input `semgrep-full-scan-blocks`: a full Semgrep scan without a baseline (schedule, manual run,
  first push of a branch) fails on any finding. Default `false`, so existing callers keep their
  behaviour. Meant for repositories whose open findings are down to zero.

## [1.4.1] - 2026-12-24

### Added

- Input `semgrep-exclude-rules`: Semgrep rule ids that do not run in the calling repository,
  for rules that only produce false positives there. Ids are validated before use.

### Changed

- Own rule `own.php.llm-prompt-with-request-input` no longer reports a single validating call
  around the raw request value (`$prompt = validate($_POST['prompt'])`): there the request
  input is the prompt itself, nothing is concatenated.

### Fixed

- `new-deps`: the pattern for Composer package names could backtrack polynomially on a crafted
  name. Same names accepted, now in linear time.

## [1.4.0] - 2026-12-24

### Added

- Input `identity-check` (default `true`). `false` skips the identity gate, for private
  repositories where private names are allowed.
- Input `semgrep-language-packs` (default `true`): Semgrep adds the rule packs for the languages
  found in the repository (PHP, Python, JavaScript, TypeScript, Dockerfile, workflows) to
  `semgrep-rules`. Rule pack names are validated before use.
- Composite action `.github/actions/zizmor`: audits workflows and actions with zizmor 1.33.1,
  binary verified against a pinned checksum, offline.
- Composite action `.github/actions/invisible-chars`: reports bidi controls, zero-width and
  Unicode tag characters in tracked text files.
- Composite action `.github/actions/new-deps`: reports newly added dependencies that do not exist
  in npm, Packagist or PyPI or were first published less than 14 days ago.
- All three new actions only report by default; `enforce: "true"` makes them fail.
- Unit tests for the check scripts, run in a `Tests` job that the gate depends on.
- `release.yml`: manual run for an existing tag, tag pattern check, prereleases
  (`v1.2.3-rc.1`, notes from `[Unreleased]`).
- `tools/semgrep_lock.py` regenerates the hash-pinned Semgrep requirements.
- Own Semgrep rules in `rules/`, each with matching and clean test cases: shell call with a
  variable (PHP, Python), `unserialize()` on request input, request input in osTicket's
  `db_query()` without `db_input()`, secret-looking variable in a log (PHP, Python), request input
  concatenated into an LLM prompt. They run in every caller (input `semgrep-own-rules`, default
  `true`) and block like every other Semgrep rule: new findings only.
- A full Semgrep scan (schedule, manual run, first push of a branch) keeps its results as SARIF
  artifact `semgrep-sarif` at the run for 30 days.
- Input `sarif-upload` (default `false`) uploads those results to GitHub code scanning. The calling
  job must grant `security-events: write`.

### Changed

- SECURITY.md: supported version is 1.4.x.
- gitleaks and TruffleHog run in one job, `Secrets (gitleaks + TruffleHog)`: one billed runner
  minute less per run. TruffleHog still runs when gitleaks has failed. Repositories that require
  the old job names `gitleaks` or `TruffleHog (verified)` as status checks must switch to the gate.
- Semgrep and its 65 dependencies are installed with `pip --require-hashes`.
- Checkouts no longer keep the token (`persist-credentials: false`).
- The actionlint action no longer adds a directory to `PATH`; it calls the binary by its full path.
- Token permissions are set per job instead of once for the workflow, so that the Semgrep job can
  take over `security-events: write` from the caller. Callers that set no `permissions` at all
  should set `contents: read`.
- `release.yml` never edits a release after creating it and leaves an existing release alone, so
  it works with immutable releases. The workflow token is read-only outside the release job.

## [1.2.1] - 2026-11-28

### Fixed

- The actionlint composite action could not be used: `.gitattributes` excluded all of `.github/`
  from the source archive the runner downloads, so `action.yml` was missing ("Can't find
  'action.yml'"). Only workflows, issue templates, the PR template and the Dependabot config are
  excluded now.

## [1.2.0] - 2026-11-28

### Added

- Composite action `.github/actions/actionlint`: installs actionlint 1.7.12 straight from the
  rhysd/actionlint release and verifies it against the release checksums. Replaces
  `raven-actions/actionlint@v2`, a third-party action pinned by tag only.

### Changed

- All actions are pinned to commit SHAs instead of tags, version as comment. Dependabot keeps
  the pins current.

## [1.1.0] - 2026-11-23

### Added

- Identity gate: fails on private names from the `identity-pattern` secret and on
  IPv4 addresses outside the documentation ranges. Prints file:line only.
  `.identityignore` exempts files from the IPv4 check (not from the name check).

## [1.0.1] - 2026-11-23

### Added

- Reusable workflow `security.yml` with gitleaks 8.30.1, TruffleHog 3.99.8,
  Trivy 0.76.1 (filesystem and optional image) and Semgrep 1.183.0.
- Semgrep blocks only findings that are new against the previous commit or the
  PR base.
- Self-test in `validate.yml`, release from the tag with a CHANGELOG version gate.

### Fixed

- The image scan uses `BUILD_CONTEXT`; `DOCKER_CONTEXT` collides with the docker
  CLI ("no builder . found").

[Unreleased]: https://github.com/studio-prisma/github-config-security-workflow/compare/v1.2.1...HEAD
[1.2.1]: https://github.com/studio-prisma/github-config-security-workflow/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/studio-prisma/github-config-security-workflow/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/studio-prisma/github-config-security-workflow/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/studio-prisma/github-config-security-workflow/releases/tag/v1.0.1
