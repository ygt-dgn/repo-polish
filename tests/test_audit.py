"""Tests for skills/repo-polish/scripts/audit.py. Run: python3 -m unittest discover tests -v"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "repo-polish" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import audit  # noqa: E402

GOOD_README = """# Weather CLI

A small command-line tool that fetches forecasts and renders them as colorful terminal charts.

![screenshot](docs/screenshot.png)

## Installation

    pip install weather-cli

## Usage

    weather --city Istanbul
"""


class RepoTestCase(unittest.TestCase):
    """Builds throwaway repositories from a {path: content} dict."""

    def make_repo(self, files: dict, git: bool = False) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")
        if git:
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
        return root

    def group(self, root: Path, key: str) -> "audit.GroupResult":
        results = {r.key: r for r in audit.run_audit(root)}
        return results[key]


class EssentialsTests(RepoTestCase):
    def test_all_present_scores_full(self):
        root = self.make_repo({"README.md": "# x", "LICENSE": "MIT", ".gitignore": "*.pyc"})
        result = self.group(root, "essentials")
        self.assertEqual(result.points, 30)
        self.assertEqual(result.findings, [])

    def test_missing_files_are_reported(self):
        root = self.make_repo({"main.py": "print(1)"})
        result = self.group(root, "essentials")
        self.assertEqual(result.points, 0)
        messages = " ".join(f.message for f in result.findings)
        for label in ("README", "LICENSE", ".gitignore"):
            self.assertIn(label, messages)

    def test_name_variants_are_case_insensitive(self):
        root = self.make_repo({"readme.rst": "x", "COPYING": "GPL", ".gitignore": ""})
        self.assertEqual(self.group(root, "essentials").points, 30)


class ReadmeTests(RepoTestCase):
    def test_complete_readme_scores_full(self):
        root = self.make_repo({"README.md": GOOD_README})
        result = self.group(root, "readme")
        self.assertEqual(result.points, 25, [f.message for f in result.findings])

    def test_bare_readme_misses_every_section(self):
        root = self.make_repo({"README.md": "todo\n"})
        result = self.group(root, "readme")
        self.assertEqual(result.points, 0)
        self.assertEqual(len(result.findings), 5)

    def test_missing_readme_is_one_finding(self):
        root = self.make_repo({"main.py": ""})
        result = self.group(root, "readme")
        self.assertEqual(result.points, 0)
        self.assertEqual(len(result.findings), 1)

    def test_badges_do_not_count_as_visuals(self):
        readme = "# X\n\n![build](https://img.shields.io/badge/build-passing-green.svg)\n"
        self.assertEqual(audit.readme_visuals(readme), [])

    def test_html_img_counts_as_visual(self):
        self.assertTrue(audit.readme_visuals('<img src="assets/demo.gif" width="600">'))

    def test_description_skips_badges_and_headings(self):
        readme = "# X\n\n[![ci](https://github.com/a/b/actions/workflows/ci.yml/badge.svg)](x)\n\n" \
                 "Turns messy CSV exports into clean, typed tables in one command.\n"
        self.assertTrue(audit.readme_description(readme).startswith("Turns messy CSV"))

    def test_setext_and_rst_headings(self):
        text = "Project\n=======\n\nInstallation\n------------\n"
        self.assertEqual(audit.readme_headings(text), ["Project", "Installation"])


class FileSetTests(RepoTestCase):
    def test_git_repo_respects_gitignore(self):
        root = self.make_repo({".gitignore": "secret.txt\n", "secret.txt": "x", "app.py": ""}, git=True)
        repo = audit.Repo(root)
        self.assertTrue(repo.is_git)
        self.assertIn("app.py", repo.files)
        self.assertNotIn("secret.txt", repo.files)

    def test_non_git_walk_skips_dependency_dirs(self):
        root = self.make_repo({"app.py": "", "node_modules/lib/index.js": ""})
        repo = audit.Repo(root)
        self.assertFalse(repo.is_git)
        self.assertEqual(repo.files, ["app.py"])


class ReportTests(RepoTestCase):
    def test_report_and_exit_code(self):
        root = self.make_repo({"README.md": GOOD_README, "LICENSE": "MIT", ".gitignore": ""})
        out = io.StringIO()
        with redirect_stdout(out):
            code = audit.main([str(root)])
        self.assertEqual(code, 0)
        self.assertIn("# repo-polish report", out.getvalue())
        self.assertIn("| Essentials | 30/30 |", out.getvalue())

    def test_not_a_directory_is_usage_error(self):
        with redirect_stdout(io.StringIO()), unittest.mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(audit.main(["/definitely/not/here"]), 2)

    def test_grades(self):
        self.assertEqual([audit.grade(s) for s in (95, 85, 75, 65, 10)], list("ABCDF"))


if __name__ == "__main__":
    unittest.main()
