import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
PROBER = SKILL_DIR / "scripts" / "probe_runner.py"


def run_json(*args):
    proc = subprocess.run(
        [sys.executable, str(PROBER), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode, json.loads(proc.stdout)


class ProbeRunnerFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test User")
        self.git("config", "user.email", "test@example.com")
        (self.tmp / "src").mkdir()
        (self.tmp / "src" / "example.py").write_text("def hello(name):\n    return name\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=str(self.tmp), check=True, capture_output=True, text=True)

    def test_list_ops(self):
        code, data = run_json("--list")
        self.assertEqual(code, 0)
        self.assertIn("path_exists", data["ops"])

    def test_path_probe(self):
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({"op": "path_exists", "value": "src/example.py"}))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "pass")

    def test_ambiguous_signature(self):
        (self.tmp / "src" / "example.py").write_text("def hello(a):\n    pass\ndef hello(b):\n    pass\n")
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({
            "op": "signature_matches", "value": {"path": "src/example.py", "name": "hello", "pattern": r"def hello"}
        }))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "unknown")

    def test_nested_yaml_unknown(self):
        (self.tmp / "config.yaml").write_text("a:\n  b: 1\n")
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({
            "op": "config_key_present", "value": {"file": "config.yaml", "key": "a.b"}
        }))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "unknown")

    def test_python_target(self):
        (self.tmp / "pyproject.toml").write_text("[project.scripts]\nhello = \"pkg:main\"\n# other = \"comment\"\n")
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({
            "op": "command_target_exists", "value": {"tool": "python", "target": "hello"}
        }))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "pass")
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({
            "op": "command_target_exists", "value": {"tool": "python", "target": "other"}
        }))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "fail")

    def test_make_target(self):
        (self.tmp / "Makefile").write_text("test:\n\tpytest\n")
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({
            "op": "command_target_exists", "value": {"tool": "make", "target": "test"}
        }))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "pass")

    def test_symlink_escape(self):
        outside = self.tmp.parent / "outside-probe.py"
        outside.write_text("secret\n")
        (self.tmp / "src" / "link.py").symlink_to(outside)
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({"op": "path_exists", "value": "src/link.py"}))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "unknown")
        outside.unlink()

    def test_invalid_regex(self):
        (self.tmp / "src" / "example.py").write_text("def hello(a):\n    pass\n")
        code, data = run_json("--repo", str(self.tmp), "--probe", json.dumps({
            "op": "signature_matches", "value": {"path": "src/example.py", "name": "hello", "pattern": "["}
        }))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "unknown")

    def test_file_input(self):
        probe_file = self.tmp / "probes.json"
        probe_file.write_text(json.dumps([{"op": "path_exists", "value": "src/example.py"}]))
        code, data = run_json("--repo", str(self.tmp), "--file", str(probe_file))
        self.assertEqual(code, 0)
        self.assertEqual(data["results"][0]["status"], "pass")


if __name__ == "__main__":
    unittest.main()
