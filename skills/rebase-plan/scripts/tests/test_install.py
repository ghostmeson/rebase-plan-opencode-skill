import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "skills" / "rebase-plan" / "scripts" / "install-global.sh"


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.env = os.environ.copy()
        self.env["HOME"] = str(self.home)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def run_script(self, flag):
        return subprocess.run(
            ["bash", str(SCRIPT), flag],
            cwd=str(ROOT),
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def dest(self, *parts):
        return self.home / ".config" / "opencode" / Path(*parts)

    def test_root_wrapper(self):
        wrapper = ROOT / "install.sh"
        self.assertTrue(wrapper.exists())
        result = subprocess.run(
            ["bash", str(wrapper), "--check"],
            cwd=str(ROOT),
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)

    def test_check_install_uninstall(self):
        before = self.run_script("--check")
        self.assertNotEqual(before.returncode, 0)

        installed = self.run_script("--install")
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertTrue(self.dest("skills", "rebase-plan", "SKILL.md").exists())
        self.assertTrue(self.dest("agents", "rebase-evidence.md").exists())
        self.assertTrue(self.dest("commands", "rebase-plan.md").exists())
        self.assertTrue(self.dest(".rebase-plan-manifest.tsv").exists())

        check = self.run_script("--check")
        self.assertEqual(check.returncode, 0, check.stderr)

        removed = self.run_script("--uninstall")
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(self.dest("skills", "rebase-plan", "SKILL.md").exists())
        self.assertFalse(self.dest("agents", "rebase-evidence.md").exists())
        self.assertFalse(self.dest("commands", "rebase-plan.md").exists())

    def test_refuses_unmanaged_destination(self):
        target = self.dest("agents", "rebase-evidence.md")
        target.parent.mkdir(parents=True)
        target.write_text("user-owned\n")
        result = self.run_script("--install")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(), "user-owned\n")

    def test_agent_permissions_are_deny_by_default(self):
        text = (ROOT / "agents" / "rebase-evidence.md").read_text()
        self.assertIn('action: "*"', text)
        self.assertIn("effect: deny", text)
        for action in ("webfetch", "websearch", "external_directory"):
            self.assertRegex(text, rf"action: {action}\n\s+resource: \"\*\"\n\s+effect: deny")
        self.assertNotIn("action: shell", text)
        self.assertNotIn('action: edit\n    resource: "*"\n    effect: allow', text)

    def test_refuses_install_from_installed_copy(self):
        self.assertEqual(self.run_script("--install").returncode, 0)
        installed_script = self.dest("skills", "rebase-plan", "scripts", "install-global.sh")
        result = subprocess.run(
            ["bash", str(installed_script), "--install"],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing to install from the installed copy", result.stderr)

    def test_manifest_uninstall_removes_only_matching_files(self):
        self.assertEqual(self.run_script("--install").returncode, 0)
        target = self.dest("agents", "rebase-evidence.md")
        target.write_text("modified after install\n")
        result = self.run_script("--uninstall")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
