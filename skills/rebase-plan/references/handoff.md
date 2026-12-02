# Handoff

Read this at Phase 5. A clean handoff is a read-only gate plus a ledger, not a confirmation.

## Gate

Run `rebase_state.py gate` with the plan and the updated passport. The gate checks:

- required sections: Goal Capsule, Product Contract, Implementation Units, Verification Contract, Definition of Done;
- no launch-blocking question;
- unit dependencies exist and are acyclic;
- the passport's plan digest matches the current plan;
- the passport's repo identity matches the target repo;
- the re-derived claim index, read set, and write set match the passport;
- `base.quality == proven`;
- full coverage for locators, write-set, design, and git;
- no open conflicts in `last_run.conflicts`;
- the partial-landing confirmation is complete when required;
- every claim is verified, unchanged, changed, or already upstream;
- no evidence agent missed its 10-minute deadline or the 20-minute total deadline; a missed material category is a coverage failure.

The gate consumes the passport's coverage. It does not re-resolve Verification Contract commands or re-check `Files` paths the evidence pass already verified.

## Partial landing

When any write-set path changed since the base, list those paths and ask the user to confirm that none of the affected units landed. Without that confirmation, end `blocked`. Do not silently tombstone a unit.

## Ledger

Print one block:

```text
state: <current|rebased|blocked|needs_enrichment>
base_quality: <proven|reconstructed|survey>
coverage: <full|partial|current-state-only>
changed: <R/U/KTD IDs, old -> new>
conflicts: <IDs and one-line reasons, or none>
evidence: <the key path:line, commit, or probe pointers>
passport: <absolute path>
plan_digest: <sha256>
```

Then print the exact command on its own line:

```text
/ce-work "<absolute path to plan>"
```

`ce-doc-review "<path>"` is optional. Never auto-invoke either.

## Handoff eligibility

Print `/ce-work` only when:

- the gate is eligible;
- the state is `current` or `rebased`;
- the base is `proven` and coverage is full;
- no plan-scoped conflict remains;
- the partial-landing confirmation, when required, is complete.

A `rebased` result with a reconstructed base or partial coverage prints no command and names the unchecked claims. A `blocked` result prints the conflicts, affected IDs, evidence, and the recovery action. A `needs_enrichment` result prints `/ce-plan "<path>"`.

## No auto-invoke

The skill never calls `ce-work` or `ce-doc-review`, even when the user says "rebase and implement." The product boundary is a printed command; the user decides when execution starts. If `ce-work` is unavailable, print the fallback prompt that loads the `ce-work` skill and tells the executor to read the Goal Capsule, Verification Contract, Definition of Done, and active U-IDs rather than the whole document first.
