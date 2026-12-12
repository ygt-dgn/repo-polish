# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-12

### Added
- `audit.py`: 100-point portfolio-readiness score across five groups (essentials, README sections, secrets, hygiene, trust signals) with A–F grades and a Markdown report.
- Secret scanning for Anthropic, OpenAI, AWS, GitHub, Slack, Google and Stripe keys, private key blocks, and published `.env` files, with masked output, placeholder skipping, and a `repo-polish: ignore` marker.
- `SKILL.md` workflow: audit, README review, report and stop for approval, playbook-driven fixes, re-audit.
- Claude Code plugin and marketplace manifests.
- CI on Python 3.9–3.13, plus a job where repo-polish audits its own repository.
