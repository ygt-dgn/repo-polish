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


# Fake credentials are assembled at runtime so this file never contains a
# literal match; otherwise auditing this repository would flag its own tests.
FAKE_AWS = "AKIA" + "Q7RZ" * 4
FAKE_GITHUB = "ghp_" + "a1B2" * 9
FAKE_ANTHROPIC = "sk-" + "ant-api03-" + "Zq9" * 10
FAKE_OPENAI = "sk-" + "proj-" + "Ab3D" * 6
FAKE_PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----\n"


class SecretsTests(RepoTestCase):
    def test_clean_repo_keeps_full_points(self):
        root = self.make_repo({"app.py": "import os\nKEY = os.environ['API_KEY']\n"})
        result = self.group(root, "secrets")
        self.assertEqual(result.points, 25)
        self.assertEqual(result.findings, [])

    def test_each_provider_is_detected_with_location(self):
        root = self.make_repo({"config.py": f"AWS = '{FAKE_AWS}'\nGH = '{FAKE_GITHUB}'\n",
                               "keys/id_rsa": FAKE_PRIVATE_KEY})
        result = self.group(root, "secrets")
        self.assertEqual(result.points, 0)
        paths = sorted(f.path for f in result.findings)
        self.assertEqual(paths, ["config.py:1", "config.py:2", "keys/id_rsa:1"])
        self.assertTrue(all(f.severity == "critical" for f in result.findings))

    def test_anthropic_key_is_not_double_reported_as_openai(self):
        hits = audit.scan_text(f"a = '{FAKE_ANTHROPIC}'\nb = '{FAKE_OPENAI}'")
        self.assertEqual([kind for _, kind, _ in hits], ["Anthropic API key", "OpenAI API key"])

    def test_secret_values_are_masked_in_report(self):
        root = self.make_repo({"settings.py": f"TOKEN = '{FAKE_GITHUB}'\n"})
        out = io.StringIO()
        with redirect_stdout(out):
            code = audit.main([str(root)])
        self.assertEqual(code, 1, "critical findings must fail the exit code")
        self.assertNotIn(FAKE_GITHUB, out.getvalue())
        self.assertIn("`ghp_…`", out.getvalue())

    def test_placeholders_and_ignore_marker_are_skipped(self):
        text = ("AWS = 'AKIAIOSFODNN7EXAMPLE'\n"
                f"KEY = '{FAKE_AWS}'  # repo-polish: ignore\n")
        self.assertEqual(audit.scan_text(text), [])

    def test_env_files_flagged_but_templates_allowed(self):
        root = self.make_repo({".env": "DB=x", "api/.env.production": "X=1", ".env.example": "DB="})
        flagged = sorted(f.path for f in self.group(root, "secrets").findings)
        self.assertEqual(flagged, [".env", "api/.env.production"])

    def test_binary_files_are_skipped(self):
        root = self.make_repo({"blob.bin": b"\x00\x01" + FAKE_AWS.encode()})
        self.assertEqual(self.group(root, "secrets").findings, [])


class HygieneTests(RepoTestCase):
    def test_clean_git_repo_keeps_full_points(self):
        root = self.make_repo({"app.py": "", ".gitignore": "__pycache__/\n"}, git=True)
        result = self.group(root, "hygiene")
        self.assertEqual(result.points, 10)
        self.assertEqual(result.findings, [])

    def test_tracked_junk_is_grouped_per_category(self):
        root = self.make_repo({
            "node_modules/a/index.js": "", "node_modules/b/index.js": "",
            "pkg/__pycache__/mod.cpython-312.pyc": b"\x00",
            ".DS_Store": b"\x00",
        }, git=True)
        result = self.group(root, "hygiene")
        warns = [f for f in result.findings if f.severity == "warn"]
        self.assertEqual(len(warns), 3)
        self.assertIn("Dependency directory (node_modules/): 2 files", warns[0].message)
        self.assertEqual(result.points, 1)

    def test_editor_settings_are_info_only(self):
        root = self.make_repo({".vscode/settings.json": "{}"}, git=True)
        result = self.group(root, "hygiene")
        self.assertEqual(result.points, 10)
        self.assertEqual([f.severity for f in result.findings], ["info"])

    def test_large_file_is_flagged(self):
        root = self.make_repo({"data.csv": "x"}, git=True)
        with open(root / "data.csv", "wb") as fh:
            fh.truncate(audit.LARGE_FILE_BYTES + 1)
        result = self.group(root, "hygiene")
        self.assertEqual([f.path for f in result.findings], ["data.csv"])

    def test_penalty_floors_at_zero(self):
        root = self.make_repo({"node_modules/x.js": "", "a.pyc": b"\x00", ".DS_Store": b"\x00",
                               "venv/pyvenv.cfg": "home = /usr"}, git=True)
        self.assertEqual(self.group(root, "hygiene").points, 0)

    def test_non_git_folder_gets_info_note(self):
        root = self.make_repo({"app.py": ""})
        result = self.group(root, "hygiene")
        self.assertEqual(result.points, 10)
        self.assertIn("Not a git repository", result.findings[0].message)


class TrustTests(RepoTestCase):
    def test_no_tests_no_ci(self):
        root = self.make_repo({"app.py": ""})
        result = self.group(root, "trust")
        self.assertEqual(result.points, 0)
        self.assertEqual(len(result.findings), 2)

    def test_test_file_conventions(self):
        for path in ("tests/test_app.py", "pkg/app_test.go", "src/Button.test.tsx",
                     "src/test/java/AppTest.java", "spec/user_spec.rb", "__tests__/a.js"):
            with self.subTest(path=path):
                self.assertRegex(path, audit.TEST_FILE)
        for path in ("contest.py", "latest/notes.md", "src/testing_utils.py"):
            with self.subTest(path=path):
                self.assertNotRegex(path, audit.TEST_FILE)

    def test_ci_detection(self):
        root = self.make_repo({".github/workflows/ci.yml": "on: push", "tests/test_x.py": ""})
        self.assertEqual(self.group(root, "trust").points, 10)


class ScoringTests(RepoTestCase):
    def test_groups_add_up_to_100(self):
        root = self.make_repo({"README.md": "# x"})
        self.assertEqual(sum(r.max_points for r in audit.run_audit(root)), 100)

    def test_polished_repo_scores_100(self):
        root = self.make_repo({
            "README.md": GOOD_README, "LICENSE": "MIT", ".gitignore": "__pycache__/\n",
            "weather/cli.py": "", "tests/test_cli.py": "", ".github/workflows/ci.yml": "on: push",
        }, git=True)
        results = audit.run_audit(root)
        self.assertEqual(audit.total_score(results), 100, [f.message for r in results for f in r.findings])

    def test_empty_folder_scores_f(self):
        root = self.make_repo({"main.py": ""})
        self.assertEqual(audit.grade(audit.total_score(audit.run_audit(root))), "F")


class GitIgnoreTests(unittest.TestCase):
    """Fallback .gitignore matching, used when git itself can't run."""

    def matcher(self, text: str) -> "audit.GitIgnore":
        return audit.GitIgnore(text.splitlines())

    def test_basename_glob_matches_at_any_depth(self):
        ig = self.matcher("*.log\n.env\n")
        self.assertTrue(ig.ignored("debug.log", is_dir=False))
        self.assertTrue(ig.ignored("api/server/.env", is_dir=False))
        self.assertFalse(ig.ignored("src/app.py", is_dir=False))

    def test_comments_blanks_and_negation(self):
        ig = self.matcher("# secrets\n\n.env*\n!.env.example\n")
        self.assertTrue(ig.ignored(".env.local", is_dir=False))
        self.assertFalse(ig.ignored(".env.example", is_dir=False))

    def test_dir_only_and_anchored_patterns(self):
        ig = self.matcher("build/\n/docs/private\n**/cache\n")
        self.assertTrue(ig.ignored("build", is_dir=True))
        self.assertFalse(ig.ignored("build", is_dir=False))
        self.assertTrue(ig.ignored("docs/private", is_dir=True))
        self.assertFalse(ig.ignored("src/docs/private", is_dir=True))
        self.assertTrue(ig.ignored("a/b/cache", is_dir=True))


class NonGitFallbackTests(RepoTestCase):
    """Folders where git is missing or not initialised must still respect .gitignore."""

    def test_ignored_env_is_not_a_secret_finding(self):
        root = self.make_repo({".gitignore": ".env\n", ".env": f"AWS={FAKE_AWS}\n", "app.py": ""})
        self.assertEqual(self.group(root, "secrets").findings, [])

    def test_ignored_files_are_not_listed(self):
        root = self.make_repo({".gitignore": "*.log\nsecret/\n", "x.log": "", "secret/k.txt": "", "app.py": ""})
        self.assertEqual(audit.Repo(root).files, [".gitignore", "app.py"])

    def test_unignored_node_modules_is_a_hygiene_warning(self):
        root = self.make_repo({"node_modules/chalk/index.js": "", "app.js": ""})
        repo = audit.Repo(root)
        self.assertEqual(repo.skipped_dirs, ["node_modules"])
        warns = [f for f in self.group(root, "hygiene").findings if f.severity == "warn"]
        self.assertEqual(len(warns), 1)
        self.assertIn("node_modules/", warns[0].message)

    def test_ignored_node_modules_is_fine(self):
        root = self.make_repo({".gitignore": "node_modules/\n", "node_modules/chalk/index.js": "", "app.js": ""})
        self.assertEqual(audit.Repo(root).skipped_dirs, [])
        self.assertEqual(self.group(root, "hygiene").points, 10)

    def test_git_folder_without_working_git_says_so(self):
        root = self.make_repo({".git/HEAD": "ref: refs/heads/main\n", "app.py": ""})
        with unittest.mock.patch.object(audit, "_is_git_repo", return_value=False):
            repo = audit.Repo(root)
            result = audit.check_hygiene(repo)
        self.assertTrue(repo.git_unavailable)
        self.assertNotIn(".git/HEAD", repo.files)
        self.assertIn("git isn't available", result.findings[0].message)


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
