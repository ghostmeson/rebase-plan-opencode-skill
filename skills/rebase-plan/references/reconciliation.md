# Reconciliation

Read this at Phase 2 and Phase 3. The plan is the artifact; the passport is a cache; the user owns intent.

## Claim index

Build the index from the plan's section map, unit fields, KTDs, and Product Contract. Each claim records:

- `id`;
- `section`;
- `field`;
- `field_span` (line range of the field);
- `span` (line of the token);
- `kind` (`path`, `symbol`, `command`, `config`, `anchor`);
- `value`;
- `status` (`unverified`, `verified`, `changed`, `conflict`, `already_upstream`).

Exclude `Sources / Research`, machine-local dossiers, and external citations. Those are provenance and cannot block `current`.

`python3 scripts/rebase_state.py claims --plan <path>` provides a deterministic first pass over paths and commands. Supplement it with symbols, signatures, config keys, and design anchors; re-run the typed probe for every mechanical claim.

## Evidence classes

- **Direct.** A unique path or symbol at HEAD, a command target that resolves, a config key that exists, a commit that shows the move. May update the plan.
- **Inferred.** A likely rename, a possible replacement, a design analogy. Surface it; do not silently rewrite.
- **Unverifiable.** The repo cannot corroborate it. Keep it unknown; unverifiable is not false. A missing machine-local prototype is not a drift finding.
- **Contradicted.** The plan and the repo disagree. A material contradiction is a scoped question or a block, not an auto-edit.

## What may change automatically

Locators and factual claims may change when the evidence is direct:

- a unique path move;
- a unique symbol or signature update;
- a command target that resolves to the current package script or Makefile target;
- a config key that resolves;
- a design anchor that still exists and still says what the plan says.

Apply only the exact value in the claim's field and line span. Preserve stable IDs. Do not touch a fenced code example that is not the claim.

## What needs the user

R-IDs, scope boundaries, acceptance examples, Key Decisions, and KTDs change only with an explicit decision. Present:

- the plan text and ID;
- the current evidence (path:line, commit, probe result);
- the base evidence when available;
- a recommended resolution;
- the consequence of leaving it unchanged.

Apply only the exact approved text. A change that invalidates a unit's behavior, files, verification, or dependencies ends `needs_enrichment` and routes to `ce-plan`. Do not re-plan the unit inside the rebase.

A design conflict names the KTD and the current architecture or convention evidence. If the KTD was `session-settled:`, report the conflict; do not strip the annotation.

## Scoped questions

Ask one at a time. Up to three are asked interactively; if more remain, return them as one docket so the user can answer all of them without a rerun. A docket entry carries the same fields as a single question.

No synchronous user means `blocked`; do not invent an answer.

## Partial landing

Already-landed detection is deferred. When any write-set path changed since the base, list those paths and ask the user to confirm that none of the affected units has landed. Without that confirmation, end `blocked`. Do not tombstone or delete a unit on a guess.

## Materiality

A category is material when it owns at least one claim that can change a locator, write-set path, design anchor, or Verification Contract line. A material failure blocks. A category with no such claim may be `partial` and leave a caveat on `rebased`, but never on `current`.

## Write order

1. Read the plan and pin HEAD.
2. Build the edits.
3. Re-hash the plan and HEAD.
4. Apply atomically.
5. Verify the diff.
6. Update the passport.

A failure at any step before the write leaves the plan unchanged. A failure after the write preserves the written plan and records the new digest; the next run treats it as the current state.
