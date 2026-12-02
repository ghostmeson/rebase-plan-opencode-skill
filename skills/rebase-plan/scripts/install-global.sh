#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="$(cd "$SCRIPT_DIR/.." && pwd)"
PROJECT_ROOT="$(cd "$SKILL_SRC/../.." && pwd)"

if [ -z "${HOME:-}" ]; then
  echo "HOME is not set" >&2
  exit 1
fi

DEST_ROOT="${HOME}/.config/opencode"
DEST_SKILL="${DEST_ROOT}/skills/rebase-plan"
DEST_AGENT="${DEST_ROOT}/agents/rebase-evidence.md"
DEST_COMMAND="${DEST_ROOT}/commands/rebase-plan.md"
MANIFEST="${DEST_ROOT}/.rebase-plan-manifest.tsv"
SOURCE_AGENT="${PROJECT_ROOT}/agents/rebase-evidence.md"
SOURCE_COMMAND="${PROJECT_ROOT}/commands/rebase-plan.md"

hash_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

manifest_hash() {
  local path="$1"
  [ -f "$MANIFEST" ] || return 1
  awk -F '\t' -v p="$path" '$1 == p {print $2; found=1} END {exit found ? 0 : 1}' "$MANIFEST"
}

owned_file() {
  local path="$1"
  local recorded
  recorded="$(manifest_hash "$path")" || return 1
  [ -f "$path" ] || return 1
  [ "$recorded" = "$(hash_file "$path")" ]
}

dest_skill_owned() {
  [ -d "$DEST_SKILL" ] || return 0
  while IFS= read -r -d '' file; do
    if ! owned_file "$file"; then
      return 1
    fi
  done < <(find "$DEST_SKILL" -type f -print0)
  return 0
}

source_check() {
  local missing=0
  for path in "$SKILL_SRC/SKILL.md" "$SOURCE_AGENT" "$SOURCE_COMMAND"; do
    if [ ! -f "$path" ]; then
      echo "missing source: $path" >&2
      missing=1
    fi
  done
  return "$missing"
}

shadow_warning() {
  local local_skill="${PWD}/.opencode/skills/rebase-plan"
  if [ -d "$local_skill" ]; then
    echo "warning: ${local_skill} shadows the global skill for this project" >&2
  fi
}

status() {
  source_check
  local missing=0 conflict=0
  if [ -d "$DEST_SKILL" ]; then
    if dest_skill_owned; then
      echo "installed: $DEST_SKILL"
    else
      echo "conflict: $DEST_SKILL (unmanaged or modified)"
      conflict=1
    fi
  else
    echo "missing: $DEST_SKILL"
    missing=1
  fi
  for pair in "$DEST_AGENT:$SOURCE_AGENT" "$DEST_COMMAND:$SOURCE_COMMAND"; do
    dest="${pair%%:*}"; src="${pair##*:}"
    if [ -f "$dest" ]; then
      if owned_file "$dest"; then
        echo "installed: $dest"
      else
        echo "conflict: $dest (unmanaged or modified)"
        conflict=1
      fi
    else
      echo "missing: $dest"
      missing=1
    fi
  done
  shadow_warning
  if [ "$conflict" -ne 0 ]; then
    return 2
  fi
  if [ "$missing" -ne 0 ]; then
    return 1
  fi
  return 0
}

install() {
  source_check
  shadow_warning
  src_real="$(cd "$SKILL_SRC" && pwd -P)"
  if [ -d "$DEST_SKILL" ]; then
    dest_real="$(cd "$DEST_SKILL" && pwd -P)"
    case "$src_real/" in
      "$dest_real/"*)
        echo "refusing to install from the installed copy: $src_real" >&2
        return 1
        ;;
    esac
  fi
  if [ -d "$DEST_SKILL" ] && ! dest_skill_owned; then
    echo "refusing to overwrite unmanaged skill: $DEST_SKILL" >&2
    return 1
  fi
  for pair in "$DEST_AGENT:$SOURCE_AGENT" "$DEST_COMMAND:$SOURCE_COMMAND"; do
    dest="${pair%%:*}"; src="${pair##*:}"
    if [ -f "$dest" ] && ! owned_file "$dest"; then
      echo "refusing to overwrite unmanaged file: $dest" >&2
      return 1
    fi
  done
  mkdir -p "$DEST_ROOT/skills" "$DEST_ROOT/agents" "$DEST_ROOT/commands"
  STAGE="${DEST_SKILL}.new.$$"
  rm -rf "$STAGE"
  cp -R "$SKILL_SRC" "$STAGE"
  find "$STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
  rm -rf "$DEST_SKILL"
  mv "$STAGE" "$DEST_SKILL"
  cp "$SOURCE_AGENT" "$DEST_AGENT"
  cp "$SOURCE_COMMAND" "$DEST_COMMAND"
  : > "$MANIFEST"
  while IFS= read -r -d '' file; do
    printf '%s\t%s\n' "$file" "$(hash_file "$file")" >> "$MANIFEST"
  done < <(find "$DEST_SKILL" -type f -print0)
  printf '%s\t%s\n' "$DEST_AGENT" "$(hash_file "$DEST_AGENT")" >> "$MANIFEST"
  printf '%s\t%s\n' "$DEST_COMMAND" "$(hash_file "$DEST_COMMAND")" >> "$MANIFEST"
  echo "installed: $DEST_SKILL"
  echo "installed: $DEST_AGENT"
  echo "installed: $DEST_COMMAND"
  echo "manifest: $MANIFEST"
}

uninstall() {
  if [ ! -f "$MANIFEST" ]; then
    echo "not installed: no manifest at $MANIFEST"
    return 0
  fi
  local conflict=0
  while IFS=$'\t' read -r path expected; do
    [ -n "$path" ] || continue
    if [ ! -e "$path" ]; then
      continue
    fi
    actual="$(hash_file "$path")"
    if [ "$actual" != "$expected" ]; then
      echo "refusing to remove modified file: $path" >&2
      conflict=1
      continue
    fi
    rm -f "$path"
  done < "$MANIFEST"
  if [ "$conflict" -ne 0 ]; then
    return 1
  fi
  rmdir "$DEST_ROOT/skills/rebase-plan" 2>/dev/null || true
  rm -f "$MANIFEST"
  echo "uninstalled"
}

case "${1:-}" in
  --check)
    status
    ;;
  --install)
    install
    ;;
  --uninstall)
    uninstall
    ;;
  *)
    echo "usage: $0 --check | --install | --uninstall" >&2
    exit 2
    ;;
esac
