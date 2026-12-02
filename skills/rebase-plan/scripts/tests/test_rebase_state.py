import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
STATE = SKILL_DIR / "scripts" / "rebase_state.py"
PROBER = SKILL_DIR / "scripts" / "probe_runner.py"


def run_json(script, *args, cwd=None):
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd) if cwd else None,
        timeout=60,
    )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise AssertionError(f"non-JSON output ({proc.returncode}): {proc.stdout}\n{proc.stderr}")
    return proc.returncode, data


class GitRepo:
    def __init__(self, root: Path):
        self.root = root
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test User")
        self.git("config", "user.email", "test@example.com")

    def git(self, *args):
        proc = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, text=True)
        if proc.returncode != 0:
            raise AssertionError(proc.stderr)
        return proc.stdout.strip()

    def write(self, rel: str, content: str):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def commit(self, message: str):
        self.git("add", "-A")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")


PLAN = """---
title: Example - Plan
type: feat
date: 2026-01-01
---

# Example - Plan

## Goal Capsule

- Objective: Do the thing.

## Product Contract

### Summary

A thing.

### Requirements

- R1. The thing exists.

## Implementation Units

### U1. Make the thing

**Goal:** Make it.

**Files:**
- `src/example.py`

**Approach:**
- Add the thing.

**Verification:** The thing exists.
"""


class RebaseStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = GitRepo(self.tmp)
        self.plan = self.repo.write("docs/plans/example-plan.md", PLAN)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def snapshot(self, *extra):
        return run_json(STATE, "snapshot", "--plan", str(self.plan), "--repo", str(self.repo.root), *extra)

    def test_headings_markdown(self):
        code, data = run_json(STATE, "headings", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        ids = [s["id"] for s in data["sections"]]
        self.assertIn("goal-capsule", ids)
        self.assertIn("implementation-units", ids)
        self.assertTrue(any(s.get("unit") == "U1" for s in data["sections"]))

    def test_headings_html(self):
        html = self.repo.write(
            "docs/plans/example.html",
            "<html><body><h1>Example</h1><h2 id=\"goal-capsule\">Goal Capsule</h2>"
            "<h2 id=\"implementation-units\">Implementation Units</h2><h3 id=\"u1\">U1. Do it</h3></body></html>",
        )
        code, data = run_json(STATE, "headings", "--plan", str(html))
        self.assertEqual(code, 0)
        self.assertEqual(data["format"], "html")
        self.assertTrue(any(s.get("unit") == "U1" for s in data["sections"]))
        self.assertIn("goal-capsule", [s["id"] for s in data["sections"]])

    def test_snapshot_plan_commit(self):
        self.repo.commit("add plan")
        code, data = self.snapshot()
        self.assertEqual(code, 0)
        self.assertEqual(data["base"]["kind"], "plan_commit")
        self.assertEqual(data["base"]["quality"], "proven")
        self.assertTrue(data["base"]["ancestor"])
        self.assertFalse(data["base"]["diverged"])

    def test_snapshot_plan_dirty(self):
        self.repo.commit("add plan")
        self.plan.write_text(PLAN + "\n<!-- edit -->\n")
        code, data = self.snapshot()
        self.assertEqual(code, 0)
        self.assertEqual(data["base"]["kind"], "plan_commit_dirty")
        self.assertTrue(data["base"]["plan_dirty"])

    def test_snapshot_assumed_head(self):
        # An untracked plan with a committed repo falls back to the assumed HEAD.
        self.repo.write("README.md", "hello")
        self.repo.commit("init")
        untracked = self.repo.write("docs/plans/untracked-plan.md", PLAN)
        code, data = run_json(STATE, "snapshot", "--plan", str(untracked), "--repo", str(self.repo.root))
        self.assertEqual(code, 0)
        self.assertEqual(data["base"]["kind"], "assumed_head")
        self.assertEqual(data["base"]["quality"], "reconstructed")

    def test_snapshot_no_git(self):
        plain = Path(tempfile.mkdtemp())
        plan = plain / "plan.md"
        plan.write_text(PLAN)
        code, data = run_json(STATE, "snapshot", "--plan", str(plan), "--repo", str(plain))
        self.assertEqual(code, 0)
        self.assertTrue(data["no_git"])
        self.assertEqual(data["base"]["quality"], "survey")
        shutil.rmtree(plain, ignore_errors=True)

    def test_reconstructed_after_delete(self):
        self.repo.write("src/example.py", "x = 1\n")
        self.repo.commit("add plan and anchor")
        self.repo.git("rm", "docs/plans/example-plan.md")
        self.repo.commit("remove plan")
        self.plan.parent.mkdir(parents=True, exist_ok=True)
        self.plan.write_text(PLAN + "\n<!-- new content -->\n")
        code, data = self.snapshot("--anchor", "src/example.py")
        self.assertEqual(code, 0)
        self.assertIn(data["base"]["kind"], ("reconstructed", "assumed_head"))

    def test_fastpath_current(self):
        self.repo.commit("add plan")
        _, snap = self.snapshot()
        passport = {
            "schema": "ce-rebase-passport/v1",
            "plan": {"path": "docs/plans/example-plan.md", "digest": snap["plan"]["digest"], "post_run_digest": snap["plan"]["digest"]},
            "repo": snap["repo"],
            "base": snap["base"],
            "read_set": ["src/example.py"],
            "write_set": ["src/example.py"],
            "claims": [{"id": "U1:path:1", "status": "verified"}],
            "last_run": {"verified_head": snap["repo"]["head"], "coverage": {"locators": "ok", "write_set": "ok", "design": "ok", "git": "ok"}},
        }
        code, data = run_json(STATE, "fastpath", "--snapshot", json.dumps(snap), "--passport", json.dumps(passport))
        self.assertEqual(code, 0)
        self.assertEqual(data["state"], "current")

    def test_fastpath_uncommitted_rebase(self):
        self.repo.commit("add plan")
        _, snap = self.snapshot()
        self.plan.write_text(PLAN + "\n<!-- rebased -->\n")
        _, snap2 = self.snapshot()
        passport = {
            "schema": "ce-rebase-passport/v1",
            "plan": {"path": "docs/plans/example-plan.md", "digest": snap["plan"]["digest"], "post_run_digest": snap2["plan"]["digest"]},
            "repo": snap2["repo"],
            "base": snap2["base"],
            "read_set": ["src/example.py"],
            "write_set": ["src/example.py"],
            "claims": [{"id": "U1:path:1", "status": "verified"}],
            "last_run": {"verified_head": snap2["repo"]["head"], "coverage": {"locators": "ok", "write_set": "ok", "design": "ok", "git": "ok"}},
        }
        code, data = run_json(STATE, "fastpath", "--snapshot", json.dumps(snap2), "--passport", json.dumps(passport))
        self.assertEqual(code, 0)
        self.assertEqual(data["state"], "current_uncommitted")

    def test_apply_field_scope(self):
        self.repo.commit("add plan")
        edits = [{"section": "u1", "field": "Files", "old": "src/example.py", "new": "src/real.py"}]
        code, data = run_json(STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertEqual(code, 0)
        self.assertTrue(data["ok"])
        self.assertIn("src/real.py", self.plan.read_text())
        self.assertNotIn("src/example.py", self.plan.read_text())

    def test_apply_rejects_non_unique(self):
        self.repo.commit("add plan")
        before = self.plan.read_text()
        edits = [{"section": "goal-capsule", "old": "Objective", "new": "Objective"}]
        code, data = run_json(STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertNotEqual(code, 0)
        self.assertFalse(data["ok"])
        self.assertEqual(before, self.plan.read_text())

    def test_apply_digest_guard(self):
        self.repo.commit("add plan")
        edits = [{"section": "u1", "field": "Files", "old": "src/example.py", "new": "src/real.py"}]
        code, data = run_json(STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits), "--expect-digest", "deadbeef")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "plan_changed")

    def test_passport_roundtrip(self):
        self.repo.commit("add plan")
        passport = {
            "schema": "ce-rebase-passport/v1",
            "plan": {"path": "docs/plans/example-plan.md", "digest": "abc"},
            "repo": {"identity": "x"},
            "base": {"kind": "plan_commit"},
            "read_set": [],
            "write_set": [],
            "claims": [],
        }
        path = self.tmp / ".context" / "compound-engineering" / "rebase" / "p.json"
        code, data = run_json(STATE, "passport-write", "--path", str(path), "--data", json.dumps(passport))
        self.assertEqual(code, 0)
        code, data = run_json(STATE, "passport-read", "--path", str(path))
        self.assertEqual(code, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(data["passport"]["schema"], "ce-rebase-passport/v1")

    def test_validate_finds_unclosed_fence(self):
        self.plan.write_text(PLAN + "\n```\nunclosed\n")
        code, data = run_json(STATE, "validate", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        self.assertIn("unclosed_fence", data["issues"])


class ProbeRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = GitRepo(self.tmp)
        self.repo.write("src/example.py", "def hello(name):\n    return name\n")
        self.repo.write("package.json", json.dumps({"scripts": {"test": "pytest"}}))
        self.repo.write("config.json", json.dumps({"a": {"b": 1}}))
        self.repo.write("config.toml", "[a]\nb = 1\n")
        self.repo.write("config.yaml", "a: 1\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def probe(self, op, value):
        code, data = run_json(PROBER, "--repo", str(self.repo.root), "--probe", json.dumps({"op": op, "value": value}))
        self.assertEqual(code, 0)
        return data["results"][0]

    def test_paths(self):
        self.assertEqual(self.probe("path_exists", "src/example.py")["status"], "pass")
        self.assertEqual(self.probe("path_absent", "src/missing.py")["status"], "pass")

    def test_symbol_present(self):
        result = self.probe("symbol_present", {"path": "src/example.py", "name": "hello"})
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["lines"], [1])

    def test_signature_matches(self):
        result = self.probe("signature_matches", {"path": "src/example.py", "name": "hello", "pattern": r"def hello\(name\)"})
        self.assertEqual(result["status"], "pass")

    def test_command_available(self):
        self.assertEqual(self.probe("command_available", "python3")["status"], "pass")

    def test_command_target_exists(self):
        result = self.probe("command_target_exists", {"tool": "npm", "target": "test"})
        self.assertEqual(result["status"], "pass")

    def test_config_keys(self):
        self.assertEqual(self.probe("config_key_present", {"file": "config.json", "key": "a.b"})["status"], "pass")
        self.assertEqual(self.probe("config_key_present", {"file": "config.toml", "key": "a.b"})["status"], "pass")
        self.assertEqual(self.probe("config_key_present", {"file": "config.yaml", "key": "a"})["status"], "pass")

    def test_path_traversal(self):
        result = self.probe("path_exists", "../../etc/passwd")
        self.assertEqual(result["status"], "unknown")

    def test_unknown_op(self):
        result = self.probe("shell", "rm -rf /")
        self.assertEqual(result["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
