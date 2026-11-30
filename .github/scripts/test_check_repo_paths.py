from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from check_repo_paths import inspect_paths


class PathChecks(unittest.TestCase):
    def test_new_path_can_conflict_with_existing_directory(self):
        old = "ARA/Results/existing.csv"
        new = "ARA/results/new.csv"
        findings = inspect_paths({old, new}, {new}, 180)
        self.assertEqual(set(findings[new]), {"case_collision"})
        self.assertNotIn(old, findings)

    def test_windows_names_and_unicode_length(self):
        for name in ("NUL.txt", "COM².csv", "bad?.txt", "tail."):
            with self.subTest(name=name):
                self.assertIn("windows_name", inspect_paths({name}, {name}, 180)[name])
        self.assertEqual(inspect_paths({"a/😀"}, {"a/😀"}, 3)["a/😀"]["length"],
                         "4 UTF-16 code units exceeds 3")

    def test_legacy_audit_and_rename_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
            git("init", "-q")
            git("config", "--local", "user.name", "Path fixture")
            git("config", "--local", "user.email", "fixture@example.invalid")
            git("config", "--local", "commit.gpgsign", "false")
            git("config", "--local", "core.hooksPath", "disabled-test-hooks")
            old = "old-long-path.txt"
            (root / old).write_text("fixture", encoding="utf-8")
            (root / "ok.txt").write_text("rename source", encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "fixture")
            script = Path(__file__).with_name("check_repo_paths.py").resolve()

            def check(*args):
                return subprocess.run([sys.executable, str(script), *args, "--max-length", "12"],
                                      cwd=root, capture_output=True, text=True)

            self.assertEqual(check("--staged").returncode, 0)
            audit = check("--all")
            self.assertEqual(audit.returncode, 0)
            self.assertIn(old, audit.stdout)
            git("mv", "ok.txt", "new-long-rename.txt")
            blocked = check("--staged")
            self.assertEqual(blocked.returncode, 1)
            self.assertIn("new-long-rename.txt", blocked.stdout)
            self.assertNotIn(old, blocked.stdout)
            git("commit", "-qm", "rename fixture")
            self.assertEqual(check("--base", "HEAD^").returncode, 1)
