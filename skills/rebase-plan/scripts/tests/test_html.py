import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
STATE = SKILL_DIR / "scripts" / "rebase_state.py"

HTML = """<!doctype html>
<html><body>
<h1>Example</h1>
<section><h2 id="goal-capsule">Goal Capsule</h2><p>Do it.</p></section>
<section><h2 id="product-contract">Product Contract</h2><p>R1.</p></section>
<section><h2 id="implementation-units">Implementation Units</h2>
<h3 id="u1">U1. Move it</h3>
<p><strong>Files:</strong></p><p><code>src/old.py</code></p>
<p><strong>Approach:</strong> Move <code>src/old.py</code>.</p>
</section>
<section><h2 id="verification-contract">Verification Contract</h2><p>Run it.</p></section>
<section><h2 id="definition-of-done">Definition of Done</h2><p>Done.</p></section>
</body></html>
"""


def run_json(*args):
    proc = subprocess.run([sys.executable, str(STATE), *args], capture_output=True, text=True, timeout=60)
    return proc.returncode, json.loads(proc.stdout)


class HtmlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.plan = self.tmp / "plan.html"
        self.plan.write_text(HTML)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_headings(self):
        code, data = run_json("headings", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        self.assertEqual(data["format"], "html")
        ids = [s["id"] for s in data["sections"]]
        self.assertIn("goal-capsule", ids)
        self.assertIn("u1", ids)

    def test_claims_extract_files(self):
        code, data = run_json("claims", "--plan", str(self.plan))
        self.assertEqual(code, 0)
        self.assertIn("src/old.py", data["write_set"])
        self.assertTrue(any(c["field"] == "Files" for c in data["claims"]))

    def test_anchorless_ids_are_synthesized(self):
        plain = self.tmp / "plain.html"
        plain.write_text("<html><body><h2>Goal Capsule</h2><h2>Implementation Units</h2><h3>U1. Do it</h3></body></html>")
        code, data = run_json("headings", "--plan", str(plain))
        self.assertEqual(code, 0)
        self.assertTrue(any(not section.get("explicit_id", True) for section in data["sections"]))

    def test_apply_anchor(self):
        edits = [{"section": "u1", "field": "Files", "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(self.plan), "--edits", json.dumps(edits))
        self.assertEqual(code, 0, data)
        text = self.plan.read_text()
        self.assertIn("src/new.py", text)
        self.assertIn('id="u1"', text)
        # Only the Files field is edited; the Approach occurrence is a separate claim.
        self.assertEqual(text.count("src/new.py"), 1)
        self.assertIn("<p><strong>Approach:</strong> Move <code>src/old.py</code>.</p>", text)

    def test_anchorless_html_refuses_named_section(self):
        plain = self.tmp / "plain.html"
        plain.write_text("<html><body><h1>Plan</h1><p>src/old.py</p></body></html>")
        edits = [{"section": "u1", "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(plain), "--edits", json.dumps(edits))
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "section_not_found")
        self.assertIn("src/old.py", plain.read_text())

    def test_split_locator_refuses(self):
        split = self.tmp / "split.html"
        split.write_text(HTML.replace("<code>src/old.py</code>", "src/<wbr>old.py"))
        edits = [{"section": "u1", "old": "src/old.py", "new": "src/new.py"}]
        code, data = run_json("apply", "--plan", str(split), "--edits", json.dumps(edits))
        self.assertNotEqual(code, 0)
        self.assertEqual(data["error"], "edit_not_unique")
        self.assertEqual(data["occurrences"], 0)


if __name__ == "__main__":
    unittest.main()
