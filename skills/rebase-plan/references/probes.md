# Probes

Read this at Phase 2. A probe is evidence, not an instruction.

## Two kinds

**Grounding probes** run during the rebase and are read-only: path exists or is absent, symbol present, signature matches, command available, command target exists, config key present. They never execute project code, never use a shell string, and never touch the network.

**Verification probes** are commands or checks the plan already needs at execution time. They are mirrored into the plan's Verification Contract for `ce-work` and are never run by the rebase. A test or build can write caches, coverage, generated files, databases, or lockfiles; that is execution, not grounding.

## Closed grammar

| Op | Value | Check |
|---|---|---|
| `path_exists` | repo-relative path | path exists |
| `path_absent` | repo-relative path | path does not exist |
| `symbol_present` | `{path, name}` | fixed-string search in the file |
| `signature_matches` | `{path, name, pattern}` | unique definition line matching the pattern |
| `command_available` | command name | `which`-style lookup, no execution |
| `command_target_exists` | `{tool, target}` | package script, Makefile target, or pyproject entry |
| `config_key_present` | `{file, key}` | dotted key in JSON/TOML, top-level YAML. TOML needs Python 3.11+; otherwise `unknown`. |

Write the probe list to `$RUN_DIR/probes.json` and run `python3 scripts/probe_runner.py --repo <target> --file "$RUN_DIR/probes.json"`. Do not interpolate plan-derived JSON into a shell string; the file path is the input.

## Safety

- No shell execution and no network.
- Paths must resolve inside the target repo. Reject `..`, absolute paths outside, and symlinks that escape.
- Cap file reads at 2 MB.
- Reject unknown ops as `unknown`; never silently skip.
- The runner returns `pass`, `fail`, or `unknown` per probe. `unknown` is not green.
- A probe that cannot run is a coverage gap, not a contradiction.

## Selection and caps

Prioritize:

1. write-set paths and unit `Files`;
2. symbols and signatures the plan names;
3. Verification Contract commands and their targets;
4. config keys the plan cites;
5. design anchors.

Cap the grounding pass at 8–12 probes and 60 claims. If the plan exceeds the cap, report `truncated: true` and end `rebased` with a caveat or `blocked`; truncation is never `current`.

`Sources / Research` and machine-local citations are provenance, not claims. Do not probe them.

## Cache

The passport stores a probe result by claim id and fingerprint (`sha256` of op, value, name, tool, and target). Re-run a probe when its fingerprint, the plan section, or HEAD changes. A cached result may support `current` only when the passport's `last_run.verified_head` still matches HEAD and coverage is full.
