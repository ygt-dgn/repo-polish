# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `evals/`: seven with/without-skill benchmark scenarios for `claude plugin eval` (leaked key, report before editing, license holder, grounded README, coverage and precision, should-not-fire, big repo), with six runs per cell for Haiku 5.5 and Opus 5.5, and a cost and speed comparison, in the README.

### Fixed
- Without a working git (not a repo, or git missing/blocked), the audit now honors the root `.gitignore`: ignored files such as a local `.env` are no longer reported as leaked secrets, and dependency folders like `node_modules/` that `.gitignore` doesn't cover are reported instead of silently skipped. Found by the benchmark, whose sandbox blocks git.

### Changed
- CI now tests Python 3.10–3.14. Python 3.9 is end-of-life and no longer available on GitHub's Ubuntu runners, so the minimum supported version is now 3.10.
- CI uses `actions/checkout@v7` and `actions/setup-python@v7`, replacing the deprecated Node 20 based releases.

## [0.1.0] - 2026-12-12

### Added
- `audit.py`: 100-point portfolio-readiness score across five groups (essentials, README sections, secrets, hygiene, trust signals) with A–F grades and a Markdown report.
- Secret scanning for Anthropic, OpenAI, AWS, GitHub, Slack, Google and Stripe keys, private key blocks, and published `.env` files, with masked output, placeholder skipping, and a `repo-polish: ignore` marker.
- `SKILL.md` workflow: audit, README review, report and stop for approval, playbook-driven fixes, re-audit.
- Claude Code plugin and marketplace manifests.
- CI on Python 3.9–3.13, plus a job where repo-polish audits its own repository.
