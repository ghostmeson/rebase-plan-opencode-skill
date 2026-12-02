#!/usr/bin/env python3
"""Typed, read-only probe runner for the rebase-plan skill.

The runner executes a closed vocabulary. It never uses a shell, never touches the
network, and refuses paths outside the repository root. Results are JSON so the
orchestrator can record them in the passport.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import sys
from pathlib import Path

OPS = (
    "path_exists",
    "path_absent",
    "symbol_present",
    "signature_matches",
    "command_available",
    "command_target_exists",
    "config_key_present",
)
MAX_FILE_BYTES = 2_000_000
DEFAULT_TIMEOUT_MS = 10_000


def sha256_text(value: str) -> str:
    import hashlib
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def inside_repo(path: Path, repo: Path) -> bool:
    try:
        resolved = path.resolve()
        repo_resolved = repo.resolve()
        return resolved == repo_resolved or repo_resolved in resolved.parents
    except OSError:
        return False


def safe_path(value: str, repo: Path) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = repo / path
    if not inside_repo(path, repo):
        raise ValueError("path outside repository")
    if path.is_symlink() and not inside_repo(path.resolve(), repo):
        raise ValueError("symlink escapes repository")
    return path


def read_text_limited(path: Path) -> str:
    if not path.is_file():
        raise ValueError("not a file")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("file too large")
    return path.read_text(encoding="utf-8", errors="replace")


def safe_regex_search(pattern: str, line: str, timeout_ms: int) -> re.Match | None:
    if len(pattern) > 200:
        raise ValueError("pattern too long")
    if not hasattr(signal, "SIGALRM"):
        return re.search(pattern, line)

    def handle_timeout(signum, frame):
        raise TimeoutError("regex timeout")

    previous = signal.signal(signal.SIGALRM, handle_timeout)
    signal.setitimer(signal.ITIMER_REAL, max(0.001, timeout_ms / 1000.0))
    try:
        return re.search(pattern, line)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def probe_path_exists(probe: dict, repo: Path) -> dict:
    path = safe_path(str(probe["value"]), repo)
    return {"status": "pass" if path.exists() else "fail", "path": str(path)}


def probe_path_absent(probe: dict, repo: Path) -> dict:
    path = safe_path(str(probe["value"]), repo)
    return {"status": "pass" if not path.exists() else "fail", "path": str(path)}


def probe_symbol_present(probe: dict, repo: Path) -> dict:
    value = probe["value"]
    if isinstance(value, dict):
        rel = value.get("path")
        name = value.get("name")
    else:
        rel, name = value, probe.get("name")
    if not rel or not name:
        raise ValueError("symbol_present needs path and name")
    path = safe_path(str(rel), repo)
    text = read_text_limited(path)
    matches = [i + 1 for i, line in enumerate(text.splitlines()) if name in line]
    return {"status": "pass" if matches else "fail", "path": str(path), "lines": matches[:20]}


def probe_signature_matches(probe: dict, repo: Path) -> dict:
    value = probe["value"]
    rel = value.get("path") if isinstance(value, dict) else None
    name = value.get("name") if isinstance(value, dict) else probe.get("name")
    pattern = value.get("pattern") if isinstance(value, dict) else probe.get("pattern")
    if not rel or not name or not pattern:
        raise ValueError("signature_matches needs path, name, and pattern")
    path = safe_path(str(rel), repo)
    text = read_text_limited(path)
    candidates = [line for line in text.splitlines() if name in line]
    if not candidates:
        return {"status": "fail", "path": str(path), "detail": "symbol not found"}
    timeout_ms = int(probe.get("timeout_ms", DEFAULT_TIMEOUT_MS))
    hits = [line for line in candidates if safe_regex_search(pattern, line, timeout_ms)]
    if len(hits) == 1:
        return {"status": "pass", "path": str(path), "line": hits[0].strip()}
    if len(hits) > 1:
        return {"status": "unknown", "path": str(path), "detail": "ambiguous signature", "count": len(hits)}
    return {"status": "fail", "path": str(path), "detail": "signature mismatch"}


def probe_command_available(probe: dict, repo: Path) -> dict:
    name = str(probe["value"])
    found = shutil.which(name)
    return {"status": "pass" if found else "fail", "command": name, "path": found}


def probe_command_target_exists(probe: dict, repo: Path) -> dict:
    value = probe["value"]
    tool = value.get("tool") if isinstance(value, dict) else probe.get("tool")
    target = value.get("target") if isinstance(value, dict) else probe.get("target")
    if not tool or not target:
        raise ValueError("command_target_exists needs tool and target")
    if tool == "npm":
        package = safe_path("package.json", repo)
        if not package.exists():
            return {"status": "fail", "detail": "package.json missing"}
        data = json.loads(read_text_limited(package))
        scripts = data.get("scripts") or {}
        return {"status": "pass" if target in scripts else "fail", "target": target}
    if tool == "make":
        makefile = safe_path("Makefile", repo)
        if not makefile.exists():
            return {"status": "fail", "detail": "Makefile missing"}
        text = read_text_limited(makefile)
        pattern = rf"^{re.escape(target)}\s*:"
        return {"status": "pass" if re.search(pattern, text, re.M) else "fail", "target": target}
    if tool == "python":
        pyproject = safe_path("pyproject.toml", repo)
        if not pyproject.exists():
            return {"status": "fail", "detail": "pyproject.toml missing"}
        try:
            import tomllib
            data = tomllib.loads(read_text_limited(pyproject))
        except ImportError:
            return {"status": "unknown", "detail": "tomllib unavailable; Python 3.11+ required"}
        scripts = {}
        scripts.update(data.get("project", {}).get("scripts", {}))
        scripts.update(data.get("project", {}).get("gui-scripts", {}))
        scripts.update(data.get("tool", {}).get("poetry", {}).get("scripts", {}))
        entry_points = data.get("project", {}).get("entry-points", {})
        return {"status": "pass" if target in scripts or target in entry_points else "fail", "target": target}
    return {"status": "unknown", "detail": f"unsupported tool: {tool}"}


def probe_config_key_present(probe: dict, repo: Path) -> dict:
    value = probe["value"]
    rel = value.get("file") if isinstance(value, dict) else probe.get("file")
    key = value.get("key") if isinstance(value, dict) else probe.get("key")
    if not rel or not key:
        raise ValueError("config_key_present needs file and key")
    path = safe_path(str(rel), repo)
    if not path.exists():
        return {"status": "fail", "path": str(path), "detail": "file missing"}
    suffix = path.suffix.lower()
    try:
        if suffix == ".json":
            data = json.loads(read_text_limited(path))
            current = data
            for part in str(key).split("."):
                if not isinstance(current, dict) or part not in current:
                    return {"status": "fail", "path": str(path), "key": key}
                current = current[part]
            return {"status": "pass", "path": str(path), "key": key}
        if suffix == ".toml":
            try:
                import tomllib
                data = tomllib.loads(read_text_limited(path))
            except ImportError:
                return {"status": "unknown", "path": str(path), "detail": "tomllib unavailable; Python 3.11+ required"}
            current = data
            for part in str(key).split("."):
                if not isinstance(current, dict) or part not in current:
                    return {"status": "fail", "path": str(path), "key": key}
                current = current[part]
            return {"status": "pass", "path": str(path), "key": key}
        if suffix in (".yaml", ".yml"):
            if "." in str(key):
                return {"status": "unknown", "path": str(path), "key": key, "detail": "nested YAML not supported"}
            pattern = rf"^{re.escape(str(key))}\s*:"
            text = read_text_limited(path)
            return {"status": "pass" if re.search(pattern, text, re.M) else "fail", "path": str(path), "key": key}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"status": "unknown", "path": str(path), "detail": str(exc)}
    return {"status": "unknown", "path": str(path), "detail": "unsupported config format"}


HANDLERS = {
    "path_exists": probe_path_exists,
    "path_absent": probe_path_absent,
    "symbol_present": probe_symbol_present,
    "signature_matches": probe_signature_matches,
    "command_available": probe_command_available,
    "command_target_exists": probe_command_target_exists,
    "config_key_present": probe_config_key_present,
}


def normalize_probe(probe: dict) -> dict:
    item = dict(probe)
    item.setdefault("id", f"probe:{sha256_text(json.dumps(probe, sort_keys=True))[:12]}")
    item.setdefault("timeout_ms", DEFAULT_TIMEOUT_MS)
    return item


def run_probe(probe: dict, repo: Path) -> dict:
    probe = normalize_probe(probe)
    op = probe.get("op")
    result = {
        "id": probe["id"],
        "op": op,
        "fingerprint": sha256_text(json.dumps({k: probe.get(k) for k in ("op", "value", "name", "tool", "target")}, sort_keys=True)),
    }
    if op not in HANDLERS:
        result.update({"status": "unknown", "detail": f"unknown op: {op}"})
        return result
    try:
        outcome = HANDLERS[op](probe, repo)
        result.update(outcome)
    except (ValueError, OSError, ImportError, re.error, TimeoutError, KeyError, TypeError, AttributeError) as exc:
        result.update({"status": "unknown", "detail": str(exc)})
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="probe_runner.py")
    parser.add_argument("--repo", default=os.getcwd())
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--probe")
    parser.add_argument("--file")
    args = parser.parse_args(argv)
    if args.list:
        print(json.dumps({"ok": True, "ops": list(OPS)}, indent=2))
        return 0
    repo = Path(args.repo).resolve()
    probes = []
    if args.probe:
        probes = [json.loads(args.probe)]
    elif args.file:
        data = json.loads(Path(args.file).read_text())
        probes = data if isinstance(data, list) else data.get("probes", [])
    else:
        print(json.dumps({"ok": False, "error": "no_probes"}))
        return 1
    results = [run_probe(probe, repo) for probe in probes]
    print(json.dumps({"ok": True, "repo": str(repo), "results": results}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
