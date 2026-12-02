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


if __name__ == "__main__":
    unittest.main()
