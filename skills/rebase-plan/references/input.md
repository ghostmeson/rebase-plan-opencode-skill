# Intake and Identity

Read this at Phase 0. It decides the target repo, the plan's identity, the artifact location, and the base.

## Target repo

The target is the main build session's checkout, not the plan file's checkout. Resolve it in this order:

1. An explicit `--repo <path>` on the invocation.
2. The session cwd, when `git rev-parse --show-toplevel` succeeds.
3. Ask. Do not silently use the plan's location.

The target must be the session checkout or contain it. If `--repo` points at an arbitrary external checkout, end `blocked` and ask the user to run from that checkout; the read-only evidence agent's permissions are scoped to the session tree.

If the plan path is outside the target repo, treat it as content: read its bytes, materialize a copy inside the target, and analyze that copy. A plan from another worktree is common; the main thread's repo is authoritative.

## Input forms

- **Path.** Use it when it is readable. Resolve it to an absolute path, then to a target-relative path when it is inside the target.
- **Paste.** Capture the bytes with SHA-256. Classify the format from a fence or the content. Treat it as truncated when frontmatter delimiters are unbalanced, a fenced block is unclosed, or the final section is incomplete; refuse it rather than materializing a partial plan.
- **No argument.** Ask for a path, or offer the newest candidate under `<target>/plans/` with its title, date, and digest. Multiple plausible candidates are listed; never guess.

Materialize a pasted or foreign plan at `<target>/plans/<YYYY-MM-DD-HHMM>-<type>-<topic>-plan.<md|html>` or a user-named path. Use exclusive creation. On collision, append the smallest numeric suffix before the extension. Replacing an existing user-named path requires explicit consent and a backup in the run scratch.

## Classification

Classify by content, not by filename:

- **Implementation-ready unified plan.** `artifact_contract: ce-unified-plan/v1` with a Product Contract, Planning Contract, Implementation Units, Verification Contract, and Definition of Done. Continue.
- **Requirements-only unified plan.** Product Contract without implementation planning. Fact-check the Product Contract's repo-facing claims; do not add a Verification Contract or implementation sections. End `needs_enrichment` and print `/ce-plan "<absolute path>"`.
- **Unsupported.** Unreadable, not a plan, or no stable section structure. End `blocked` with the reason and a recovery path.

The section map is the wayfinding contract: `## Goal Capsule`, `## Product Contract`, `## Planning Contract`, `## Implementation Units` with `### U<N>.` units, `## Verification Contract`, `## Definition of Done`. Do not read the whole body when the map is enough.

## Passport location

Use `<target>/.context/compound-engineering/rebase/<plan-stem>.json`.

Before writing, check `git check-ignore -q .context/compound-engineering/rebase/`. If the path is not ignored, write the passport to the run scratch instead and report that the cache is not persistent. Do not edit `.gitignore` silently.

The passport is machine-local. Never add it to the plan, a commit, or the plan's Verification Contract. The plan's Verification Contract carries only command-expressible verification probes.

## Repo identity

The repo identity is SHA-256 over:

- the canonical git common directory (`git rev-parse --git-common-dir`), and
- the root commit (`git rev-list --max-parents=0 HEAD`), or an empty string when the repo has no commits.

This keeps one identity across worktrees of the same repository and distinguishes clones. The passport key is `(repo identity, repo-relative plan path)`. A unique content digest is a fallback lookup when a plan moved within the repo.

## Base ladder

`rebase_state.py snapshot` resolves the base:

1. `plan_commit` — a commit whose `git show <commit>:<plan>` blob hashes to the current plan.
2. `plan_commit_dirty` — the same, with a tracked plan that has uncommitted changes.
3. `reconstructed` — a bounded search over commits touching the plan path whose tree contains the plan's anchored paths. Cap the candidate set; never search the whole history.
4. `assumed_head` — an untracked plan in a repo with a HEAD.
5. `unknown` — no usable base.

Record `ancestor`, `merge_base`, and `diverged`. A base that is not an ancestor or is marked `diverged_base` never enables `current`. A clean `plan_commit` reports `proven`; a plan-dirty `plan_commit` reports `proven` with a plan-dirty flag; reconstructed and assumed bases report `reconstructed`; unknown and no-git report `survey`.

## No-git workspace

If `git rev-parse --show-toplevel` fails, run a read-only current-state survey. Store the passport in the run scratch. Never report `current` or `rebased` as if a base were proven; report `survey` coverage and the missing base.

## Requirements-only route

A Product Contract without units is an enrichment input, not a rebase target. Fact-check its references and design anchors, report the findings, and end `needs_enrichment`. Do not create implementation sections, a write set, or a Verification Contract.
