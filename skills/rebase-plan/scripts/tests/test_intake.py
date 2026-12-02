import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SKILL = ROOT / "skills" / "rebase-plan" / "SKILL.md"
COMMAND = ROOT / "commands" / "rebase-plan.md"
STATE = ROOT / "skills" / "rebase-plan" / "scripts" / "rebase_state.py"


class IntakeContractTests(unittest.TestCase):
    def test_skill_frontmatter(self):
        text = SKILL.read_text()
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("name: rebase-plan", text)
        self.assertIn("opencode/autoinvoke: false", text)

    def test_command_wrapper(self):
        text = COMMAND.read_text()
        self.assertIn("subagent: false", text)
        self.assertIn("$ARGUMENTS", text)
        self.assertIn("id: `rebase-plan`", text)
        self.assertNotIn("!`", text)

    def test_references_exist(self):
        refs = ROOT / "skills" / "rebase-plan" / "references"
        self.assertTrue((refs / "input.md").exists())
        self.assertTrue((refs / "passport.md").exists())

    def test_snapshot_foreign_plan_does_not_crash(self):
        repo = Path(tempfile.mkdtemp())
        other = Path(tempfile.mkdtemp())
        try:
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo, check=True)
            (repo / "README.md").write_text("x")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
            plan = other / "plan.md"
            plan.write_text("# Plan\n\n## Goal Capsule\n\n- Objective: x\n")
            proc = subprocess.run(
                [sys.executable, str(STATE), "snapshot", "--plan", str(plan), "--repo", str(repo)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(proc.returncode, 0)
            self.assertTrue(data["ok"])
            self.assertEqual(data["plan"]["relative"], str(plan.resolve()))
            self.assertEqual(data["base"]["kind"], "assumed_head")
        finally:
            shutil.rmtree(repo, ignore_errors=True)
            shutil.rmtree(other, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
