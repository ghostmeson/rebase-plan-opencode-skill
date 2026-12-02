# HTML Rewrite

Read this at Phase 4 for HTML plans. HTML is source text, not a DOM to re-render.

## Anchor gate

The plan must expose the unified-plan section anchors:

`goal-capsule`, `product-contract`, `product-requirements`, `planning-contract`, `implementation-units`, `verification-contract`, `definition-of-done`, and `appendix` when present.

ID-bearing items must expose `id="r1"`/`id="u1"`-style anchors and the visible `R1.`/`U1.` text. If the anchors are missing, duplicated, or a locator is split across tags, stop:

- classify `html_unstructured`;
- produce a read-only fact-check;
- end `blocked` with a report naming `/ce-plan` as the recovery route and `ce-doc-review` as optional;
- do not invent anchors, re-render the file, or guess at the structure.

## Edit

Use the same claim fields as markdown. For HTML, `section` is the anchor id and `field` is the visible field label (`Files`, `Approach`, `Verification`, or a `<dt>` key). The helper scopes the replacement to the field's element range, not the whole section.

```json
[
  {"section": "u1", "field": "Files", "old": "src/old.py", "new": "src/new.py"}
]
```

Run `rebase_state.py apply` with the plan path, the edit list, the expected digest, and the expected HEAD. It writes bytes atomically, preserves mode, and returns a diff summary. It writes nothing when the old string is not unique in the field, the section is missing, or the plan moved.

## Preserve

- CSS, scripts, navigation, metadata, and the composition footer stay untouched.
- A composition footer records when the plan was composed, not rebased. Do not update it.
- Do not insert markdown syntax into HTML.
- An ID-bearing item keeps its anchor and visible ID text.
- A locator split by `<wbr>`, entities, or nested tags is uneditable; surface it rather than reconstructing it.

## After the write

- Re-run the anchor check. If an anchor disappeared or duplicated, restore the backup returned by `apply` and report.
- Run the unindexed path and symbol sweep.
- Update the passport only after the plan write succeeds.
- A written HTML plan is still subject to the handoff gate: proven base, full coverage, no plan-scoped conflict, and the partial-landing confirmation.
