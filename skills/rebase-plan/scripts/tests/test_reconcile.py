import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
STATE = SKILL_DIR / "scripts" / "rebase_state.py"


def run_json(*args):
    proc = subprocess.run(
        [sys.executable, str(STATE), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode, json.loads(proc.stdout)


PLAN = """---
title: Reconcile Fixture - Plan
type: feat
date: 2026-01-01
---

# Reconcile Fixture - Plan

## Goal Capsule

- Objective: Prove the claims.

## Product Contract

### Summary

A fixture.

### Requirements

- R1. The fixture exists.

## Planning Contract

### Key Technical Decisions

- KTD1. Use `docs/architecture.md` as the anchor.

## Implementation Units

### U1. Move the example

**Goal:** Move it.

**Files:**
- `src/old.py`

**Approach:**
- Move `src/old.py` to the new module.

```python
# example: src/old.py
```

**Verification:** The command `pytest tests/test_example.py` passes.

## Verification Contract

| Gate | Command |
|---|---|
| Unit | `pytest tests/test_example.py` |

## Definition of Done

- The example exists.

## Sources / Research

- `docs/research.md` is provenance.
"""


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-b", "main"], cwd=self.tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.tmp, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=self.tmp, check=True)
        self.plan = self.tmp / "docs" / "plans" / "fixture.md"
        self.plan.parent.mkdir(parents=True)
        self.plan.write_text(PLAN)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_claims_extract_paths_and_commands(self):
        code, data = run_json("claims", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        values = [c["value"] for c in data["claims"]]
        self.assertIn("src/old.py", values)
        self.assertIn("pytest tests/test_example.py", values)
        self.assertIn("src/old.py", data["write_set"])
        self.assertNotIn("docs/research.md", values)

    def test_claim_has_field_span(self):
        code, data = run_json("claims", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        claim = next(c for c in data["claims"] if c["value"] == "src/old.py" and c["field"] == "Files")
        self.assertIn("span", claim)
        self.assertIn("field_span", claim)
        self.assertEqual(claim["status"], "unverified")

    def test_verification_table_command_is_claimed(self):
        self.plan.write_text(PLAN.replace(
            "**Verification:** The command `pytest tests/test_example.py` passes.",
            "**Verification:** Tests pass.",
        ))
        code, data = run_json("claims", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        self.assertTrue(any(
            claim["section"] == "verification-contract" and claim["value"] == "pytest tests/test_example.py"
            for claim in data["claims"]
        ))

    def test_path_line_and_url_tokens(self):
        self.plan.write_text(PLAN.replace(
            "- `src/old.py`",
            "- `src/old.py:12` and `https://example.com/docs`",
        ))
        code, data = run_json("claims", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        values = [claim["value"] for claim in data["claims"]]
        self.assertIn("src/old.py", values)
        self.assertNotIn("src/old.py:12", values)
        self.assertFalse(any(value.startswith("https://") for value in values))

    def test_apply_missing_field(self):
        edits = [{"section": "u1", "field": "NoSuchField", "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "field_not_found")

    def test_apply_missing_section_with_span(self):
        edits = [{"section": "u9", "span": [1, 5], "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "section_not_found")

    def test_truncation(self):
        code, data = run_json("claims", "--plan", str(self.plan), "--max-claims", "1")
        self.assertEqual(code, 0)
        self.assertTrue(data["truncated"])
        self.assertEqual(len(data["claims"]), 1)

    def test_apply_only_field_not_code_example(self):
        edits = [{"section": "u1", "field": "Files", "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertEqual(code, 0, data)
        text = self.plan.read_text()
        self.assertIn("- `src/new.py`", text)
        self.assertIn("# example: src/old.py", text)
        self.assertEqual(text.count("src/new.py"), 1)

    def test_apply_scopes_approach_field(self):
        edits = [{"section": "u1", "field": "Approach", "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertEqual(code, 0, data)
        text = self.plan.read_text()
        # The Approach field contains the path once; the code fence is outside the field span.
        self.assertIn("Move `src/new.py`", text)
        self.assertIn("# example: src/old.py", text)

    def test_apply_rejects_fenced_block(self):
        edits = [{"section": "u1", "old": "# example: src/old.py", "new": "# example: src/new.py"}]
        code, data = run_json("apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "edit_in_fenced_block")

    def test_apply_digest_guard(self):
        edits = [{"section": "u1", "field": "Files", "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(self.plan), "--edits", json.dumps(edits), "--expect-digest", "bad")
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "plan_changed")
        self.assertIn("src/old.py", self.plan.read_text())


if __name__ == "__main__":
    unittest.main()
