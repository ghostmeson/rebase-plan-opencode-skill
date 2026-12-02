import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
STATE = SKILL_DIR / "scripts" / "rebase_state.py"

PLAN = """---
title: Handoff Fixture - Plan
type: feat
date: 2026-01-01
---

# Handoff Fixture - Plan

## Goal Capsule

- Objective: Handoff.

## Product Contract

### Summary

A fixture.

### Requirements

- R1. The fixture exists.

## Planning Contract

### Key Technical Decisions

- KTD1. Use the fixture.

## Implementation Units

### U1. First unit

**Goal:** First.

**Requirements:** R1.

**Dependencies:** None.

**Files:**
- `src/one.py`

**Verification:** The first file exists.

### U2. Second unit

**Goal:** Second.

**Requirements:** R1.

**Dependencies:** U1.

**Files:**
- `src/two.py`

**Verification:** The second file exists.

## Verification Contract

| Gate | Command |
|---|---|
| Unit | `pytest tests/test_one.py` |

## Definition of Done

- The fixture exists.
"""


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-b", "main"], cwd=self.tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.tmp, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=self.tmp, check=True)
        self.plan = self.tmp / "docs" / "plans" / "handoff.md"
        self.plan.parent.mkdir(parents=True)
        self.plan.write_text(PLAN)
        subprocess.run(["git", "add", "-A"], cwd=self.tmp, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.tmp, check=True, capture_output=True)
        self.digest = self.sha(self.plan)
        _, snapshot = self.snapshot()
        self.repo = snapshot["repo"]
        self.passport = self.make_passport()

    def snapshot(self):
        proc = subprocess.run(
            [sys.executable, str(STATE), "snapshot", "--plan", str(self.plan), "--repo", str(self.tmp)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return proc.returncode, json.loads(proc.stdout)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sha(self, path):
        import hashlib
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def make_passport(self, **overrides):
        proc = subprocess.run(
            [sys.executable, str(STATE), "claims", "--plan", str(self.plan)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        claims_data = json.loads(proc.stdout)
        data = {
            "schema": "ce-rebase-passport/v1",
            "plan": {"path": "docs/plans/handoff.md", "digest": self.digest, "post_run_digest": self.digest},
            "repo": self.repo,
            "base": {"kind": "plan_commit", "quality": "proven", "ancestor": True, "diverged": False},
            "read_set": claims_data["read_set"],
            "write_set": claims_data["write_set"],
            "claims": [
                {"id": claim["id"], "section": claim["section"], "kind": claim["kind"], "value": claim["value"], "status": "verified"}
                for claim in claims_data["claims"]
            ],
            "last_run": {"verified_head": "x", "coverage": {"locators": "ok", "write_set": "ok", "design": "ok", "git": "ok"}},
        }
        data.update(overrides)
        return data

    def gate(self, passport=None):
        proc = subprocess.run(
            [sys.executable, str(STATE), "gate", "--plan", str(self.plan), "--passport", json.dumps(passport or self.passport)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return proc.returncode, json.loads(proc.stdout)

    def test_eligible(self):
        code, data = self.gate()
        self.assertEqual(code, 0)
        self.assertTrue(data["eligible"], data)

    def test_missing_section(self):
        text = self.plan.read_text().replace("## Definition of Done\n\n- The fixture exists.\n", "")
        self.plan.write_text(text)
        code, data = self.gate()
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "missing_sections" for b in data["blockers"]))

    def test_dependency_cycle(self):
        text = self.plan.read_text().replace("**Dependencies:** U1.", "**Dependencies:** U2.")
        self.plan.write_text(text)
        code, data = self.gate()
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "dependency_cycle" for b in data["blockers"]))

    def test_partial_coverage(self):
        passport = self.make_passport()
        passport["last_run"]["coverage"] = {"locators": "ok", "write_set": "partial", "design": "ok", "git": "ok"}
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "coverage_not_full" for b in data["blockers"]))

    def test_digest_mismatch(self):
        passport = self.make_passport()
        passport["plan"]["digest"] = "bad"
        passport["plan"]["post_run_digest"] = "bad"
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "plan_digest_mismatch" for b in data["blockers"]))

    def test_repo_identity_mismatch(self):
        passport = self.make_passport()
        passport["repo"]["identity"] = "other"
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "repo_identity_mismatch" for b in data["blockers"]))

    def test_claim_index_mismatch(self):
        passport = self.make_passport()
        passport["write_set"] = []
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "claim_index_mismatch" for b in data["blockers"]))

    def test_truncated_claim_index_blocks(self):
        passport = self.make_passport()
        passport["plan"]["truncated"] = True
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "claim_index_truncated" for b in data["blockers"]))

    def test_open_conflicts_block(self):
        passport = self.make_passport()
        passport["last_run"]["conflicts"] = ["KTD1"]
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "open_conflicts" for b in data["blockers"]))

    def test_partial_landing_requires_confirmation(self):
        passport = self.make_passport()
        passport["last_run"]["partial_landing_required"] = True
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "partial_landing_unconfirmed" for b in data["blockers"]))

    def test_launch_blocking_question(self):
        self.plan.write_text(self.plan.read_text() + "\n## Open Questions\n\n### Resolve Before Planning\n\n- One.\n")
        code, data = self.gate()
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "launch_blocking_question" for b in data["blockers"]))

    def test_missing_dependency(self):
        text = self.plan.read_text().replace("**Dependencies:** U1.", "**Dependencies:** U9.")
        self.plan.write_text(text)
        code, data = self.gate()
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "missing_dependencies" for b in data["blockers"]))

    def test_base_not_proven(self):
        passport = self.make_passport()
        passport["base"]["quality"] = "reconstructed"
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "base_not_proven" for b in data["blockers"]))

    def test_unverified_claims(self):
        passport = self.make_passport()
        passport["claims"][0]["status"] = "unverified"
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "unverified_claims" for b in data["blockers"]))

    def test_empty_claim_index(self):
        passport = self.make_passport()
        passport["claims"] = []
        code, data = self.gate(passport)
        self.assertEqual(code, 0)
        self.assertFalse(data["eligible"])
        self.assertTrue(any(b["kind"] == "empty_claim_index" for b in data["blockers"]))

    def test_handoff_reference_is_no_auto_invoke(self):
        text = (SKILL_DIR / "references" / "handoff.md").read_text().lower()
        self.assertIn("never auto-invoke", text)
        self.assertIn("/ce-work", text)

    def test_agent_roles_are_read_only(self):
        for name in ("locator", "write-set", "design-anchor"):
            text = (SKILL_DIR / "references" / "agents" / f"{name}.md").read_text().lower()
            self.assertIn("read-only", text)
            self.assertIn("do not edit", text)


if __name__ == "__main__":
    unittest.main()
