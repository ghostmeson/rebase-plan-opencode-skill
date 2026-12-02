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
        self.assertEqual(data["base"]["kind"], "reconstructed")
        self.assertTrue(data["base"]["commit"])

    def test_snapshot_anchors_file(self):
        anchors = self.tmp / "anchors.txt"
        anchors.write_text("src/example.py\n")
        watch = self.tmp / "watch.txt"
        watch.write_text("docs/architecture.md\n")
        code, data = self.snapshot("--anchors-file", str(anchors), "--design-watch-file", str(watch))
        self.assertEqual(code, 0)
        self.assertIn("base", data)
        self.assertIn("design_changes", data)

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

    def _uncommitted_fixture(self):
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
        return snap2, passport

    def test_uncommitted_fastpath_keeps_guards(self):
        snap, passport = self._uncommitted_fixture()
        _, data = run_json(STATE, "fastpath", "--snapshot", json.dumps(snap), "--passport", json.dumps(passport))
        self.assertEqual(data["state"], "current_uncommitted")

        cases = [
            ("coverage_not_full", "coverage"),
            ("base_not_proven", "base"),
            ("unverified_claims", "claims"),
            ("dirty_paths_intersect", "dirty"),
            ("design_corpus_changed", "design"),
            ("changed_paths_intersect", "changed"),
        ]
        for reason, key in cases:
            with self.subTest(reason=reason):
                s = json.loads(json.dumps(snap))
                p = json.loads(json.dumps(passport))
                if key == "coverage":
                    p["last_run"]["coverage"]["design"] = "partial"
                elif key == "base":
                    s["base"]["quality"] = "reconstructed"
                elif key == "claims":
                    p["claims"][0]["status"] = "unverified"
                elif key == "dirty":
                    s["dirty"].append({"status": "??", "path": "src/example.py"})
                elif key == "design":
                    s["design_changes"].append({"status": "M", "path": "docs/architecture.md"})
                elif key == "changed":
                    s["changed"].append({"status": "M", "path": "src/example.py"})
                _, result = run_json(STATE, "fastpath", "--snapshot", json.dumps(s), "--passport", json.dumps(p))
                self.assertEqual(result["state"], "targeted")
                self.assertIn(reason, result["reasons"])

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
        self.plan.write_text(PLAN.replace("- Add the thing.", "- Add src/example.py and src/example.py."))
        before = self.plan.read_text()
        edits = [{"section": "u1", "field": "Approach", "old": "src/example.py", "new": "src/new.py"}]
        code, data = run_json(STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "edit_not_unique")
        self.assertEqual(data["occurrences"], 2)
        self.assertEqual(before, self.plan.read_text())

    def test_apply_multi_edit_after_line_change(self):
        self.repo.commit("add plan")
        edits = [
            {"section": "goal-capsule", "old": "- Objective: Do the thing.", "new": "- Objective: Do the thing.\n- Extra: a new line."},
            {"section": "u1", "field": "Files", "old": "src/example.py", "new": "src/real.py"},
        ]
        code, data = run_json(STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertEqual(code, 0, data)
        text = self.plan.read_text()
        self.assertIn("- Extra: a new line.", text)
        self.assertIn("src/real.py", text)
        self.assertNotIn("src/example.py", text)

    def test_apply_writes_backup(self):
        self.repo.commit("add plan")
        backup_dir = self.tmp / ".context" / "backup"
        edits = [{"section": "u1", "field": "Files", "old": "src/example.py", "new": "src/real.py"}]
        code, data = run_json(
            STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits),
            "--backup-dir", str(backup_dir),
        )
        self.assertEqual(code, 0, data)
        self.assertTrue(data["backup"])
        self.assertEqual(Path(data["backup"]).read_text(), PLAN)

    def test_apply_preserves_crlf(self):
        self.repo.commit("add plan")
        self.plan.write_bytes(PLAN.replace("\n", "\r\n").encode())
        edits = [{"section": "u1", "field": "Files", "old": "src/example.py", "new": "src/real.py"}]
        code, data = run_json(STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertEqual(code, 0, data)
        after = self.plan.read_bytes()
        self.assertIn(b"src/real.py", after)
        self.assertEqual(after.count(b"\r\n"), after.count(b"\n"))

    def test_apply_digest_guard(self):
        self.repo.commit("add plan")
        edits = [{"section": "u1", "field": "Files", "old": "src/example.py", "new": "src/real.py"}]
        code, data = run_json(STATE, "apply", "--plan", str(self.plan), "--edits", json.dumps(edits), "--expect-digest", "deadbeef")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "plan_changed")

    def test_rename_detected(self):
        self.repo.write("src/a.py", "x = 1\n")
        self.repo.commit("add a")
        self.repo.git("mv", "src/a.py", "src/b.py")
        self.repo.commit("rename a to b")
        code, data = self.snapshot()
        self.assertEqual(code, 0)
        self.assertTrue(any(entry.get("status", "").startswith("R") for entry in data["changed"]))

    def test_design_change_detected(self):
        self.repo.write("docs/architecture.md", "old\n")
        self.repo.commit("add architecture")
        self.repo.write("docs/architecture.md", "new\n")
        code, data = self.snapshot()
        self.assertEqual(code, 0)
        self.assertTrue(data["design_changes"])

    def test_passport_read_corrupt(self):
        path = self.tmp / "bad-passport.json"
        path.write_text("{not json")
        code, data = run_json(STATE, "passport-read", "--path", str(path))
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "passport_invalid")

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
