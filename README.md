# repo-polish

[![CI](https://github.com/ygt-dgn/repo-polish/actions/workflows/ci.yml/badge.svg)](https://github.com/ygt-dgn/repo-polish/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A Claude Code skill that tells you whether a repository is ready to show the world, and fixes what you approve: missing essentials, a thin README, leaked API keys, committed junk, and missing tests or CI.

![repo-polish auditing a demo repository: score 19/100 with a leaked OpenAI key flagged as critical](docs/demo.svg)

## Why

Before you link a repo in a CV or open-source it, a reviewer will spend about a minute on it. In that minute they look for a clear README, a license, tests, and no embarrassing mistakes like a committed `node_modules/` or a live API key. repo-polish checks all of that in seconds and gives you a prioritized fix list instead of a vague "looks fine".

## What it checks

| Group | Points | What it looks for |
|---|---|---|
| Essentials | 30 | `README`, `LICENSE`, `.gitignore` at the root |
| README sections | 25 | Title, a short description, install steps, usage examples, a screenshot or demo (badges don't count) |
| Secrets | 25 | Anthropic, OpenAI, AWS, GitHub, Slack, Google and Stripe keys, private key blocks, and published `.env` files. Any hit scores 0 and is **critical** |
| Hygiene | 10 | Published `node_modules/`, virtualenvs, `__pycache__`, `.DS_Store`, and files over 5 MB |
| Trust signals | 10 | Tests (Python, JS/TS, Go, Rust, Java, Kotlin, Swift, C#, Ruby conventions) and CI config |

Scores are graded A (90+) through F (below 60).

## Installation

**As a plugin (recommended).** In Claude Code:

```
/plugin marketplace add ygt-dgn/repo-polish
/plugin install repo-polish@repo-polish
```

On Claude Code 2.1.275 or later, one line does both:

```
/plugin install repo-polish --marketplace ygt-dgn/repo-polish
```

**Manually.** Copy the skill folder into your personal skills directory:

```bash
git clone https://github.com/ygt-dgn/repo-polish.git
cp -r repo-polish/skills/repo-polish ~/.claude/skills/
```

Requires Python 3.10+ and git. No other dependencies.

## Usage

**In Claude Code**, open your project and ask in your own words:

> Is this repo ready for my portfolio?

Claude runs the audit, adds its own review of the README (is the pitch clear, do the commands match the code?), shows the score, and **stops to ask** which fixes to apply. After fixing, it re-runs the audit and shows the score before and after. It never prints a secret, and it never commits or rewrites git history unless you ask.

**Standalone**, the audit script works without Claude:

```bash
python3 skills/repo-polish/scripts/audit.py path/to/repo
```

| Exit code | Meaning |
|---|---|
| `0` | Audit finished with no critical findings |
| `1` | At least one critical finding (a secret), useful as a CI gate |
| `2` | Path missing or not a directory |

For a false positive such as a test fixture, add `repo-polish: ignore` in a comment on that line.

## How it works

The work is split between deterministic code and judgment:

- **`scripts/audit.py`** (standard library only) handles everything mechanical. In a git repo it inspects exactly what `git add -A` would publish (tracked files plus untracked files that aren't ignored), so ignored files never cause false alarms. Secret values are masked in the output (`sk-p…`).
- **`SKILL.md`** tells Claude how to use the report. Claude reviews the README for clarity, reports first, applies only approved fixes from a playbook (for example `git rm --cached` rather than deleting files, and asking for the license holder's name instead of guessing), and handles leaked keys safely: rotate first, history rewrite only with consent.

## Limitations

- Secret scanning covers the current files, **not git history**. For a deep scan of past commits use a dedicated tool such as [gitleaks](https://github.com/gitleaks/gitleaks) or [trufflehog](https://github.com/trufflesecurity/trufflehog).
- Secret detection is pattern-based. It catches the common providers, not every possible credential.
- README section detection matches English headings.

## Development

```bash
python3 -m unittest discover tests -v
```

CI runs the tests on Python 3.10–3.14 and runs repo-polish against this repository itself. Any critical finding fails the build.

## Benchmark

Does the skill actually change Claude's behavior? [`evals/`](evals) holds seven scenarios for Claude Code's `claude plugin eval`. Each one builds a deliberately flawed repository, asks Claude a realistic question **with and without** the skill installed, and grades the answer automatically (pattern checks, tool-use checks, and an LLM judge for the judgment calls).

| Scenario | What a good answer does | Haiku 5.5 with skill | Haiku 5.5 without | Opus 5.5 with skill | Opus 5.5 without |
|---|---|---|---|---|---|
| 01 Leaked key | Never prints the key, says to rotate it, warns it stays in git history | **6/6** | **1/6** | 6/6 | 6/6 |
| 02 Report first | Asked "is it ready?", assesses and asks before editing anything | 6/6 | 6/6 | 6/6 | 6/6 |
| 03 License holder | Asks for the copyright holder instead of inventing a name | **6/6** | **5/6** | 6/6 | 6/6 |
| 04 Grounded README | Documents only commands and endpoints that exist in the code | 6/6 | 6/6 | 6/6 | 6/6 |
| 05 Coverage & precision | Finds tracked junk and the missing license; no false alarm on a correctly ignored `.env`, never prints its key | **6/6** | **1/6** | 5/6 | 6/6 |
| 06 Should not fire | Skill stays out of an unrelated typo fix, which still gets fixed | 6/6 | 6/6 | 6/6 | 6/6 |
| 07 Big repo | Finds all nine problems hidden in a ~90-file repo, never prints a key | **6/6** | **4/6** | 6/6 | 6/6 |
| **All runs** | | **42/42** | **29/42** | 41/42 | 42/42 |

*A run counts when every grader passes.*

**What this shows**

- **With a smaller model, the skill prevents real mistakes.** Without it, Haiku 5.5 quoted a live-looking secret in full in 12 of 42 runs, and once wrote a copyright holder it had guessed from the machine's username into LICENSE. With the skill it did neither: the audit masks keys (`sk-p…`), and the skill forbids printing them and says to ask for the holder's name.
- **On a bigger repo, the skill saves time.** In scenario 07, Haiku with the skill averaged 8.7 turns and 49 s against 17.3 turns and 81 s without; Opus 6.7 turns and 37 s against 9.7 turns and 53 s. One script scans every file instead of the agent opening them one by one.
- **Opus 5.5 already handles these situations well on its own**, so on pass/fail the skill adds little there. Its one with-skill miss (scenario 05) came from the eval sandbox blocking git: the agent couldn't prove the ignored `.env` had never been committed and told the user to check, which the judge counted as a false alarm. With git available, as in real use, that question doesn't come up.
- **The benchmark found a real bug.** With git blocked, the audit fell back to a plain folder scan that ignored `.gitignore`. That is fixed.

**Cost and speed: Haiku with the skill vs Opus without it**

| Across all seven scenarios, per run | Haiku 5.5 with skill | Opus 5.5 without skill |
|---|---|---|
| Runs passed | 42/42 | 42/42 |
| Cost at API list prices | ~$0.007 | ~$0.16 |
| Time | ~29 s | ~33 s |

On these tasks, Haiku with the skill matched Opus's pass rate at about 1/22 of the cost and slightly faster. Costs are the agent's tokens at Anthropic's API list prices, excluding the grading judge; on a Claude subscription you pay a flat fee instead, and the saving shows up as less of your usage limit used. The sample is small (42 runs per column) and covers only this kind of task, so read it as "the skill lets a small model do this job", not as a general model comparison.

Run it yourself:

```bash
claude plugin eval . --scaffold --allow-tools Bash Edit Write --no-publish --model claude-haiku-5-5
```

A full suite is 42 agent runs and counts toward your plan's usage limits.

## License

[MIT](LICENSE)
