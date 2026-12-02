# Passport and Fast Path

Read this at Phase 0 and Phase 1. The passport is a cache, never authority.

## Schema

`schema: "ce-rebase-passport/v1"` JSON, stored under `<target>/.context/compound-engineering/rebase/<plan-stem>.json`. A compact shape:

```json
{
  "schema": "ce-rebase-passport/v1",
  "plan": {
    "path": "docs/plans/example-plan.md",
    "digest": "<sha256>",
    "post_run_digest": "<sha256>",
    "format": "md",
    "truncated": false,
    "sections": [{"id": "u3", "digest": "<sha256>"}]
  },
  "repo": {"identity": "<sha256>", "head": "<commit>", "head_tree": "<tree>"},
  "base": {
    "commit": "<commit>",
    "tree": "<tree>",
    "kind": "plan_commit",
    "quality": "proven",
    "ancestor": true,
    "diverged": false,
    "merge_base": "<commit>",
    "plan_dirty": false
  },
  "read_set": ["src/example.ts"],
  "write_set": ["src/example.ts"],
  "design_watch": ["docs/architecture.md", "docs/adr"],
  "claims": [
    {
      "id": "U3:path:1",
      "section": "u3",
      "field": "Files",
      "span": [12, 12],
      "kind": "path",
      "value": "src/example.ts",
      "status": "verified"
    }
  ],
  "probes": [
    {
      "id": "U3:path:1",
      "op": "path_exists",
      "value": "src/example.ts",
      "fingerprint": "<sha256>",
      "result": "pass"
    }
  ],
  "coverage": {"locators": "ok", "write_set": "ok", "design": "ok", "git": "ok"},
  "last_run": {
    "result": "rebased",
    "verified_head": "<commit>",
    "plan_digest": "<sha256>",
    "coverage": "full",
    "conflicts": [],
    "partial_landing_required": false,
    "partial_landing_confirmed": false
  }
}
```

## Keying

Primary key: `(repo identity, repo-relative plan path)`. The repo identity is SHA-256 over the canonical git common directory and the root commit, or the common-directory path when there is no commit. This keeps one identity across worktrees and distinguishes clones.

Fallback: a unique content digest. If a plan moved within the repo, reuse the matching passport and update its path only when exactly one matches. Ambiguous matches rebuild.

A plan edited or enriched by `ce-plan` changes the plan digest. Keep the passport and re-derive only the sections whose digests changed; do not discard the base or probe history.

## Cache discipline

Re-derive the claim index, read set, and write set from the plan on every run. The fast path requires exact agreement with the passport. On any disagreement, the plan wins; rebuild the passport. A hand-edited or partially written passport must not authorize `current`.

The passport never defines probes. The plan and the closed probe grammar do. A probe result is cached by its claim and fingerprint; a changed value or fingerprint re-runs.

## Fast path

`current` requires all of:

- plan digest equals the passport's `plan.digest`;
- `base.kind == plan_commit` and `base.quality == proven`;
- `base.ancestor` is true and `base.diverged` is false;
- no changed path in the read or write set;
- no dirty or untracked path in the read or write set;
- no design-corpus change;
- `last_run.coverage` is full for locators, write-set, design, and git;
- every claim is `verified`, `unchanged`, `changed`, or `already_upstream`.

`current_uncommitted` is legal only when the plan's current digest equals `plan.post_run_digest`, the plan is dirty, `last_run.verified_head` still equals HEAD, and the other conditions hold. It means the skill's own uncommitted rebase is still current; it is not a general dirty-plan allowance.

A reconstructed or assumed base never enables `current`. A diverged base never enables `current`. A missing or failed material category never enables `current`.

## Coverage

Coverage is per category: `locators`, `write_set`, `design`, `git`. Values are `ok`, `partial`, `failed`, `skipped`, or `not_applicable`. A category is material when it owns at least one claim that can change a locator, write-set path, design anchor, or Verification Contract line. A material failure blocks. A category with no such claim may be `partial` and leave a caveat on `rebased`, but never on `current`.

Also record checked, unverified, and total claim counts. Truncation is never `current`.

## Lifecycle

1. Read or rebuild the passport.
2. Run the fast path. If `current` or `current_uncommitted`, stop and print the handoff.
3. Otherwise run the targeted evidence pass.
4. After a successful plan write, update the passport: set `plan.digest` and `post_run_digest` to the new digest, then record the verified HEAD, coverage, changes, claims, open conflicts, and the partial-landing state. A committed rebase must be reachable by the next fast path, so the verified digest becomes the new `plan.digest`.
5. If the plan write fails or the plan changed mid-run, do not advance the passport. The next run rebuilds from the plan.

The passport is not deleted by a failed run. It is overwritten only after the plan is safely written, and its schema version is checked on every read. Corrupt or unknown-version passports are treated as missing.
