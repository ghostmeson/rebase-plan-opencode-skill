#!/usr/bin/env python3
"""Deterministic helper for the rebase-plan skill.

Stdlib only. Every subcommand reads and writes JSON. It owns the mechanics that
must not be improvised: repo identity, base resolution, section maps, digests,
passport validation, fast-path evaluation, and atomic edits.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "ce-rebase-passport/v1"
REQUIRED_COVERAGE = ("locators", "write_set", "design", "git")
KNOWN_SECTIONS = {
    "Goal Capsule": "goal-capsule",
    "Product Contract": "product-contract",
    "Product Requirements": "product-requirements",
    "Planning Contract": "planning-contract",
    "Implementation Units": "implementation-units",
    "Verification Contract": "verification-contract",
    "Definition of Done": "definition-of-done",
    "Appendix": "appendix",
}
DEFAULT_DESIGN_WATCH = (
    "docs/architecture.md",
    "docs/architecture",
    "docs/adr",
    "docs/decisions",
    "CONCEPTS.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".compound-engineering",
)


class ToolError(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def git(repo: Path, *args: str, check: bool = True) -> str:
    cmd = ["git", "-C", str(repo), *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolError(f"git failed: {exc}") from exc
    if check and proc.returncode != 0:
        raise ToolError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc.stdout.strip()


def git_bytes(repo: Path, *args: str) -> bytes:
    cmd = ["git", "-C", str(repo), *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolError(f"git failed: {exc}") from exc
    if proc.returncode != 0:
        raise ToolError(proc.stderr.decode("utf-8", "replace").strip() or "git failed")
    return proc.stdout


def resolve_repo(start: Path) -> Path | None:
    try:
        out = git(start, "rev-parse", "--show-toplevel")
        return Path(out).resolve()
    except ToolError:
        return None


def repo_identity(repo: Path) -> dict:
    common = git(repo, "rev-parse", "--git-common-dir")
    common_path = Path(common)
    if not common_path.is_absolute():
        common_path = (repo / common_path).resolve()
    root = ""
    try:
        root = git(repo, "rev-list", "--max-parents=0", "HEAD").splitlines()[-1]
    except ToolError:
        root = ""
    raw = f"{common_path}\n{root}".encode("utf-8")
    return {
        "identity": sha256_bytes(raw),
        "common_dir": str(common_path),
        "root_commit": root,
        "toplevel": str(repo),
        "branch": git(repo, "branch", "--show-current", check=False),
        "head": git(repo, "rev-parse", "HEAD", check=False),
        "head_tree": git(repo, "rev-parse", "HEAD^{tree}", check=False),
    }


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def section_id(heading: str) -> str:
    clean = re.sub(r"^#+\s*", "", heading).strip()
    if clean in KNOWN_SECTIONS:
        return KNOWN_SECTIONS[clean]
    return slugify(clean)


def mask_markdown_fences(lines: list[str]) -> list[str]:
    masked = []
    fence = None
    for line in lines:
        stripped = line.strip()
        if fence is None and (stripped.startswith("```") or stripped.startswith("~~~")):
            fence = stripped[:3]
            masked.append("")
            continue
        if fence is not None:
            masked.append("")
            if stripped.startswith(fence):
                fence = None
            continue
        masked.append(line)
    return masked


def parse_markdown(text: str) -> list[dict]:
    lines = text.splitlines()
    masked = mask_markdown_fences(lines)
    raw_heads = []
    for idx, line in enumerate(masked):
        match = re.match(r"^(#{1,3})\s+(.*\S)\s*$", line)
        if match:
            raw_heads.append((idx, len(match.group(1)), match.group(2).strip()))
    sections = []
    for pos, (idx, level, heading) in enumerate(raw_heads):
        end = len(lines) - 1
        for next_idx, next_level, _ in raw_heads[pos + 1:]:
            if next_level <= level:
                end = next_idx - 1
                break
        body = "\n".join(lines[idx:end + 1])
        item = {
            "id": section_id(heading),
            "heading": heading,
            "level": level,
            "start_line": idx + 1,
            "end_line": end + 1,
            "digest": sha256_text(body),
            "format": "md",
        }
        unit = re.match(r"^U(\d+)\.\s", heading)
        if unit:
            item["unit"] = f"U{unit.group(1)}"
        sections.append(item)
    return sections


def mask_html_code(text: str) -> str:
    pattern = re.compile(r"<(pre|code)\b[^>]*>.*?</\1>", re.I | re.S)
    return pattern.sub(lambda m: " " * len(m.group(0)), text)


def strip_tags(value: str) -> str:
    return re.sub(r"<[^>]+>", "", value).strip()


def parse_html(text: str) -> list[dict]:
    masked = mask_html_code(text)
    headings = []
    pattern = re.compile(r"<h([1-3])\b([^>]*)>(.*?)</h\1>", re.I | re.S)
    for match in pattern.finditer(masked):
        level = int(match.group(1))
        attrs = match.group(2)
        id_match = re.search(r'\bid\s*=\s*["\']([^"\']+)["\']', attrs, re.I)
        heading = strip_tags(match.group(3))
        headings.append({
            "start": match.start(),
            "end": match.end(),
            "level": level,
            "heading": heading,
            "id": id_match.group(1) if id_match else section_id(heading),
        })
    sections = []
    for pos, head in enumerate(headings):
        end = len(text)
        for nxt in headings[pos + 1:]:
            if nxt["level"] <= head["level"]:
                end = nxt["start"]
                break
        body = text[head["start"]:end]
        item = {
            "id": head["id"],
            "heading": head["heading"],
            "level": head["level"],
            "start_offset": head["start"],
            "end_offset": end,
            "digest": sha256_text(body),
            "format": "html",
        }
        unit = re.match(r"^U(\d+)\.\s", head["heading"])
        if unit:
            item["unit"] = f"U{unit.group(1)}"
        sections.append(item)
    return sections


def parse_plan(path: Path, forced_format: str | None = None) -> dict:
    if not path.exists():
        raise ToolError(f"plan not found: {path}")
    raw = path.read_bytes()
    text = raw.decode("utf-8", "replace")
    fmt = (forced_format or path.suffix.lstrip(".") or "md").lower()
    if fmt not in ("md", "html"):
        fmt = "md"
    sections = parse_html(text) if fmt == "html" else parse_markdown(text)
    return {
        "path": str(path),
        "format": fmt,
        "digest": sha256_bytes(raw),
        "text": text,
        "sections": sections,
    }


def parse_name_status(output: str) -> list[dict]:
    changes = []
    for line in output.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0]
        if status.startswith("R") or status.startswith("C"):
            if len(parts) >= 3:
                changes.append({"status": status, "old": parts[1], "path": parts[2]})
            elif len(parts) == 2:
                changes.append({"status": status, "old": parts[1], "path": parts[1]})
        elif len(parts) >= 2:
            changes.append({"status": status, "path": parts[1]})
    return changes


def parse_dirty(output: str) -> list[dict]:
    items = []
    entries = output.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if not entry:
            continue
        status = entry[:2]
        path = entry[3:] if len(entry) > 3 else ""
        old = None
        if status.strip().startswith(("R", "C")) and i < len(entries):
            old = path
            path = entries[i]
            i += 1
        items.append({"status": status, "path": path, "old": old})
    return items


def changed_paths(repo: Path, base: str, head: str) -> list[dict]:
    out = git(repo, "diff", "--name-status", "-M", f"{base}..{head}")
    return parse_name_status(out)


def dirty_paths(repo: Path) -> list[dict]:
    out = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    return parse_dirty(out)


def design_changes(repo: Path, base: str, watch: list[str]) -> list[dict]:
    results = []
    for item in watch:
        if not item:
            continue
        out = git(repo, "diff", "--name-status", "-M", f"{base}..HEAD", "--", item, check=False)
        results.extend(parse_name_status(out))
        status = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", item, check=False)
        results.extend(parse_dirty(status))
    seen = set()
    unique = []
    for entry in results:
        key = (entry.get("status"), entry.get("path"), entry.get("old"))
        if key not in seen:
            seen.add(key)
            unique.append(entry)
    return unique


def base_record(repo: Path, plan_rel: str, plan_digest: str, anchors: list[str]) -> dict:
    head = git(repo, "rev-parse", "HEAD", check=False)
    if not head:
        return {"kind": "unknown", "quality": "survey", "ancestor": False, "diverged": False}
    commit = git(repo, "log", "-1", "--format=%H", "--", plan_rel, check=False)
    dirty = git(repo, "status", "--porcelain", "--", plan_rel, check=False)
    tracked_dirty = bool(dirty) and not dirty.startswith("??")
    candidate = ""
    kind = "unknown"
    if commit:
        try:
            blob = git_bytes(repo, "show", f"{commit}:{plan_rel}")
            if sha256_bytes(blob) == plan_digest:
                candidate = commit
                kind = "plan_commit_dirty" if tracked_dirty else "plan_commit"
        except ToolError:
            pass
    if not candidate and tracked_dirty:
        kind = "plan_commit_dirty"
        candidate = commit
    if not candidate:
        try:
            log = git(repo, "log", "--format=%H", "--max-count=50", "--", plan_rel, check=False)
            for item in log.splitlines():
                if not item:
                    continue
                if anchors and all(anchor_exists(repo, item, anchor) for anchor in anchors):
                    candidate = item
                    kind = "reconstructed"
                    break
                if not anchors:
                    candidate = item
                    kind = "reconstructed"
                    break
        except ToolError:
            pass
    if not candidate:
        kind = "assumed_head"
        candidate = head
    tree = git(repo, "rev-parse", f"{candidate}^{{tree}}", check=False)
    ancestor = False
    merge_base = ""
    try:
        git(repo, "merge-base", "--is-ancestor", candidate, "HEAD")
        ancestor = True
    except ToolError:
        ancestor = False
    try:
        merge_base = git(repo, "merge-base", candidate, "HEAD", check=False)
    except ToolError:
        merge_base = ""
    quality = {
        "plan_commit": "proven",
        "plan_commit_dirty": "proven",
        "reconstructed": "reconstructed",
        "assumed_head": "reconstructed",
        "unknown": "survey",
    }.get(kind, "survey")
    return {
        "commit": candidate,
        "tree": tree,
        "kind": kind,
        "quality": quality,
        "ancestor": ancestor,
        "diverged": bool(candidate and not ancestor),
        "merge_base": merge_base,
        "plan_dirty": bool(dirty),
    }


def anchor_exists(repo: Path, commit: str, anchor: str) -> bool:
    try:
        git(repo, "cat-file", "-e", f"{commit}:{anchor}")
        return True
    except ToolError:
        return False


def command_snapshot(args: argparse.Namespace) -> dict:
    start = Path(args.repo or os.getcwd()).resolve()
    plan = Path(args.plan).resolve()
    repo = resolve_repo(start)
    plan_info = parse_plan(plan)
    if repo is None:
        return {
            "ok": True,
            "repo": None,
            "plan": {"path": str(plan), "relative": None, "format": plan_info["format"], "digest": plan_info["digest"]},
            "base": {"kind": "unknown", "quality": "survey", "ancestor": False, "diverged": False},
            "changed": [],
            "dirty": [],
            "design_changes": [],
            "no_git": True,
        }
    try:
        plan_rel = str(plan.relative_to(repo))
    except ValueError:
        plan_rel = str(plan)
    anchors = args.anchor or []
    base = base_record(repo, plan_rel, plan_info["digest"], anchors)
    head = git(repo, "rev-parse", "HEAD", check=False)
    diff_base = base.get("merge_base") if base.get("diverged") else base.get("commit")
    changed = changed_paths(repo, diff_base, head) if diff_base and head else []
    dirty = dirty_paths(repo)
    watch = args.design_watch or list(DEFAULT_DESIGN_WATCH)
    design = design_changes(repo, diff_base, watch) if diff_base else []
    identity = repo_identity(repo)
    return {
        "ok": True,
        "repo": identity,
        "plan": {"path": str(plan), "relative": plan_rel, "format": plan_info["format"], "digest": plan_info["digest"]},
        "base": base,
        "changed": changed,
        "dirty": dirty,
        "design_changes": design,
        "no_git": False,
        "generated_at": utc_now(),
    }


def command_headings(args: argparse.Namespace) -> dict:
    plan = Path(args.plan).resolve()
    info = parse_plan(plan, args.format)
    return {"ok": True, "path": str(plan), "format": info["format"], "digest": info["digest"], "sections": info["sections"]}


PATH_SUFFIXES = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".rb", ".java",
    ".kt", ".kts", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".swift", ".php",
    ".sh", ".bash", ".zsh", ".fish", ".md", ".mdx", ".html", ".css", ".scss",
    ".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".sql", ".graphql", ".gql", ".proto", ".lock", ".txt", ".csv", ".tsv",
}
COMMAND_PREFIXES = (
    "python", "python3", "pytest", "npm", "pnpm", "yarn", "bun", "node", "npx",
    "make", "cargo", "go ", "go test", "uv ", "poetry", "ruby", "bundle", "rake",
    "git ", "rg ", "bash ", "sh ", "zsh ",
)


def looks_like_path(value: str) -> bool:
    if not value or " " in value or value.startswith("-"):
        return False
    if value.startswith("./") or value.startswith("../") or "/" in value:
        return True
    return Path(value).suffix.lower() in PATH_SUFFIXES


def looks_like_command(value: str) -> bool:
    if not value or value.startswith("-"):
        return False
    lowered = value.lower()
    return any(lowered.startswith(prefix) for prefix in COMMAND_PREFIXES)


def command_claims(args: argparse.Namespace) -> dict:
    plan = Path(args.plan).resolve()
    info = parse_plan(plan, args.format)
    text = info["text"]
    lines = text.splitlines()
    claims = []
    write_set = set()
    read_set = set()
    skip = {"Sources / Research", "Appendix"}
    for section in info["sections"]:
        heading = section.get("heading", "")
        if any(heading.startswith(prefix) for prefix in skip):
            continue
        if info["format"] == "html" or section.get("level") == 1:
            continue
        # Parent headings contain their children; only leaf sections own fields.
        if any(
            other is not section
            and other.get("start_line", 0) > section.get("start_line", 0)
            and other.get("start_line", 0) <= section.get("end_line", 0)
            for other in info["sections"]
        ):
            continue
        start = int(section["start_line"])
        end = int(section["end_line"])
        fields = []
        for idx in range(start - 1, end):
            match = re.match(r"^\s*\*\*([^*]+):\*\*\s*(.*)$", lines[idx])
            if match:
                fields.append((match.group(1).strip(), idx))
        for pos, (field, field_start) in enumerate(fields):
            field_end = fields[pos + 1][1] - 1 if pos + 1 < len(fields) else end - 1
            for idx in range(field_start, field_end + 1):
                for token in re.findall(r"`([^`]+)`", lines[idx]):
                    token = token.strip()
                    kind = None
                    if looks_like_path(token):
                        kind = "path"
                    elif looks_like_command(token):
                        kind = "command"
                    if not kind:
                        continue
                    key = (section["id"], kind, token)
                    if any((c["section"], c["kind"], c["value"]) == key for c in claims):
                        continue
                    claim = {
                        "id": f"{section['id']}:{kind}:{len(claims) + 1}",
                        "section": section["id"],
                        "field": field,
                        "field_span": [field_start + 1, field_end + 1],
                        "span": [idx + 1, idx + 1],
                        "kind": kind,
                        "value": token,
                        "status": "unverified",
                    }
                    claims.append(claim)
                    if kind == "path":
                        if field.lower() == "files":
                            write_set.add(token)
                        else:
                            read_set.add(token)
                    if len(claims) >= args.max_claims:
                        return {
                            "ok": True,
                            "path": str(plan),
                            "digest": info["digest"],
                            "claims": claims,
                            "read_set": sorted(read_set - write_set),
                            "write_set": sorted(write_set),
                            "truncated": True,
                            "max_claims": args.max_claims,
                        }
    return {
        "ok": True,
        "path": str(plan),
        "digest": info["digest"],
        "claims": claims,
        "read_set": sorted(read_set - write_set),
        "write_set": sorted(write_set),
        "truncated": False,
        "max_claims": args.max_claims,
    }


def validate_passport(data: dict) -> None:
    if data.get("schema") != SCHEMA:
        raise ToolError(f"unsupported passport schema: {data.get('schema')!r}")
    for key in ("plan", "repo", "base", "read_set", "write_set", "claims"):
        if key not in data:
            raise ToolError(f"passport missing {key}")


def command_passport_read(args: argparse.Namespace) -> dict:
    path = Path(args.path).resolve()
    if not path.exists():
        return {"ok": False, "error": "passport_missing", "path": str(path)}
    try:
        data = json.loads(path.read_text())
        validate_passport(data)
        return {"ok": True, "path": str(path), "passport": data}
    except (json.JSONDecodeError, ToolError) as exc:
        return {"ok": False, "error": "passport_invalid", "detail": str(exc), "path": str(path)}


def atomic_write(path: Path, data: bytes, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def command_passport_write(args: argparse.Namespace) -> dict:
    path = Path(args.path).resolve()
    try:
        data = json.loads(args.data)
        validate_passport(data)
    except (json.JSONDecodeError, ToolError) as exc:
        return {"ok": False, "error": "invalid_input", "detail": str(exc)}
    atomic_write(path, json.dumps(data, indent=2, sort_keys=True).encode("utf-8") + b"\n", 0o600)
    return {"ok": True, "path": str(path), "digest": sha256_file(path)}


def intersects(changed: list[dict], paths: set[str]) -> list[str]:
    found = []
    for entry in changed:
        for key in ("path", "old"):
            value = entry.get(key)
            if value and value in paths:
                found.append(value)
    return sorted(set(found))


def coverage_full(coverage: dict | None) -> bool:
    if not isinstance(coverage, dict):
        return False
    return all(coverage.get(key) in ("ok", "not_applicable") for key in REQUIRED_COVERAGE)


def command_fastpath(args: argparse.Namespace) -> dict:
    snapshot = json.loads(args.snapshot)
    passport = json.loads(args.passport)
    validate_passport(passport)
    plan_digest = snapshot.get("plan", {}).get("digest")
    plan = passport.get("plan", {})
    post_run = plan.get("post_run_digest")
    repo = snapshot.get("repo") or {}
    head = repo.get("head")
    base = snapshot.get("base") or {}
    last = passport.get("last_run") or {}
    reasons = []
    state = "targeted"
    if plan.get("digest") != plan_digest:
        if post_run == plan_digest and snapshot.get("base", {}).get("plan_dirty") and last.get("verified_head") == head:
            state = "current_uncommitted"
        else:
            reasons.append("plan_digest_mismatch")
    if state == "targeted":
        if base.get("kind") != "plan_commit":
            reasons.append("base_not_clean_plan_commit")
        if base.get("quality") != "proven":
            reasons.append("base_not_proven")
        if not base.get("ancestor"):
            reasons.append("base_not_ancestor")
        if base.get("diverged"):
            reasons.append("base_diverged")
        if not coverage_full(last.get("coverage")):
            reasons.append("coverage_not_full")
        read_write = set(passport.get("read_set") or []) | set(passport.get("write_set") or [])
        if intersects(snapshot.get("changed") or [], read_write):
            reasons.append("changed_paths_intersect")
        if intersects(snapshot.get("dirty") or [], read_write):
            reasons.append("dirty_paths_intersect")
        if snapshot.get("design_changes"):
            reasons.append("design_corpus_changed")
        claims = passport.get("claims") or []
        if any(claim.get("status") not in ("verified", "unchanged") for claim in claims):
            reasons.append("unverified_claims")
        if not reasons:
            state = "current"
    return {
        "ok": True,
        "state": state,
        "eligible": state in ("current", "current_uncommitted"),
        "reasons": sorted(set(reasons)),
        "plan_digest": plan_digest,
        "head": head,
    }


def find_section(sections: list[dict], section: str | None, heading: str | None) -> dict | None:
    if not section and not heading:
        return None
    for item in sections:
        if section and (item.get("id") == section or item.get("unit", "").lower() == section.lower()):
            return item
        if heading and item.get("heading", "").lower() == heading.lower():
            return item
    return None


def field_line_span(lines: list[str], section: dict, field: str | None) -> tuple[int, int]:
    start = int(section["start_line"])
    end = int(section["end_line"])
    if not field:
        return start, end
    label = re.compile(rf"^\s*\*\*{re.escape(field)}:\*\*|^\s*{re.escape(field)}:", re.I)
    field_start = None
    for idx in range(start - 1, end):
        if label.search(lines[idx]):
            field_start = idx
            break
    if field_start is None:
        return start, end
    field_end = end - 1
    for idx in range(field_start + 1, end):
        if re.match(r"^\s*\*\*[^*]+:\*\*", lines[idx]) or re.match(r"^#{1,3}\s", lines[idx]):
            field_end = idx - 1
            break
    return field_start + 1, field_end + 1


def html_field_span(text: str, section: dict, field: str) -> tuple[int, int]:
    start = int(section["start_offset"])
    end = int(section["end_offset"])
    body = text[start:end]
    patterns = (
        rf"<strong>\s*{re.escape(field)}\s*:?\s*</strong>",
        rf"<dt>\s*{re.escape(field)}\s*</dt>",
    )
    for pattern in patterns:
        match = re.search(pattern, body, re.I)
        if not match:
            continue
        value_start = match.end()
        rest = body[value_start:]
        next_match = re.search(r"<strong>\s*[^<]+:\s*</strong>|<dt>\s*[^<]+\s*</dt>", rest, re.I)
        value_end = value_start + next_match.start() if next_match else len(body)
        return start + value_start, start + value_end
    return start, end


def command_apply(args: argparse.Namespace) -> dict:
    plan = Path(args.plan).resolve()
    if not plan.exists():
        return {"ok": False, "error": "plan_missing", "path": str(plan)}
    old_raw = plan.read_bytes()
    old_digest = sha256_bytes(old_raw)
    if args.expect_digest and args.expect_digest != old_digest:
        return {"ok": False, "error": "plan_changed", "expected": args.expect_digest, "actual": old_digest}
    if args.expect_head:
        repo = resolve_repo(plan.parent)
        if repo is None:
            return {"ok": False, "error": "not_a_git_repo"}
        head = git(repo, "rev-parse", "HEAD", check=False)
        if head != args.expect_head:
            return {"ok": False, "error": "head_changed", "expected": args.expect_head, "actual": head}
    try:
        edits = json.loads(args.edits)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": "invalid_edits", "detail": str(exc)}
    if not isinstance(edits, list) or not edits:
        return {"ok": False, "error": "invalid_edits", "detail": "expected a non-empty JSON array"}
    info = parse_plan(plan, args.format)
    text = info["text"]
    lines = text.splitlines()
    html = info["format"] == "html"
    applied = []
    for edit in edits:
        old = edit.get("old")
        new = edit.get("new")
        if not isinstance(old, str) or not isinstance(new, str) or old == new:
            return {"ok": False, "error": "invalid_edit", "edit": edit}
        section = find_section(info["sections"], edit.get("section"), edit.get("heading"))
        if (edit.get("section") or edit.get("heading")) and section is None and not edit.get("span"):
            return {"ok": False, "error": "section_not_found", "edit": edit}
        if html:
            if section:
                if edit.get("field"):
                    start, end = html_field_span(text, section, str(edit["field"]))
                else:
                    start, end = int(section["start_offset"]), int(section["end_offset"])
            else:
                start, end = 0, len(text)
            chunk = text[start:end]
            if chunk.count(old) != 1:
                return {"ok": False, "error": "edit_not_unique", "edit": edit, "occurrences": chunk.count(old)}
            text = text[:start] + chunk.replace(old, new, 1) + text[end:]
        else:
            if edit.get("span") and isinstance(edit["span"], list) and len(edit["span"]) == 2:
                start, end = int(edit["span"][0]), int(edit["span"][1])
            elif section:
                start, end = field_line_span(lines, section, edit.get("field"))
            else:
                start, end = 1, len(lines)
            chunk = "\n".join(lines[start - 1:end])
            if chunk.count(old) != 1:
                return {"ok": False, "error": "edit_not_unique", "edit": edit, "occurrences": chunk.count(old)}
            replaced = chunk.replace(old, new, 1)
            lines = lines[:start - 1] + replaced.split("\n") + lines[end:]
        applied.append({"section": edit.get("section"), "field": edit.get("field"), "old": old, "new": new})
    new_text = text if html else "\n".join(lines)
    if not new_text.endswith("\n"):
        new_text += "\n"
    new_raw = new_text.encode("utf-8")
    if new_raw == old_raw:
        return {"ok": False, "error": "no_change"}
    mode = plan.stat().st_mode & 0o777
    atomic_write(plan, new_raw, mode)
    diff = list(difflib.unified_diff(
        old_raw.decode("utf-8", "replace").splitlines(),
        new_raw.decode("utf-8", "replace").splitlines(),
        fromfile="before",
        tofile="after",
        lineterm="",
    ))
    return {
        "ok": True,
        "plan": str(plan),
        "old_digest": old_digest,
        "new_digest": sha256_bytes(new_raw),
        "applied": applied,
        "diff": diff[:200],
    }


REQUIRED_SECTIONS = (
    "goal-capsule",
    "product-contract",
    "implementation-units",
    "verification-contract",
    "definition-of-done",
)


def section_field_text(info: dict, section: dict, field: str) -> str:
    if info["format"] == "html":
        body = info["text"][int(section["start_offset"]):int(section["end_offset"])]
        pattern = re.compile(
            rf"<dt>\s*{re.escape(field)}\s*</dt>\s*<dd>(.*?)</dd>",
            re.I | re.S,
        )
        match = pattern.search(body)
        return strip_tags(match.group(1)) if match else ""
    lines = info["text"].splitlines()
    start, end = field_line_span(lines, section, field)
    return "\n".join(lines[start - 1:end])


def dependency_cycle(graph: dict[str, list[str]]) -> list[str]:
    visiting = set()
    visited = set()
    stack = []

    def visit(node: str) -> list[str]:
        if node in visiting:
            index = stack.index(node) if node in stack else 0
            return stack[index:] + [node]
        if node in visited:
            return []
        visiting.add(node)
        stack.append(node)
        for dep in graph.get(node, []):
            cycle = visit(dep)
            if cycle:
                return cycle
        stack.pop()
        visiting.remove(node)
        visited.add(node)
        return []

    for node in graph:
        cycle = visit(node)
        if cycle:
            return cycle
    return []


def command_gate(args: argparse.Namespace) -> dict:
    plan = Path(args.plan).resolve()
    info = parse_plan(plan, args.format)
    passport = json.loads(args.passport)
    validate_passport(passport)
    blockers = []
    ids = {section["id"] for section in info["sections"]}
    missing = [section for section in REQUIRED_SECTIONS if section not in ids]
    if missing:
        blockers.append({"kind": "missing_sections", "sections": missing})
    text = info["text"]
    if re.search(r"Resolve Before Planning", text, re.I):
        blockers.append({"kind": "launch_blocking_question"})
    units = {}
    for section in info["sections"]:
        unit = section.get("unit")
        if not unit:
            continue
        deps_text = section_field_text(info, section, "Dependencies")
        deps = sorted(set(re.findall(r"\bU(\d+)\b", deps_text)))
        units[unit] = [f"U{dep}" for dep in deps]
    graph = {unit: [dep for dep in deps if dep in units] for unit, deps in units.items()}
    cycle = dependency_cycle(graph)
    if cycle:
        blockers.append({"kind": "dependency_cycle", "cycle": cycle})
    missing_deps = sorted({dep for deps in units.values() for dep in deps if dep not in units})
    if missing_deps:
        blockers.append({"kind": "missing_dependencies", "units": missing_deps})
    plan_digest = info["digest"]
    plan_record = passport.get("plan") or {}
    if plan_digest not in (plan_record.get("digest"), plan_record.get("post_run_digest")):
        blockers.append({"kind": "plan_digest_mismatch"})
    base = passport.get("base") or {}
    if base.get("quality") != "proven":
        blockers.append({"kind": "base_not_proven", "quality": base.get("quality")})
    last = passport.get("last_run") or {}
    if not coverage_full(last.get("coverage")):
        blockers.append({"kind": "coverage_not_full"})
    claims = passport.get("claims") or []
    if any(claim.get("status") not in ("verified", "unchanged") for claim in claims):
        blockers.append({"kind": "unverified_claims"})
    return {
        "ok": True,
        "eligible": not blockers,
        "plan": str(plan),
        "units": units,
        "blockers": blockers,
    }


def command_validate(args: argparse.Namespace) -> dict:
    plan = Path(args.plan).resolve()
    try:
        info = parse_plan(plan, args.format)
    except ToolError as exc:
        return {"ok": False, "error": "parse_failed", "detail": str(exc)}
    issues = []
    text = info["text"]
    if info["format"] == "md":
        if text.startswith("---"):
            if text.count("---", 0, 500) < 2:
                issues.append("unbalanced_frontmatter")
        if text.count("```") % 2:
            issues.append("unclosed_fence")
    if not info["sections"]:
        issues.append("no_sections")
    return {"ok": True, "path": str(plan), "issues": issues, "section_count": len(info["sections"])}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rebase_state.py")
    sub = parser.add_subparsers(dest="command", required=True)

    snap = sub.add_parser("snapshot")
    snap.add_argument("--plan", required=True)
    snap.add_argument("--repo")
    snap.add_argument("--anchor", action="append", default=[])
    snap.add_argument("--design-watch", action="append", default=[])
    snap.set_defaults(func=command_snapshot)

    heads = sub.add_parser("headings")
    heads.add_argument("--plan", required=True)
    heads.add_argument("--format", choices=["md", "html"])
    heads.set_defaults(func=command_headings)

    claims = sub.add_parser("claims")
    claims.add_argument("--plan", required=True)
    claims.add_argument("--format", choices=["md", "html"])
    claims.add_argument("--max-claims", type=int, default=60)
    claims.set_defaults(func=command_claims)

    pr = sub.add_parser("passport-read")
    pr.add_argument("--path", required=True)
    pr.set_defaults(func=command_passport_read)

    pw = sub.add_parser("passport-write")
    pw.add_argument("--path", required=True)
    pw.add_argument("--data", required=True)
    pw.set_defaults(func=command_passport_write)

    fp = sub.add_parser("fastpath")
    fp.add_argument("--snapshot", required=True)
    fp.add_argument("--passport", required=True)
    fp.set_defaults(func=command_fastpath)

    ap = sub.add_parser("apply")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--edits", required=True)
    ap.add_argument("--expect-digest")
    ap.add_argument("--expect-head")
    ap.add_argument("--format", choices=["md", "html"])
    ap.set_defaults(func=command_apply)

    va = sub.add_parser("validate")
    va.add_argument("--plan", required=True)
    va.add_argument("--format", choices=["md", "html"])
    va.set_defaults(func=command_validate)

    ga = sub.add_parser("gate")
    ga.add_argument("--plan", required=True)
    ga.add_argument("--passport", required=True)
    ga.add_argument("--format", choices=["md", "html"])
    ga.set_defaults(func=command_gate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = args.func(args)
    except ToolError as exc:
        result = {"ok": False, "error": "tool_error", "detail": str(exc)}
    except Exception as exc:  # keep the CLI JSON-only
        result = {"ok": False, "error": "unexpected_error", "detail": str(exc)}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok", False) else 1


if __name__ == "__main__":
    sys.exit(main())
