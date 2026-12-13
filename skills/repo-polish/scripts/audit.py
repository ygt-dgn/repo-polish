#!/usr/bin/env python3
"""repo-polish audit: score a repository's portfolio readiness.

Usage:
    python3 audit.py [REPO_PATH]

Prints a Markdown report to stdout. Exit codes:
    0  audit finished, no critical findings
    1  audit finished, at least one critical finding
    2  usage error (path missing or not a directory)

Standard library only; Python 3.10+.
"""
from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

SEVERITIES = ("critical", "warn", "info")

# Without git, these directories are never descended into. If .gitignore doesn't
# cover them they would be published, so the hygiene check reports them.
HEAVY_DIRS = {"node_modules", ".venv", "venv", "env", "__pycache__",
              ".tox", ".mypy_cache", ".pytest_cache", "dist", "build", "target"}
BUILD_OUTPUT_DIRS = {"dist", "build", "target"}  # sometimes committed on purpose


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #

@dataclass
class Finding:
    group: str
    severity: str  # one of SEVERITIES
    message: str
    path: Optional[str] = None
    fix: str = ""


@dataclass
class GroupResult:
    key: str
    title: str
    max_points: int
    points: int
    findings: List[Finding] = field(default_factory=list)


class Repo:
    """The set of files that would be published, plus helpers to inspect them."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.is_git = _is_git_repo(self.root)
        # A .git folder exists but the git binary can't run (missing, or blocked by a sandbox).
        self.git_unavailable = not self.is_git and (self.root / ".git").exists()
        self.skipped_dirs: List[str] = []  # heavy dirs not covered by .gitignore (fallback mode only)
        if self.is_git:
            self.files = sorted(_git_files(self.root))
        else:
            files, self.skipped_dirs = _walk_files(self.root, GitIgnore.from_root(self.root))
            self.files = sorted(files)
        self._lower = {f.lower(): f for f in self.files}

    def root_file(self, *names: str) -> Optional[str]:
        """Return the first top-level file matching one of `names` (case-insensitive)."""
        for name in names:
            hit = self._lower.get(name.lower())
            if hit is not None:
                return hit
        return None

    def read_text(self, rel: str, limit: int = 1_000_000) -> Optional[str]:
        """Read a file as text; None if missing, too large, or binary."""
        path = self.root / rel
        try:
            if path.stat().st_size > limit:
                return None
            data = path.read_bytes()
        except OSError:
            return None
        if b"\x00" in data[:8192]:
            return None
        return data.decode("utf-8", errors="replace")


def _is_git_repo(root: Path) -> bool:
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
                             capture_output=True, text=True, check=False)
    except FileNotFoundError:  # git not installed
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


def _git_files(root: Path) -> List[str]:
    """Tracked files plus untracked-but-not-ignored ones: what `git add -A` would publish.

    Paths are relative to `root`, which may be a subdirectory of the work tree.
    """
    out = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True, check=True)
    names = {n for n in out.stdout.decode("utf-8", errors="replace").split("\0") if n}
    return [n for n in names if (root / n).is_file()]


class GitIgnore:
    """The common subset of .gitignore rules, for folders where git itself can't run.

    Supports comments, blank lines, `!` negation (last match wins), trailing `/`
    (directories only), patterns containing `/` (anchored to the root), and `**`.
    Only the root .gitignore is read.
    """

    def __init__(self, lines: List[str]):
        self.rules = []  # (negate, dir_only, anchored, pattern)
        for raw in lines:
            line = raw.rstrip()
            if not line or line.startswith("#"):
                continue
            negate = line.startswith("!")
            line = line[1:] if negate else line
            if line.startswith("\\"):
                line = line[1:]
            dir_only = line.endswith("/")
            line = line.rstrip("/")
            if line.startswith("**/"):
                line = line[3:]  # "**/x" behaves like a bare "x"
            anchored = "/" in line
            line = line.lstrip("/")
            if line:
                self.rules.append((negate, dir_only, anchored, line))

    @classmethod
    def from_root(cls, root: Path) -> "GitIgnore":
        try:
            return cls((root / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            return cls([])

    def ignored(self, rel: str, is_dir: bool) -> bool:
        result = False
        for negate, dir_only, anchored, pattern in self.rules:
            if dir_only and not is_dir:
                continue
            target = rel if anchored else rel.rsplit("/", 1)[-1]
            if fnmatch.fnmatchcase(target, pattern):
                result = not negate
        return result


def _walk_files(root: Path, ignore: GitIgnore) -> tuple:
    """Return (files, skipped_heavy_dirs), honouring the root .gitignore."""
    files, skipped = [], []
    stack = [root]
    while stack:
        current = stack.pop()
        for entry in current.iterdir():
            if entry.is_symlink():
                continue
            rel = entry.relative_to(root).as_posix()
            if entry.is_dir():
                if entry.name == ".git" or ignore.ignored(rel, is_dir=True):
                    continue
                if entry.name in HEAVY_DIRS:
                    skipped.append(rel)
                else:
                    stack.append(entry)
            elif entry.is_file() and not ignore.ignored(rel, is_dir=False):
                files.append(rel)
    return files, sorted(skipped)


# --------------------------------------------------------------------------- #
# Check group: essentials (30 points)
# --------------------------------------------------------------------------- #

README_NAMES = ("README.md", "README.markdown", "README.rst", "README.txt", "README")
LICENSE_NAMES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCE", "LICENCE.md", "COPYING")


def check_essentials(repo: Repo) -> GroupResult:
    result = GroupResult("essentials", "Essentials", 30, 0)
    for label, names, fix in (
        ("README", README_NAMES,
         "Add a README.md that says what the project is, how to install it, and how to use it."),
        ("LICENSE", LICENSE_NAMES,
         "Add a LICENSE file (MIT is common for portfolio work); without one, nobody may legally reuse the code."),
        (".gitignore", (".gitignore",),
         "Add a .gitignore for your stack so build output, dependencies, and secrets stay out of git."),
    ):
        if repo.root_file(*names):
            result.points += 10
        else:
            result.findings.append(Finding("essentials", "warn", f"No {label} at the repository root.", fix=fix))
    return result


# --------------------------------------------------------------------------- #
# Check group: README sections (25 points)
# --------------------------------------------------------------------------- #

INSTALL_HEADING = re.compile(r"install|setup|set up|getting started|quick ?start|requirements|prerequisites", re.I)
USAGE_HEADING = re.compile(r"usage|example|how to use|demo|\brun(ning)?\b|commands|\bcli\b", re.I)
BADGE_HINT = re.compile(r"shields\.io|badge|/workflows/.+\.svg|codecov|travis-ci|circleci", re.I)
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)[^)]*\)|<img\b[^>]*\bsrc=[\"']([^\"']+)|\.\. (?:image|figure):: (\S+)", re.I)
MEDIA_EXT = re.compile(r"\.(png|jpe?g|gif|webp|svg|mp4|webm)(\?|#|$)", re.I)


def readme_headings(text: str) -> List[str]:
    """Extract headings from Markdown (ATX and setext) and reStructuredText."""
    lines = text.splitlines()
    headings = []
    for i, line in enumerate(lines):
        atx = re.match(r"\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if atx:
            headings.append(atx.group(1))
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if (line.strip() and not line.startswith((" ", "\t", "<", "!", "[", "|"))
                and re.fullmatch(r"(=+|-+|~+|\^+)\s*", nxt) and len(nxt.strip()) >= min(3, len(line.strip()))):
            headings.append(line.strip())
    return headings


def readme_description(text: str) -> Optional[str]:
    """First prose line that is not a heading, badge, image, HTML tag, or underline."""
    lines = text.splitlines()
    for i, raw in enumerate(lines):
        line = raw.strip()
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if (not line or line.startswith(("#", "<", "!", "[!", "|", "```", ">"))
                or re.fullmatch(r"[=\-~^*_]{3,}", line) or re.fullmatch(r"[=\-~^]{3,}", nxt)
                or BADGE_HINT.search(line)):
            continue
        if len(re.sub(r"[^A-Za-zÀ-ɏ]", "", line)) >= 25:
            return line
    return None


def readme_visuals(text: str) -> List[str]:
    """Image or video references that are not status badges."""
    found = []
    for match in IMAGE.finditer(text):
        src = next(g for g in match.groups() if g)
        if not BADGE_HINT.search(src) and (MEDIA_EXT.search(src) or "user-images" in src or "/assets/" in src):
            found.append(src)
    for url in re.findall(r"https?://\S+", text):
        if MEDIA_EXT.search(url) and not BADGE_HINT.search(url) and url not in found:
            found.append(url.rstrip(").,"))
    return found


def check_readme(repo: Repo) -> GroupResult:
    result = GroupResult("readme", "README sections", 25, 0)
    name = repo.root_file(*README_NAMES)
    text = repo.read_text(name) if name else None
    if not text:
        result.findings.append(Finding("readme", "warn", "README is missing or empty, so no sections could be checked.",
                                       path=name, fix="Write a README first; see the Essentials finding."))
        return result

    headings = readme_headings(text)
    checks = (
        ("title", bool(headings), "README has no title heading.",
         "Start the README with `# Project Name`."),
        ("description", readme_description(text) is not None,
         "README has no one-paragraph description near the top.",
         "Right under the title, add 1-3 sentences: what it does, for whom, and why it is interesting."),
        ("install", any(INSTALL_HEADING.search(h) for h in headings),
         "README has no installation / setup section.",
         "Add an `## Installation` section with copy-pasteable commands."),
        ("usage", any(USAGE_HEADING.search(h) for h in headings),
         "README has no usage / examples section.",
         "Add an `## Usage` section with a real command or code example and its output."),
        ("visual", bool(readme_visuals(text)),
         "README has no screenshot, GIF, or demo image (badges don't count).",
         "Add a screenshot or short GIF near the top; reviewers skim, and visuals get read."),
    )
    for _key, ok, message, fix in checks:
        if ok:
            result.points += 5
        else:
            result.findings.append(Finding("readme", "warn", message, path=name, fix=fix))
    return result


# --------------------------------------------------------------------------- #
# Check group: secrets (25 points, all-or-nothing)
# --------------------------------------------------------------------------- #

# Order matters: more specific patterns first (Anthropic keys also start with "sk-").
SECRET_PATTERNS = (
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("OpenAI API key", re.compile(r"\bsk-(?!ant-)(?:proj-)?(?=[A-Za-z_\-]*\d)[A-Za-z0-9_\-]{20,}")),
    ("AWS access key ID", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe live secret key", re.compile(r"\b[sr]k_live_[0-9A-Za-z]{24,}")),
    ("Private key", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY(?: BLOCK)?-----")),
)
PLACEHOLDER = re.compile(r"example|xxxx|your[_\-]|placeholder|dummy|redacted|\.\.\.", re.I)
IGNORE_MARKER = "repo-polish: ignore"
ENV_FILE = re.compile(r"(^|/)\.env(\.[^/]+)?$")
ENV_TEMPLATE = re.compile(r"\.(example|sample|template|dist|defaults)$", re.I)
MAX_SECRET_FINDINGS = 50

SECRET_FIX = ("Treat the key as compromised: revoke/rotate it with the provider now, load it from an "
              "environment variable instead, and purge it from git history (deleting it in a new "
              "commit leaves it in the history).")


def mask(value: str) -> str:
    """Never echo a secret: keep a 4-character prefix for recognition."""
    if value.startswith("-----BEGIN"):
        return "-----BEGIN … PRIVATE KEY-----"
    return value[:4] + "…"


def scan_text(text: str) -> List[tuple]:
    """Return (line_number, kind, masked_value) for every secret-looking match in `text`."""
    hits = []
    for number, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARKER in line:
            continue
        taken = []  # character spans already claimed by a more specific pattern
        for kind, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(line):
                span = match.span()
                if any(s < span[1] and span[0] < e for s, e in taken):
                    continue
                if kind != "Private key" and PLACEHOLDER.search(match.group(0)):
                    continue
                taken.append(span)
                hits.append((number, kind, mask(match.group(0))))
    return hits


def check_secrets(repo: Repo) -> GroupResult:
    result = GroupResult("secrets", "Secrets", 25, 25)
    for rel in repo.files:
        if ENV_FILE.search(rel) and not ENV_TEMPLATE.search(rel):
            result.findings.append(Finding(
                "secrets", "critical", "Environment file would be published.", path=rel,
                fix="`git rm --cached` it, add `.env*` to .gitignore, commit a `.env.example` with "
                    "dummy values instead, and rotate any real values it contained."))
            continue
        text = repo.read_text(rel)
        if text is None:
            continue
        for number, kind, masked in scan_text(text):
            result.findings.append(Finding("secrets", "critical", f"{kind} found (`{masked}`).",
                                           path=f"{rel}:{number}", fix=SECRET_FIX))
    if len(result.findings) > MAX_SECRET_FINDINGS:
        extra = len(result.findings) - MAX_SECRET_FINDINGS
        result.findings = result.findings[:MAX_SECRET_FINDINGS]
        result.findings.append(Finding("secrets", "critical", f"…and {extra} more secret findings not shown."))
    if result.findings:
        result.points = 0
    return result


# --------------------------------------------------------------------------- #
# Check group: hygiene (10 points, -3 per problem category)
# --------------------------------------------------------------------------- #

# (label, severity, matcher on the relative path, fix)
JUNK_RULES = (
    ("Dependency directory (node_modules/)", "warn",
     re.compile(r"(^|/)node_modules/"),
     "`git rm -r --cached node_modules` and add `node_modules/` to .gitignore; the lockfile is enough."),
    ("Virtual environment", "warn",
     re.compile(r"(^|/)(\.venv|venv|env)/(bin|lib|Lib|Scripts|pyvenv\.cfg)"),
     "`git rm -r --cached <venv-dir>` and add it to .gitignore; ship a requirements file instead."),
    ("Python bytecode (__pycache__, *.pyc)", "warn",
     re.compile(r"(^|/)__pycache__/|\.py[co]$"),
     "`git rm -r --cached` the `__pycache__` dirs and add `__pycache__/` and `*.pyc` to .gitignore."),
    ("OS metadata (.DS_Store, Thumbs.db)", "warn",
     re.compile(r"(^|/)(\.DS_Store|Thumbs\.db|desktop\.ini)$"),
     "`git rm --cached` them and add `.DS_Store` / `Thumbs.db` to .gitignore."),
    ("Editor settings (.idea/, .vscode/)", "info",
     re.compile(r"(^|/)(\.idea|\.vscode)/"),
     "Fine if shared on purpose (e.g. recommended extensions); otherwise ignore them."),
)
LARGE_FILE_BYTES = 5 * 1024 * 1024
HYGIENE_PENALTY = 3


def check_hygiene(repo: Repo) -> GroupResult:
    result = GroupResult("hygiene", "Hygiene", 10, 10)
    if repo.git_unavailable:
        result.findings.append(Finding(
            "hygiene", "info", "git isn't available here, so the folder was checked against the root "
            ".gitignore instead of git's list of tracked files.",
            fix="Re-run where `git` works for exact results; files that are tracked despite .gitignore "
                "can only be seen by git."))
    elif not repo.is_git:
        result.findings.append(Finding(
            "hygiene", "info", "Not a git repository, so only the working folder was checked.",
            fix="Run `git init`; tracked-file checks become exact once the project is under git."))
    for rel in repo.skipped_dirs:
        name = rel.rsplit("/", 1)[-1]
        severity = "info" if name in BUILD_OUTPUT_DIRS else "warn"
        result.findings.append(Finding(
            "hygiene", severity, f"`{rel}/` is not covered by .gitignore, so it would be published.",
            fix=f"Add `{name}/` to .gitignore (and `git rm -r --cached {rel}` if it is already tracked)."))

    for label, severity, matcher, fix in JUNK_RULES:
        hits = [f for f in repo.files if matcher.search(f)]
        if hits:
            noun = "file" if len(hits) == 1 else "files"
            result.findings.append(Finding("hygiene", severity, f"{label}: {len(hits)} {noun} would be published "
                                           f"(e.g. `{hits[0]}`).", fix=fix))

    large = []
    for rel in repo.files:
        try:
            size = (repo.root / rel).stat().st_size
        except OSError:
            continue
        if size > LARGE_FILE_BYTES:
            large.append((rel, size))
    for rel, size in large:
        result.findings.append(Finding("hygiene", "warn", f"Large file ({size / 1048576:.1f} MB).", path=rel,
                                       fix="Move it to Git LFS or a release asset, or link to it; big blobs "
                                           "bloat every clone forever."))

    problems = sum(1 for f in result.findings if f.severity == "warn")
    result.points = max(0, result.points - HYGIENE_PENALTY * problems)
    return result


# --------------------------------------------------------------------------- #
# Check group: trust signals (10 points: tests 5, CI 5)
# --------------------------------------------------------------------------- #

TEST_FILE = re.compile(
    r"(^|/)(tests?|__tests__|spec)/"
    r"|(^|/)test_[^/]+\.py$|_test\.(py|go|rs)$"
    r"|\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs)$"
    r"|(Test|Tests)\.(java|kt|swift|cs)$|_spec\.rb$")
CI_FILE = re.compile(
    r"^\.github/workflows/[^/]+\.ya?ml$|^\.gitlab-ci\.yml$|^\.circleci/config\.ya?ml$"
    r"|^azure-pipelines\.ya?ml$|^\.travis\.yml$|^Jenkinsfile$|^bitbucket-pipelines\.yml$")


def check_trust(repo: Repo) -> GroupResult:
    result = GroupResult("trust", "Trust signals", 10, 0)
    if any(TEST_FILE.search(f) for f in repo.files):
        result.points += 5
    else:
        result.findings.append(Finding(
            "trust", "warn", "No automated tests found.",
            fix="Add even a few tests for the core logic; reviewers read tests to judge code quality."))
    if any(CI_FILE.search(f) for f in repo.files):
        result.points += 5
    else:
        result.findings.append(Finding(
            "trust", "warn", "No CI configuration found.",
            fix="Add a GitHub Actions workflow that runs the tests on every push, plus its status badge in the README."))
    return result


# --------------------------------------------------------------------------- #
# Orchestration and reporting
# --------------------------------------------------------------------------- #

CHECKS: List[Callable[[Repo], GroupResult]] = [
    check_essentials,
    check_readme,
    check_secrets,
    check_hygiene,
    check_trust,
]


def run_audit(root: Path) -> List[GroupResult]:
    repo = Repo(root)
    return [check(repo) for check in CHECKS]


def total_score(results: List[GroupResult]) -> int:
    possible = sum(r.max_points for r in results)
    earned = sum(r.points for r in results)
    return round(earned * 100 / possible) if possible else 0


def grade(score: int) -> str:
    for threshold, letter in ((90, "A"), (80, "B"), (70, "C"), (60, "D")):
        if score >= threshold:
            return letter
    return "F"


def render_report(root: Path, results: List[GroupResult]) -> str:
    score = total_score(results)
    lines = [f"# repo-polish report: {root.resolve().name}", "",
             f"**Score: {score}/100 ({grade(score)})**", "",
             "| Check | Points |", "|---|---|"]
    lines += [f"| {r.title} | {r.points}/{r.max_points} |" for r in results]

    findings = [f for r in results for f in r.findings]
    labels = {"critical": "Critical", "warn": "Warnings", "info": "Info"}
    for severity in SEVERITIES:
        group = [f for f in findings if f.severity == severity]
        if not group:
            continue
        lines += ["", f"## {labels[severity]}", ""]
        for f in group:
            where = f" `{f.path}`" if f.path else ""
            lines.append(f"- **[{f.group}]**{where} {f.message}")
            if f.fix:
                lines.append(f"  - Fix: {f.fix}")
    if not findings:
        lines += ["", "No findings. This repository is portfolio-ready."]
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit a repository for portfolio readiness.")
    parser.add_argument("path", nargs="?", default=".", help="repository to audit (default: current directory)")
    args = parser.parse_args(argv)

    root = Path(args.path)
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 2
    results = run_audit(root)
    sys.stdout.write(render_report(root, results))
    return 1 if any(f.severity == "critical" for r in results for f in r.findings) else 0


if __name__ == "__main__":
    sys.exit(main())
