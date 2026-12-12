---
name: repo-polish
description: Use when preparing a repository for a portfolio, CV, job application, or public / open-source release, or when asked whether a repo is presentable, ready to share, or safe to make public, including worries about leaked API keys, a weak README, or a missing license.
---

# Repo Polish

## Overview

Measure, report, fix only what the user approves, then measure again. `scripts/audit.py` finds the mechanical problems the same way every time. You judge what a script can't, like whether the README actually sells the project.

## Workflow

1. **Audit.** Run `python3 <this skill's base directory>/scripts/audit.py <repo-path>`. Exit code 1 means a critical finding (a secret).
2. **Review the README yourself.** Check three things. Does the first screen say what the project is and why anyone should care? Do the install and usage commands match the real code (check `package.json`, `pyproject.toml`, `Makefile`, entry points)? Does any visual show the actual product? Report anything wrong as your own findings, labeled `(review)`.
3. **Report and stop.** Show the score line and the points table exactly as the script printed them. Then list critical findings, then up to five fixes ordered by impact per effort. Ask which fixes to apply. Do not edit anything yet.
4. **Apply only the approved fixes**, using the playbook below.
5. **Re-audit.** Run the script again and show the score before and after.

## Fix playbook

| Finding | How to fix |
|---|---|
| README section missing | Draft it from the code: manifests, entry points, scripts. Never invent features, flags, or commands. Keep the author's voice and add to their README instead of rewriting it. |
| No LICENSE | Ask which license (suggest MIT for portfolio work) and the copyright holder's name. Never guess the name. |
| No `.gitignore` | Generate one for the detected stack (Node, Python, Go, and so on). Merge with an existing file instead of replacing it. |
| Tracked junk | `git rm -r --cached <path>`, then add the matching `.gitignore` entry. Never delete files from the working tree. |
| No screenshot | You usually can't capture their app yourself. Say what to capture and where to save it (`docs/screenshot.png`), and add the image line once the file exists. |
| No tests / CI | Offer a minimal GitHub Actions workflow that runs the project's existing test command. Don't write a test suite unless asked. |

## Secrets: hard rules

- Never print a secret value. Refer to `file:line` and the masked prefix only.
- Lead with **rotate or revoke the key now**. If the repo was ever pushed, the key is compromised, and deleting it in a new commit leaves it in the history.
- Move the value to an environment variable and commit a `.env.example` that holds dummy values.
- Rewrite history (`git filter-repo`, BFG) only with explicit consent. It changes every later commit hash and needs a force-push.
- If a finding is a false positive (for example a test fixture), add `# repo-polish: ignore` to that line, with the user's agreement.

## Common mistakes

| Mistake | Instead |
|---|---|
| Fixing things before reporting | Always stop after the report. The user decides. |
| Chasing 100/100 | Explain trade-offs. A deliberately shared `.vscode/` folder is fine. |
| Committing or pushing on your own | Leave the changes uncommitted unless the user asks. |
| Treating the score as the verdict | The score covers mechanics. Your README review often matters more to a reviewer. |
