# Markdown Rewrite

Read this at Phase 4 for markdown plans.

## Claim to edit

A claim already records `section`, `field`, `field_span`, and `span`. The edit is the smallest exact replacement of the claim value inside that span. Never rewrite the whole section or the whole plan.

Do not edit a fenced code example that is not the claim. Do not renumber a stable ID. Do not leave a strikethrough or a "resolved" layer; rewrite the live text.

## Apply

Write the edits as JSON:

```json
[
  {"section": "u3", "field": "Files", "old": "src/old.ts", "new": "src/new.ts"}
]
```

Run:

```bash
python3 scripts/rebase_state.py apply --plan "<path>" --edits "$RUN_DIR/edits.json" \
  --expect-digest "<digest>" --expect-head "<head>" --require-guards --backup-dir "$RUN_DIR"
```

The helper:

- verifies each `old` occurs exactly once in the field/span (or the section when no field is given);
- writes a temp file in the same directory and replaces atomically;
- preserves mode and line endings;
- recomputes the global and section digests and returns them;
- returns a unified diff summary and the backup path;
- writes nothing when validation fails or when the expected digest or HEAD moved.

## After the write

- Run a deterministic sweep for repo-relative paths and symbols that appear in the plan but were not indexed. Report them as uncovered; do not silently leave a stale locator.
- Inspect the diff. If a formatter changed unrelated lines, restore the backup and report; do not accept a whole-file reflow.
- If the plan is untracked or dirty before the write, keep the backup in the run scratch, not in the repo.
- Update the passport only after the plan write succeeds. Record the post-run digest and verified HEAD.

## Handoff

A written plan is not automatically handoff-eligible. The handoff gate still requires a proven base, full coverage, no plan-scoped conflict, and the partial-landing confirmation. A reconstructed or partial run writes what it can and prints no `ce-work` command.
