---
title: Rebase Plan Skill - Plan
type: feat
date: 2026-12-02
topic: rebase-plan-skill
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-brainstorm
execution: code
---

# Rebase Plan Skill - Plan

## Goal Capsule

- **Objective:** A plan written in a secondary session can be reconciled against the main build session's current code in one targeted pass, so the main agent implements it without writing stale code over moved files or breaking running behavior.
- **Means:** A global `/rebase-plan` skill that resolves the target repo from the main session, keeps a machine-local passport cache, runs an inline git preflight plus three parallel evidence agents through a permissioned read-only agent, mirrors command-expressible verification probes into the plan's Verification Contract, applies field-scoped edits atomically, passes a read-only handoff gate, and prints the exact `ce-work` command.
- **Product authority:** The main thread's verified repo state governs facts and locators. The user governs R-IDs, scope, acceptance examples, Key Decisions, and KTD changes. The plan remains the single execution artifact; the passport is a regenerable cache.
- **Open blockers:** None before implementation. A reconstructed base or partial coverage ends `rebased` without a `ce-work` command. Anchorless HTML ends `blocked`. A partially landed plan is blocked. Already-landed detection is deferred, so changed write-set paths require a pre-handoff confirmation.
- **Stop conditions:** The plan changes during the run; the base is diverged, neither proven nor reconstructible; an intent or design conflict is unresolved; a probe falls outside the closed grammar; the permissioned evidence agent is unavailable; or the plan is requirements-only and needs `ce-plan` enrichment.
- **Execution profile:** Software implementation in the `skillcreator` project, using Python's standard library only and OpenCode's global skill, command, and agent layout. The current workspace is not a git repository, so tests create temporary repos.
- **Who finishes and ships:** `ce-work` implements the skill after the user runs the printed command. This plan does not implement the skill or auto-invoke `ce-work`.

---

## Product Contract

### Summary

A `/rebase-plan` skill that reconciles a plan from a secondary session against the main build session's current repo, using a target-repo passport cache and a permissioned read-only evidence pass, updates stale facts and locators, and hands the plan to `ce-work` without a confirmation prompt.

### Problem Frame

The user runs Compound Engineering in two kinds of sessions: one long-lived main build session, compacted after every feature, and secondary sessions that brainstorm and plan. By the time a secondary plan reaches the main thread, the main thread has landed other work. The plan may name files or symbols that moved, or carry a design that no longer fits. The main agent then implements the stale plan, overwriting moved code or breaking running behavior.

Today the user runs `ce-doc-review` on the main thread. It judges document quality, but it does not prove the plan's grounding. The failure is not that the plan is badly written; it is that the plan's facts and design assumptions come from an older repo.

### Key Decisions

- **Sidecar passport with probes in the plan.** CE forbids process metadata inside the plan, so run state lives in a machine-local cache and the plan carries only command-expressible verification probes. (session-settled: user-directed — chosen over forking the plan contract or a verification-only design: the sidecar preserves cheap re-runs while keeping the plan clean.) Governs R1, R2, R3.
- **A stamped passport over a stateless diff or unit replay.** The user's cadence is a sequence of plans on one main thread, so paying once for a persistent passport is cheaper than re-deriving on every rebase. (session-settled: user-directed — chosen over a stateless diff and replayable unit deltas: the passport makes later runs cheap and distinguishes moved from never-true.) Governs R1, R6, R7.
- **Bounded parallel evidence with one writer.** Independent checks run concurrently, but only the orchestrator edits the plan. (session-settled: user-directed — chosen over serial checks and agent-written plan edits: parallelism shortens the pass without risking conflicting writes.) Governs R9, R10.
- **No handover confirmation.** A clean rebase prints the `ce-work` command and stops; the user decides when to run it. (session-settled: user-directed — chosen over auto-invoking ce-work and asking for a handover confirmation: the skill should not add a gate the user did not want.) Governs R14.
- **Intent sign-off boundary.** Locators and facts may change automatically; R-IDs, scope, and Key Decisions need an explicit decision. (session-settled: user-directed — chosen over silent rewriting and a full re-plan: this is the line between fixing the plan and changing the product.) Governs R11, R12.

### Requirements

**Grounding and drift detection**

- R1. On first use, `/rebase-plan` builds a sidecar passport for the plan containing the plan's digest, the base commit and a content hash of the base tree, the read set (files, symbols, commands, design anchors, and a design-corpus watch set), the write set (paths the units intend to touch), and the assumptions with their probes. The target repo is the main session's checkout, not the plan file's checkout.
- R2. The passport lives outside the plan artifact under the target repo's `.context/compound-engineering/rebase/`; the plan itself carries no rebase metadata. If the directory is not git-ignored, the passport falls back to the run scratch and the report says so. The skill reconstructs a missing passport from the plan and git rather than blocking.
- R3. Grounding probes are read-only and run during the rebase from a bounded vocabulary: path exists or is absent, symbol present with a signature, command available, command target exists, and config key present. Verification commands and tests are mirrored into the plan's Verification Contract for `ce-work` to run, and are never executed by the rebase.
- R4. The skill checks each plan claim against HEAD: moved or renamed files, changed symbols and signatures, write-set collisions, changed commands and test paths, and design anchors that now contradict the repo's architecture docs, conventions, or decisions landed since the base. Every mechanical claim an evidence agent returns is re-run through the matching typed probe before it is recorded verified.
- R5. Drift is scoped to the plan's own claims and its read and write sets. Unrelated changes in the repository are not findings. Sources and machine-local research citations are provenance, not executable claims.
- R6. When the base cannot be recovered, the skill reconstructs it from the plan's anchors and git history with a bounded search over commits touching the plan path, and marks the result `reconstructed`. When that also fails, it runs a read-only survey and never claims the plan is current.

**Efficiency and parallelism**

- R7. The skill has a fast path: when the plan digest matches the passport, the base is a clean `plan_commit` that is an ancestor of HEAD and not `diverged_base`, `base..HEAD` plus the worktree touch no read or write set, no design-corpus path changed, no intersecting dirty or untracked path exists, and required coverage is full, it returns `current` without dispatching evidence agents or rewriting the plan.
- R8. On the targeted path, the skill reads the plan's section map and only the sections and units the changed evidence intersects. It does not read or re-compose the whole plan.
- R9. The orchestrator computes the base, changed-path, dirty-worktree, and design-corpus preflight inline. Then three read-only evidence agents run in parallel through a permissioned `rebase-evidence` agent: locators, write-set collisions and renames, and design anchors. The agent denies edits, webfetch, websearch, and external directories, and allows only read-only shell. Git ancestry is part of the inline preflight, not a separate agent. No agent edits the plan, and no category is re-read by another agent.
- R10. The skill writes the plan once. It does not run `ce-doc-review` or `ce-work`, and it does not repeat a check the passport or the Verification Contract already records. The handoff gate consumes passport coverage rather than re-resolving the same commands and files.

**Reconciliation and safety**

- R11. Locators and factual claims are updated automatically when the evidence is direct. R-IDs, scope boundaries, acceptance examples, and Key Decisions change only with an explicit user decision; the skill surfaces them as scoped questions rather than rewriting them silently. A change that invalidates a unit's behavior, files, verification, or dependencies routes to `ce-plan`. When more than three conflicts exist, the first three are asked and the rest are returned as one docket rather than requiring a rerun.
- R12. A design mismatch is reported as a scoped conflict with the plan's KTD, the current architecture or convention evidence, and a recommended resolution. The skill does not silently re-plan the product.
- R13. Every run ends in one of four states: `current`, `rebased`, `blocked`, or `needs_enrichment`. It also reports `base_quality` (`proven` for a clean or plan-dirty `plan_commit`, `reconstructed` for an assumed or reconstructed base, or `survey` for no base) and `coverage` per evidence category, plus checked, unverified, and total claim counts. `current` is legal only for a proven base, full required coverage, every claim verified or unchanged, and no intersecting dirty or untracked paths.
- R14. A clean rebase — a proven base and full required coverage — passes a read-only handoff readiness gate and prints the exact `/ce-work <plan>` command; it does not ask the user to confirm the handover. `ce-doc-review` remains an optional next command. A `rebased` result with a reconstructed base or partial coverage prints no `ce-work` command and names the unchecked claims. A `blocked` or `needs_enrichment` run stops and names what needs a decision.

**Scope and compatibility**

- R15. v1 supports implementation-ready `ce-unified-plan/v1` plans in markdown and HTML. Markdown is the primary path. HTML is patched only when stable section and ID anchors exist; anchorless HTML ends `blocked` with a read-only fact-check and a report naming `/ce-plan` as the recovery route, with `ce-doc-review` optional. Requirements-only plans get a Product Contract fact-check, do not receive a Verification Contract, and end `needs_enrichment` with `/ce-plan`.
- R16. The skill leaves the plan's stable IDs intact and never renumbers them. A plan edited or enriched by `ce-plan` invalidates the passport's section digests; the next run re-derives only the changed claims.
- R17. The skill is invoked from a global OpenCode command (`/rebase-plan`) that loads the skill and passes the plan path or pasted content.

**Handoff, paste, and write safety**

- R18. A pasted plan is materialized with exclusive creation at a persistent path before any edit or handoff; a collision gets the smallest numeric suffix, and replacing a user-named existing path requires explicit consent and a backup. The handoff names that path.
- R19. The handoff gate is fed by the passport and evidence coverage. It checks required sections, no launch-blocking question, unit dependency acyclicity, the change ledger, and any partial-landing confirmation. It does not re-resolve commands or re-check `Files` paths the evidence pass already verified. The gate does not replace `ce-work`'s own triage.
- R20. The passport is a cache, not authority. It is keyed by a repository identity derived from the canonical git common directory and root commit, plus the repo-relative plan path. It stores the content digest, per-section digests, and the post-run plan digest inside, and is rebuilt whenever it disagrees with the plan. The claim index and read and write sets are re-derived from the plan on every run and must match the passport before the fast path can return `current`.
- R21. The skill pins the analysis HEAD, records dirty and untracked paths, re-hashes the plan and HEAD immediately before the single write, and blocks if either changed since the read. Evidence agents have per-agent and total-evidence deadlines; a hung or failed material category is a coverage failure, not a silent pass.
- R22. The install script writes an install manifest, refuses to install over any unmanaged destination by listing the conflicts, and makes `--uninstall` remove only manifest-recorded files whose contents still match. It also warns when a project-local skill shadows the global one.

### Actors

- A1. User — invokes `/rebase-plan`, rules on intent and design conflicts, runs `ce-work`.
- A2. Main-session agent — computes the preflight, dispatches three evidence roles, judges the evidence, writes the plan once, and prints the handoff.
- A3. Secondary-session planner — authored the plan; not present during the rebase.
- A4. `ce-work` — consumes the rebased plan and re-runs the Verification Contract.
- A5. `rebase-evidence` agent — the permissioned read-only subagent that runs locator, write-set, and design checks.

### Key Flows

- F1. Rebase a plan
  - **Trigger:** The user invokes `/rebase-plan` with a plan path or pasted content in the main session.
  - **Actors:** A1, A2, A5.
  - **Steps:** Resolve the target repo from the session or an explicit `--repo`; materialize a pasted or foreign plan inside it; resolve the plan identity and base; load or rebuild the passport; run the fast-path check; compute the inline git and design-corpus preflight; dispatch three parallel evidence roles through the permissioned agent; judge the evidence; apply field-scoped locator and fact edits atomically; surface scoped design and intent conflicts; confirm partial-landing if write-set paths changed; run the handoff gate; print the `ce-work` command or the blocked report.
  - **Outcome:** `current`, `rebased`, `blocked`, or `needs_enrichment`.
  - **Covers:** R1–R14, R18–R22.

### Acceptance Examples

- AE1. **Moved target.** The plan names `src/auth/session.ts`; the current repo moved it to `src/identity/session.ts`. The skill updates the locator, records the move evidence, and leaves the unit's intent unchanged.
- AE2. **Fast path.** The plan digest matches the passport, the base is a clean `plan_commit` that is an ancestor of HEAD, no commit or dirty path since the base touches the read or write set, and no design-corpus path changed. The skill returns `current` without dispatching evidence agents or rewriting the plan.
- AE3. **Stale design.** The plan's KTD assumes the queue drains synchronously; the current architecture introduced an async queue. The skill reports a scoped conflict with the KTD, the architecture evidence, and a recommended resolution; it does not silently rewrite the KTD.
- AE4. **No recoverable base.** A pasted plan has no base commit and its anchors do not resolve to a single historical tree. The skill marks the base `reconstructed` or runs a read-only survey; it never reports the plan as `current`.
- AE5. **Pasted plan.** The user pastes a plan with no path. The skill captures the bytes, materializes the plan at a persistent path with exclusive creation, then runs the normal flow and prints that path in the handoff.
- AE6. **Requirements-only.** The plan has a Product Contract but no Implementation Units or Verification Contract. The skill fact-checks the Product Contract, does not add implementation sections, and ends `needs_enrichment` with `/ce-plan`.
- AE7. **Second run after an uncommitted rebase.** The first run edited the plan but did not commit it. The passport records the post-run plan digest and verified HEAD; the second run recognizes the plan as the skill's own uncommitted output and returns `current (uncommitted rebase)` without repeating the evidence pass.
- AE8. **Partial evidence.** A design agent fails after the locator and write-set agents succeed. The result is `rebased` with a coverage caveat and no `ce-work` command; the report names the unchecked design claims.

### Success Criteria

- A stale plan that names a moved file or symbol is caught before implementation, and the updated plan points at the current target.
- A plan whose design conflicts with current architecture is surfaced with evidence, not silently applied.
- A clean rebase runs in one targeted pass and does not read or rewrite more of the plan than the evidence touches.
- A plan rebased twice with no intervening changes, within the probe and claim caps, returns `current` without repeating the evidence work, including when the first rebase is uncommitted.
- A fast path never reports `current` for an assumed or reconstructed base, a diverged base, a partial evidence pass, a changed design-corpus path, or an intersecting dirty or untracked path.
- No `ce-work` command is printed after a reconstructed base or partial coverage.
- `ce-work` can start from the rebased plan without a prior clarification about moved files, commands, or design.

### Scope Boundaries

#### Deferred to Follow-Up Work

- The full consumer-gate rehearsal and `ce-doc-review` delta brief.
- Regression finding: code that no longer satisfies a valid R-ID.
- Verdict-driven in-place rewrite with unit-level clean, adjusted, conflict, and already-landed verdicts.
- Scoped blockers as a general execution-readiness mechanism.
- Evidence-graded intake and survey mode beyond the minimal base-recovery fallback.
- A `ce-work` preflight that refuses stale plans automatically.
- A committed rebase report or cross-plan ledger.
- Already-landed unit detection; a partially landed plan is blocked, not tombstoned.
- An exhaustive anchor-reconstruction search; v1 uses a bounded candidate set.

#### Outside this product's identity

- Auto-invoking `ce-work` or implementing the plan.
- Changing `ce-plan` or `ce-work` contracts, or forking the CE plan schema.
- Multi-user or team permissions.
- General-purpose probe language or arbitrary shell execution from plan content.
- Committing the passport or any machine-local rebase state.

### Dependencies / Assumptions

- The main thread is the canonical build thread and has the current repo checked out.
- The plan is a `ce-unified-plan/v1` artifact or a readable plan with stable headings; markdown is the primary path and HTML is gated on stable anchors.
- The plan may arrive by path, paste, or worktree reference. The target repo is resolved from the session cwd or an explicit `--repo`, not from the plan's checkout; a plan outside the target is treated as content and materialized inside it.
- The repo uses git. Without git history, the skill can still run a current-state survey but cannot claim a proven base or `current`.
- `.context/compound-engineering/rebase/` is writable in the target checkout and git-ignored, or the passport falls back to the run scratch.
- Python 3 is available and the helper uses only the standard library; PyYAML, jsonschema, BeautifulSoup, and Node packages are not assumed.
- OpenCode discovers global skills under `~/.config/opencode/skills/`, global commands under `~/.config/opencode/commands/`, and global agents under `~/.config/opencode/agents/`.
- The `rebase-evidence` agent can be installed with edit, webfetch, websearch, and external-directory permissions denied; if it cannot be loaded, the run blocks rather than falling back to a shell-capable agent.
- The user runs `ce-work` after a clean rebase; `ce-doc-review` is optional.

---

## Planning Contract

Product Contract preservation: Key Decisions preserved with their `session-settled` labels; changed R2, R3, R7, R9, R13, R14, R15; added R18–R22. The changes make the target repo, probe safety, evidence order, coverage, handoff eligibility, paste safety, install ownership, and cache authority explicit. The permissioned evidence agent makes R9's read-only requirement enforceable; no new product outcome.

### Key Technical Decisions

- KTD1. **The passport is a cache keyed to the target repo and plan path.** It is JSON with `schema: "ce-rebase-passport/v1"`, stored under `<target-repo>/.context/compound-engineering/rebase/`, containing the plan digest, post-run plan digest, per-section and per-unit digests, repo identity, base record, read and write sets, design-corpus watch set, claim index, probe results, coverage, and last-run summary. Repo identity is SHA-256 over the canonical git common directory and the root commit (falling back to the common-directory path when there is no commit). The claim index and read and write sets are re-derived from the plan on every run and must match the passport before `current`. A plan-dirty worktree is `current`-eligible only when its digest equals the passport's post-run digest and HEAD has not moved. On any other disagreement, the plan wins and the passport is rebuilt. The plan receives no `status`, `rebased`, `rebase_base`, `last_rebased`, or Rebase section. (Covers R1, R2, R6, R16, R20.)
- KTD2. **Base resolution is a five-rung ladder with a bounded reconstruction rung.** `plan_commit` when `git show <commit>:<plan>` hashes to the current plan; `plan_commit_dirty` when the tracked plan has uncommitted changes; `reconstructed` when a bounded search over commits touching the plan path finds a candidate matching the plan's anchored paths; `assumed_head` when the plan is untracked but the repo has a HEAD; `unknown` otherwise. A clean `plan_commit` that is an ancestor of HEAD and not `diverged_base` enables `current`. `plan_commit_dirty` reports `proven` with a plan-dirty flag but never `current` unless the passport's post-run digest matches. `reconstructed` and `assumed_head` report `reconstructed`; `unknown` and no-git report `survey`. When the base is not an ancestor, diff `merge_base..HEAD` and mark `diverged_base`; a diverged base never enables `current`. (Covers R6, R7, R13, R20.)
- KTD3. **Probes are a closed, typed grammar split into grounding and verification.** Grounding ops are `path_exists`, `path_absent`, `symbol_present`, `signature_matches`, `command_available`, `command_target_exists`, and `config_key_present`; they run read-only during the rebase. `config_key_present` supports dotted keys in JSON and TOML, plus a top-level `key: value` reader for `.compound-engineering/config.yaml`; unsupported nested YAML is `unchecked`. `test_passes` and build commands are verification probes, mirrored as ordinary Verification Contract lines for `ce-work`, and never run by the rebase. Probes are typed records with op, value, working directory, timeout, and expected result; no shell strings, no interpolation of plan prose, no network, and an output cap. Unknown ops are `unchecked` or `blocked`. Cap at 8–12 probes and 60 claims; truncation can never be `current` and must be named in coverage. (Covers R3, R4, R5.)
- KTD4. **The orchestrator computes git ancestry inline, then dispatches three parallel evidence roles through a permissioned agent.** The inline preflight resolves target repo identity, base, merge base, changed paths with `git diff --name-status -M`, dirty and untracked paths, the design-corpus watch set, the section map, and the claim index. The three roles cover locators, write-set collisions and renames, and design anchors. Each receives a bounded packet and returns strict JSON keyed by `claim_id` with status, observed value, evidence locators, confidence, and failures. The orchestrator re-runs every mechanical claim through the matching typed probe before recording it verified; agent output supplies candidate targets and design judgment only. The `rebase-evidence` agent denies edits, webfetch, websearch, and external directories, and allows only read-only shell. A pre/post `git status` snapshot is a second guard. A material category is one that owns at least one claim that could change a locator, write-set path, design anchor, or Verification Contract line; a material category failure blocks, while a category with no such claim may fail with a coverage caveat. Per-agent and total-evidence deadlines are enforced. Sources and machine-local citations are excluded from the claim index. The `subagent` tool accepts a per-dispatch model; use a cheap extraction model for locators and write-set, and inherit for design. If the model is unavailable, inherit. (Covers R4, R5, R7, R8, R9, R10, R13.)
- KTD5. **The plan is edited by one validated, field-scoped atomic apply, with a concurrent-edit guard.** Every claim records its section, field, and line span. The orchestrator produces a JSON edit list of exact replacements scoped to that span. `rebase_state.py apply` verifies each old string occurs exactly once in its range, writes a temp file in the same directory, replaces it atomically, preserves mode and line endings, recomputes the global and section digests, and returns a diff summary. It accepts an expected plan digest and HEAD, and writes nothing when either moved. An untracked or dirty plan is backed up to the run scratch first. A deterministic path and symbol sweep reports tokens that fell outside the claim index. (Covers R4, R10, R18, R21.)
- KTD6. **Direct locator and fact evidence auto-updates; intent and design authority stays with the user.** A unique path move, unique symbol match, or direct command/config resolution may update the plan. R-IDs, scope boundaries, acceptance examples, and Key Decisions require explicit sign-off, and only the exact approved text is applied. A change that invalidates a unit's behavior, files, verification, or dependencies ends `needs_enrichment` and routes to `ce-plan`. No synchronous user means `blocked`. A rejected change is recorded in the passport and blocks unless the user explicitly accepts the risk. When more than three conflicts exist, the first three are asked and the remainder are returned as one docket. (Covers R11, R12.)
- KTD7. **The result is evidence-graded, not a three-state optimism.** Terminal states are `current`, `rebased`, `blocked`, and `needs_enrichment`. Every result carries `base_quality` (`proven`, `reconstructed`, `survey`) and `coverage` per category (`ok`, `partial`, `failed`, `skipped`, `not_applicable`), with checked, unverified, and total claim counts. `current` requires a clean proven base, full required coverage, every claim verified or unchanged, no intersecting dirty or untracked paths, and no changed design-corpus path. A reconstructed or partial pass is `rebased` with a caveat and no `ce-work` command. A plan-dirty post-rebase state may be `current (uncommitted rebase)` only when the passport's post-run digest and verified HEAD match. (Covers R6, R7, R13, R15.)
- KTD8. **The handoff is a read-only gate plus a change ledger, not a confirmation.** Before printing `/ce-work`, the skill consumes passport coverage and checks required contract sections, launch-blocking questions, unit dependency acyclicity, the change ledger, and the partial-landing confirmation. It does not re-resolve commands or re-check files already verified. It prints the state, base quality and coverage, changed IDs with old and new values, conflicts, evidence pointers, passport id, plan digest, and the exact absolute `/ce-work "<path>"` command. A reconstructed or partial result prints no command. `ce-doc-review` is optional. The skill never auto-invokes either. If `ce-work` is unavailable, it prints the fallback prompt that loads the `ce-work` skill. When any write-set path changed since the base, it lists those paths and requires the user to confirm that none of the affected units landed; without that confirmation the run ends `blocked`. (Covers R14, R19.)
- KTD9. **HTML is patched only through stable anchors; markdown is the primary path.** HTML section IDs (`goal-capsule`, `product-contract`, `implementation-units`, `u1`, and so on) and visible `R1`/`U1` text are the patch contract. If anchors are missing, duplicated, or a locator is split across tags, the skill classifies the plan `html_unstructured`, produces a read-only fact-check, and ends `blocked` with a report naming `/ce-plan` as the recovery route and `ce-doc-review` as optional. It never invents anchors, re-renders the file, or updates the composition footer. (Covers R15.)
- KTD10. **The skill is a global installation with an explicit command and no auto-invocation.** The source lives in the project at `skills/rebase-plan/`, `agents/rebase-evidence.md`, and `commands/rebase-plan.md`. A reversible `scripts/install-global.sh` writes an install manifest, refuses to overwrite unmanaged destinations, and links or copies the skill, agent, and command to `~/.config/opencode/`. The command sets `subagent: false`, passes `$ARGUMENTS`, and uses no shell block. The skill sets `metadata.opencode/autoinvoke: false`. The install check warns when a project-local skill with the same ID shadows the global one. The skill does not force an agent; if the current agent cannot edit, it stops and tells the user to switch. (Covers R17, R22.)

### High-Level Technical Design

The skill has five parts: a router (`SKILL.md`), a deterministic helper (`rebase_state.py`), a typed probe runner (`probe_runner.py`), three evidence prompts, and a permissioned `rebase-evidence` agent. The helper owns every mechanic that must not be improvised: target repo identity, base resolution, section maps, digests, passport validation, fast-path evaluation, and atomic edits. The model owns judgment: which claims matter, which evidence is direct, and which conflict needs the user.

```mermaid
flowchart LR
  CMD["/rebase-plan command"] --> SKILL["SKILL.md router"]
  SKILL --> HELPER["rebase_state.py<br/>snapshot · map · passport · fastpath · apply"]
  SKILL --> PROBER["probe_runner.py<br/>typed read-only probes"]
  HELPER --> PASSPORT[("passport JSON<br/>target repo .context")]
  HELPER --> PLAN[("plan artifact")]
  SKILL --> AGENT["rebase-evidence agent<br/>edit/network denied"]
  AGENT --> SKILL
  SKILL --> HANDOFF["handoff gate + /ce-work"]
```

The run has a fast path and a targeted path. The fast path is deliberately narrow: a clean proven base that is an ancestor of HEAD, a matching digest, no intersecting commit, worktree, or design-corpus change, and full coverage. Anything else enters the targeted path, where the inline git preflight bounds what the agents read.

```mermaid
flowchart TB
  A["/rebase-plan path or paste"] --> B{"Input"}
  B -->|path| C["Resolve target repo from cwd or --repo"]
  B -->|paste or foreign plan| D["Materialize inside target repo, exclusive create"] --> C
  B -->|none| E["Ask for path or offer candidate"] --> C
  C --> F["Load or rebuild passport"]
  F --> G["Resolve base: plan_commit → dirty → reconstructed → assumed → unknown"]
  G --> H{"Fast path?"}
  H -->|yes| I["current"]
  H -->|no| J["Inline preflight: diff, dirty, design corpus, section map, claims"]
  J --> K["3 parallel roles via rebase-evidence agent"]
  K --> L["Reconcile by claim ID + re-run typed probes"]
  L --> M{"Intent or design conflict?"}
  M -->|yes| N["Scoped question or needs_enrichment"]
  M -->|no| O["Field-scoped atomic apply + digest guard"]
  O --> P["Update passport"]
  P --> Q{"Handoff gate + partial landing"}
  Q -->|pass, proven + full| R["Print /ce-work"]
  Q -->|partial or reconstructed| S["rebased, no command"]
  Q -->|fail| T["blocked"]
  N --> U["blocked or needs_enrichment"]
```

Data flow between the plan, passport, target repo, agents, and edits:

```mermaid
flowchart LR
  PLAN[("plan artifact")] --> MAP["section map + claim index"]
  PASSPORT[("passport cache")] --> MAP
  REPO[("target repo at HEAD")] --> PRE["inline git + design preflight"]
  PRE --> EVID["3 evidence roles"]
  MAP --> EVID
  EVID --> JUDGE["orchestrator + typed probes"]
  JUDGE --> EDITS["field-scoped edit list"]
  EDITS --> PLAN2[("plan artifact updated")]
  JUDGE --> PASSPORT2[("passport updated")]
  PLAN2 --> GATE["handoff gate"]
```

The state model is two-dimensional: a terminal state plus base quality and coverage. This prevents a reconstructed or partial pass from looking green.

```mermaid
stateDiagram-v2
  [*] --> Intake
  Intake --> NeedsEnrichment: requirements-only or thin
  Intake --> Blocked: unreadable, unsafe, or no base
  Intake --> FastPath: passport valid, clean proven base
  FastPath --> Current: no setup intersection, full coverage
  FastPath --> Targeted: intersection
  Intake --> Targeted: no passport, digest mismatch, reconstructed base
  Targeted --> Rebased: checked, no open conflict, proven + full
  Targeted --> NeedsEnrichment: unit-affecting change
  Targeted --> Blocked: conflict, partial coverage, or unchecked material claim
  Rebased --> [*]
  Current --> [*]
  Blocked --> [*]
  NeedsEnrichment --> [*]
```

The fast path is deliberately narrow:

| Base kind | Coverage | Dirty or untracked path in set | Design-corpus change | Result |
|---|---|---|---|---|
| clean `plan_commit`, ancestor | full | no | no | `current` |
| clean `plan_commit`, ancestor | partial | no | no | targeted rebase, `rebased` with a caveat |
| clean `plan_commit`, non-ancestor | any | any | any | targeted rebase, never `current` |
| `plan_commit_dirty` | any | any | any | targeted rebase, never `current` unless post-run digest matches |
| `reconstructed` or `assumed_head` | any | any | any | targeted rebase, `rebased`, no command |
| `unknown` | survey | any | any | read-only survey, never `current` |

A failed material evidence category blocks; only a non-material category may leave a coverage caveat on `rebased`.

The passport is the stable data shape the helper validates. The plan never carries it; it is a machine-local cache keyed to the target repo and plan path, with section digests so an edited or enriched plan re-derives only the changed claims.

```json
{
  "schema": "ce-rebase-passport/v1",
  "plan": {
    "path": "docs/plans/example-plan.md",
    "digest": "<sha256>",
    "post_run_digest": "<sha256>",
    "format": "md",
    "sections": [{"id": "u3", "digest": "<sha256>"}]
  },
  "repo": {"identity": "<sha256>", "head": "<commit>", "head_tree": "<tree>"},
  "base": {"commit": "<commit>", "tree": "<tree>", "kind": "plan_commit", "quality": "proven", "ancestor": true},
  "read_set": ["src/example.ts"],
  "write_set": ["src/example.ts"],
  "design_watch": ["docs/architecture.md", "docs/adr/"],
  "claims": [{"id": "U3:path:1", "section": "u3", "field": "Files", "span": [12, 12], "kind": "path", "value": "src/example.ts", "status": "verified"}],
  "coverage": {"locators": "ok", "write_set": "ok", "design": "ok", "git": "ok"},
  "last_run": {"result": "rebased", "verified_head": "<commit>", "coverage": "full"}
}
```

### Assumptions

- The current workspace is not a git repo; tests create temporary repos and the no-git path is survey-only.
- The `rebase-evidence` agent can be installed and loaded; if it cannot, the run blocks rather than falling back to a shell-capable agent.
- The passport is machine-local. When the target repo does not already ignore `.context/compound-engineering/rebase/`, the skill writes to the run scratch and reports that the cache is not persistent.
- A plan that is partially landed is blocked rather than analyzed for already-landed units in v1.
- A reconstructed or partial run is not handoff-eligible in v1; the user can fix the missing coverage and rerun.

### Sequencing

Build the deterministic layer first. U1 has no model calls and every later unit consumes it. U2 adds target-repo intake, paste materialization, and the fast path. U3 adds the semantic section map, claim index, and markdown rewrite. U4 adds the evidence pass, judgment, and handoff. U5 adds HTML behind the anchor gate, the global install, the permissioned agent, and documentation. Markdown end-to-end is usable after U4; HTML is the last gate.

---

## Output Structure

```text
skills/rebase-plan/
├── SKILL.md
├── references/
│   ├── input.md
│   ├── passport.md
│   ├── probes.md
│   ├── reconciliation.md
│   ├── markdown-rewrite.md
│   ├── html-rewrite.md
│   ├── handoff.md
│   ├── evidence-schema.json
│   └── agents/
│       ├── locator.md
│       ├── write-set.md
│       └── design-anchor.md
└── scripts/
    ├── rebase_state.py
    ├── probe_runner.py
    ├── install-global.sh
    └── tests/
        ├── test_rebase_state.py
        ├── test_probe_runner.py
        ├── test_intake.py
        ├── test_reconcile.py
        ├── test_handoff.py
        ├── test_html.py
        ├── test_install.py
        └── fixtures/
agents/rebase-evidence.md
commands/rebase-plan.md
README.md
```

The tree is a scope declaration, not a constraint. Per-unit `Files` sections remain authoritative.

---

## Implementation Units

### U1. Deterministic core and probe runner

**Goal:** Build the stdlib-only helper and typed probe runner that produce the repository snapshot, raw heading ranges, passport primitives, fast-path decision, atomic field-scoped edit, and probe results.

**Requirements:** R1, R2, R3, R6, R7, R10, R16, R20, R21.

**Dependencies:** None.

**Files:**
- `skills/rebase-plan/scripts/rebase_state.py`
- `skills/rebase-plan/scripts/probe_runner.py`
- `skills/rebase-plan/scripts/tests/test_rebase_state.py`
- `skills/rebase-plan/scripts/tests/test_probe_runner.py`
- `skills/rebase-plan/scripts/tests/fixtures/`

**Approach:**
- `rebase_state.py` exposes `snapshot`, `headings`, `passport-read`, `passport-write`, `fastpath`, `apply`, and `validate`. Every subcommand reads and writes JSON and returns a non-zero status with a typed error when it cannot proceed.
- `snapshot` records target repo toplevel, common dir, identity digest, root commit, branch, HEAD, HEAD tree, base ladder result, merge base, changed paths from `git diff --name-status -M`, dirty and untracked paths, design-corpus changes, and the plan digest.
- `headings` returns only raw heading and unit ranges, visible IDs, and per-section digests. The semantic claim index belongs to U3.
- `passport-read` and `passport-write` validate the schema, key by repository identity and repo-relative plan path, and never treat the passport as authority. The post-run digest and plan-dirty flag support the uncommitted-rebase fast path.
- `fastpath` requires a matching digest, a clean `plan_commit`, `base.ancestor` true, no `diverged_base`, no changed paths in the read or write set, no design-corpus change, no intersecting dirty or untracked paths, and full coverage. A plan-dirty state is eligible only when its digest equals the post-run digest and HEAD matches.
- `apply` validates exact-once replacements inside the requested field and line span, accepts an expected plan digest and HEAD, preserves line endings and mode, writes through a temp file and atomic replace, recomputes digests, and returns a diff summary. It writes nothing when validation fails or when the expected digest or HEAD has moved.
- `probe_runner.py` implements the closed grounding grammar, returns `pass`, `fail`, or `unknown` per probe, rejects unknown ops, path traversal, symlinks outside the repo, shell metacharacters, network commands, and timeouts, and supports `--list` without executing. `config_key_present` handles dotted JSON/TOML keys and top-level YAML only.
- The helper imports nothing from the versioned CE cache; small functions may be adapted, not imported.

**Execution note:** Start with the failing tests for the helper and probe runner. This unit is the deterministic base for every later unit.

**Test scenarios:**
- Heading map: `##`/`###` headings, `### U3.` unit range, fenced code ignored, path with spaces.
- Digest: exact bytes, per-section change, CRLF caveat, unchanged file stable.
- Repo identity: same repo in two worktrees resolves one identity; a clone differs; a repo with no commits falls back to the common-dir path.
- Base ladder: `plan_commit` blob match, `plan_commit_dirty`, bounded `reconstructed`, `assumed_head`, `unknown`, shallow clone, non-ancestor merge base.
- Changed paths: rename `R100 old new`, delete-plus-add, dirty path, untracked path, design-corpus change, plan file excluded.
- Atomic apply: exact-once validation, field/span scope, failure writes nothing, expected digest or HEAD mismatch writes nothing, mode and line endings preserved, diff summary names only intended hunks.
- Probe runner: each op, config JSON/TOML/YAML, unknown op, shell metacharacters, absolute path outside repo, symlink escape, network command, timeout, output cap, duplicate fingerprint.
- No-git workspace: snapshot returns a survey, `current` is refused.

**Verification:** `python3 -m unittest discover -s skills/rebase-plan/scripts/tests -v` passes; `python3 -m compileall -q skills/rebase-plan/scripts` succeeds.

### U2. Intake, target repo, passport, and fast path

**Goal:** Wire intake and the fast path: parse a path, paste, or no argument; resolve the target repo from the session or `--repo`; materialize a pasted or foreign plan inside it; load, validate, or rebuild the passport; resolve the base; and return `current` only when the proven fast path holds.

**Requirements:** R1, R2, R6, R7, R15, R16, R17, R18, R20.

**Dependencies:** U1.

**Files:**
- `skills/rebase-plan/SKILL.md`
- `skills/rebase-plan/references/input.md`
- `skills/rebase-plan/references/passport.md`
- `commands/rebase-plan.md`
- `skills/rebase-plan/scripts/tests/test_intake.py`

**Approach:**
- The command body loads the skill by ID and passes `$ARGUMENTS`; it sets `subagent: false` and uses no shell block.
- Target repo resolution: use the session cwd or an explicit `--repo` first. A plan path outside the target is treated as content and materialized inside the target. Do not analyze the plan's own worktree.
- Input resolution: an existing path wins; multi-line content is captured with a SHA-256, classified for completeness and format, and materialized with exclusive creation at `<root>/plans/<date>-<slug>.md|html` or a user-named path. A collision gets a numeric suffix; replacing an existing user-named path needs consent and a backup. A paste is truncated when frontmatter delimiters are unbalanced, a fenced block is unclosed, or the final section is incomplete; it is refused rather than materialized.
- If there is no git repo, run a survey, store the passport in the run scratch, and never claim `current`.
- Check `git check-ignore -q .context/compound-engineering/rebase/`. When it is not ignored, use the run scratch and report that the cache is not persistent; never edit `.gitignore` silently.
- Load the passport by `(repo identity, repo-relative plan path)`, fall back to a unique content digest, validate the schema, and rebuild on corruption or mismatch. Re-derive the claim index and read and write sets before any fast-path decision.
- Classify a Product Contract with no Implementation Units as requirements-only: fact-check it, do not add a Verification Contract, and return `needs_enrichment` with `/ce-plan`.

**Execution note:** Keep `SKILL.md` a short router. Move the passport schema and input rules into references so the always-loaded body stays compact.

**Test scenarios:**
- Path with spaces and quoted argument; plan in another worktree; explicit `--repo`.
- No argument with zero, one, and multiple candidate plans.
- Pasted markdown and pasted HTML materialize at a persistent path; collision gets a suffix; unbalanced frontmatter, an unclosed fence, or an incomplete final section is refused.
- No-git workspace: survey, no `current`.
- Sidecar missing, corrupt, stale digest, from another worktree, and with a broadened read set that no longer matches the plan.
- Git-ignore present and absent; absent falls back to scratch and reports it.
- Fast path with no commits, with a commit outside the sets, with a dirty file in the set, with a design-corpus change, with a diverged base, and with a reconstructed or assumed base.
- Second identical run after a clean rebase, both committed and uncommitted, returns `current` with no agent dispatch.
- Requirements-only plan returns `needs_enrichment` and `/ce-plan`.

**Verification:** Intake and passport tests pass; a manual run in a temporary repo shows `current` only with a clean proven base.

### U3. Section map, claim index, and markdown rewrite

**Goal:** Build the semantic section map and claim index, extract locators and facts with field and line spans, mirror command-expressible verification probes, auto-update direct locator facts, apply edits atomically, update the passport, and enforce the intent guard.

**Requirements:** R3, R4, R5, R8, R10, R11, R12, R16, R20, R21.

**Dependencies:** U1, U2.

**Files:**
- `skills/rebase-plan/references/reconciliation.md`
- `skills/rebase-plan/references/markdown-rewrite.md`
- `skills/rebase-plan/references/probes.md`
- `skills/rebase-plan/scripts/rebase_state.py`
- `skills/rebase-plan/scripts/tests/test_reconcile.py`
- `skills/rebase-plan/scripts/tests/fixtures/`

**Approach:**
- Build the semantic section map and claim index from headings, unit `Files`, `Approach`, `Verification`, KTDs, and the Product Contract. Exclude `Sources / Research` and machine-local citations from the claim index; they are provenance.
- Each claim records its section, field, line span, owning R/U/KTD/AE ID, and section hash. Extract at most 8–12 probes and 60 claims, prioritizing write-set paths, unit `Files`, and Verification Contract commands. A truncated claim set cannot be `current`; it is `rebased` with a caveat or `blocked`.
- Run grounding probes read-only. Mirror only exact, repo-relative command or check lines into the Verification Contract, deduplicated against existing lines; never mirror a failed or unknown probe as expected-to-pass. Do not add a new probe ID namespace.
- Auto-update only direct locator and fact evidence within the recorded field and span. Surface intent and design conflicts; a unit-affecting change ends `needs_enrichment` and routes to `ce-plan`.
- Use the U1 atomic apply with a JSON edit list. After writing, run a deterministic path and symbol sweep for unindexed tokens; report them. Verify the diff contains only intended hunks; on formatter churn, restore and report. Back up an untracked or dirty plan to the run scratch before applying.

**Execution note:** Implement the semantic map and claim index before the rewrite; the field and span are the wayfinding contract every later read depends on.

**Test scenarios:**
- Moved path in a U3 `Files` field updates every reference in that field; a code-example occurrence is not touched; other sections are not read or rewritten; per-section digest changes only for U3.
- Unique rename updates; ambiguous delete or multiple candidates blocks.
- Signature change is a scoped conflict unless the plan cited it only as a locator.
- Duplicate verification command is reused; a changed command updates the existing line; a failed probe is not mirrored.
- Intent change requires sign-off; a unit-affecting change routes to `ce-plan`.
- A `/tmp` or CE-cache path in Sources does not enter the claim index and cannot block `current`.
- Truncated claim set is not `current`; unindexed path or symbol tokens are reported.
- Formatter churn is detected and either restored or reported; only intended hunks survive.
- Concurrent edit between read and write blocks and leaves the plan unchanged.

**Verification:** Reconcile tests pass; fixture diffs contain only intended hunks; the plan's IDs are unchanged.

### U4. Evidence pass, judgment, and handoff

**Goal:** Compute the inline git and design preflight, dispatch three parallel evidence roles through the permissioned agent, re-verify mechanical claims, reconcile the reports, handle failures and coverage, run the handoff gate and partial-landing check, and print the change ledger with the exact `ce-work` command.

**Requirements:** R4, R5, R7, R8, R9, R10, R12, R13, R14, R19, R21.

**Dependencies:** U2, U3.

**Files:**
- `skills/rebase-plan/SKILL.md`
- `skills/rebase-plan/references/agents/locator.md`
- `skills/rebase-plan/references/agents/write-set.md`
- `skills/rebase-plan/references/agents/design-anchor.md`
- `skills/rebase-plan/references/evidence-schema.json`
- `skills/rebase-plan/references/handoff.md`
- `skills/rebase-plan/scripts/tests/test_handoff.py`

**Approach:**
- Inline preflight: target repo identity, base, merge base, changed paths, dirty and untracked paths, design-corpus changes, section map, claim index, and pinned HEAD. This is the only source the agents receive.
- Dispatch three evidence roles in one batch through the `rebase-evidence` agent with a bounded packet and a strict JSON return keyed by `claim_id`. The agent denies edits, webfetch, websearch, and external directories, and allows only read-only shell. Snapshot `git status` before and after; abort and report if it changed. Use the cheap extraction model for locators and write-set, inherit for design.
- Re-run the matching typed probe for every mechanical claim an agent returns before recording it verified. Reconcile by claim ID; direct evidence outranks inferred; a contradiction triggers one re-probe and then a block with both pieces of evidence. A material category owns at least one claim that could change a locator, write-set path, design anchor, or Verification Contract line; its failure blocks, while a category with no such claim may fail with a coverage caveat. Enforce per-agent and total-evidence deadlines.
- Scoped questions are one at a time; up to three are asked, and any remaining conflicts are returned as one docket. Each names the plan ID, evidence, recommendation, and consequence. Apply only the exact approved text; a unit-affecting change routes to `ce-plan`.
- Handoff gate: required sections, launch-blocking questions, dependency acyclicity, change ledger, and partial-landing confirmation. It consumes passport coverage rather than re-resolving commands or files. When any write-set path changed since the base, list the paths and require the user to confirm none of the affected units landed; without confirmation, end `blocked`.
- Print state, base quality, coverage, changed IDs, conflicts, evidence pointers, passport id, plan digest, and the exact absolute `ce-work` command only for a proven base with full coverage. Mention `ce-doc-review` as optional. Do not auto-invoke either; if `ce-work` is unavailable, print the fallback prompt.

**Execution note:** The agents are read-only; the orchestrator is the only writer. Do not let a failed agent disappear behind a green status.

**Test scenarios:**
- One agent fails or times out: non-material coverage caveat and no `ce-work` command; material conflict blocks with unchecked IDs.
- Two agents contradict: one re-probe, then block with both evidence records.
- An agent returns a `verified` path that the typed probe refutes: the claim is not recorded verified; the contradiction surfaces.
- Design conflict: no write, `blocked`, KTD and architecture evidence named.
- Handoff gate fails on a missing section, an unresolved question, or a dependency cycle: no `ce-work` command.
- A reconstructed base or partial coverage: `rebased`, no `ce-work` command.
- Write-set path changed since base: partial-landing confirmation required; refusal blocks.
- `ce-work` unavailable: fallback prompt loads the skill.
- User says "rebase and implement": the skill still prints the command and does not auto-invoke.
- Fast path: zero agent dispatches and no plan write.

**Verification:** Handoff tests pass; agent reports are strict JSON; `git status` is unchanged after the agent batch; mechanical claims are re-probed.

### U5. HTML anchor gate, permissioned agent, global install, and documentation

**Goal:** Add HTML support behind the stable-anchor gate, install the skill, permissioned agent, and command globally with a reversible manifest, and document usage, states, safety, and troubleshooting.

**Requirements:** R15, R17, R22.

**Dependencies:** U3, U4.

**Files:**
- `skills/rebase-plan/references/html-rewrite.md`
- `skills/rebase-plan/scripts/install-global.sh`
- `skills/rebase-plan/SKILL.md`
- `agents/rebase-evidence.md`
- `commands/rebase-plan.md`
- `README.md`
- `skills/rebase-plan/scripts/tests/test_html.py`
- `skills/rebase-plan/scripts/tests/test_install.py`

**Approach:**
- Detect the CE HTML section anchors and visible IDs. Patch by exact-text replacement inside those anchors, preserving CSS, scripts, navigation, metadata, and the composition footer. If anchors are missing, duplicated, or a locator is split across tags, classify `html_unstructured`, produce a read-only fact-check, and end `blocked` with a report naming `/ce-plan` as the recovery route and `ce-doc-review` as optional.
- `agents/rebase-evidence.md` defines a subagent with edit, webfetch, websearch, and external-directory permissions denied, and a read-only shell allowlist. The three evidence roles use it.
- `install-global.sh` supports `--check`, `--install`, and `--uninstall`; it writes a manifest, refuses to overwrite unmanaged destinations, and links or copies the skill, agent, and command into `~/.config/opencode/`. It does not edit `opencode.json`. It warns when a project-local skill with the same ID shadows the global one.
- `README.md` covers invocation, the four states, base quality and coverage, the passport location, probe safety, the no-auto-`ce-work` boundary, installation, uninstallation, and troubleshooting.
- The skill frontmatter sets `metadata.opencode/autoinvoke: false`; the command sets `subagent: false`.

**Execution note:** Land markdown end-to-end first. The permissioned agent and HTML gate must fail closed.

**Test scenarios:**
- HTML with anchors: moved path updates; anchors, IDs, CSS, and footer unchanged.
- HTML without anchors: no rewrite, `blocked`, report names `/ce-plan`.
- Locator split across tags: uneditable, surfaced, no partial rewrite.
- Permissioned agent: edit, webfetch, websearch, and external-directory requests are denied; allowed shell is read-only.
- Install check, install, and uninstall in a temporary HOME; manifest prevents overwriting an unmanaged skill; uninstall removes only matching files.
- Project-local shadow skill is detected and warned about.
- README covers each state and the no-auto-invoke boundary.

**Verification:** HTML fixture tests pass; `bash skills/rebase-plan/scripts/install-global.sh --check` passes; a manual `opencode` command load shows the skill and agent.

---

## Verification Contract

| Gate | Command or check | Applies to |
|---|---|---|
| Unit tests | `python3 -m unittest discover -s skills/rebase-plan/scripts/tests -v` | U1–U5 |
| Syntax | `python3 -m compileall -q skills/rebase-plan/scripts` | U1–U5 |
| Global install | `bash skills/rebase-plan/scripts/install-global.sh --check` | U5 |
| Markdown smoke | Run `/rebase-plan` on a temporary repo with a moved path and a stale command; expect `rebased` and the exact `ce-work` command | U2–U4 |
| Fast-path smoke | Run twice with no changes; expect `current` and zero agent dispatches, including after an uncommitted first rebase | U2, U4 |
| Partial-evidence smoke | Simulate a design-agent failure; expect `rebased` with a caveat and no `ce-work` command | U4 |
| Blocked smoke | Run against a plan with an unresolved KTD conflict; expect `blocked`, no plan write, no `ce-work` | U3, U4 |
| Requirements-only smoke | Run against a Product Contract with no units; expect `needs_enrichment` and `/ce-plan` | U2 |
| Base reconstruction | A pasted plan with a matching historical commit resolves `reconstructed`; a plan with no match surveys | U1, U2 |
| Ownership safety | Paste collision gets a suffix; install refuses an unmanaged destination; uninstall removes only manifest files | U2, U5 |
| Agent safety | Probe rejection tests cover unknown ops, shell metacharacters, path traversal, symlink escape, network commands, and timeouts; the permissioned agent denies edits, webfetch, websearch, and external directories | U1, U4, U5 |
| No process metadata | Scan the final plan for `status:`, `rebased:`, `rebase_base:`, `last_rebased:`, and a Rebase section; expect none | U3–U5 |
| No auto-invoke | Inspect the handoff tests and skill text; expect a printed command and no `skill` call for `ce-work` | U4 |

The smoke rows run after U5 installs the global command; before install, invoke the skill directly. The verification suite creates temporary git repos because the project workspace has none. It must not require network access, PyYAML, jsonschema, BeautifulSoup, or Node packages.

---

## Definition of Done

- All five units are complete, dependency-ordered, and their files exist at the paths above.
- The unit tests, syntax check, install check, and all smoke scenarios pass.
- A clean run on a temporary repo updates only the stale locators and facts, preserves stable IDs, and prints the exact `/ce-work "<absolute path>"` command.
- A second run with no intervening change, including after an uncommitted rebase, returns `current` with no evidence agents and no plan write.
- A run with an unresolved design or intent conflict returns `blocked`, writes nothing, and names the affected IDs and evidence.
- A reconstructed or partial run returns `rebased`, prints no `ce-work` command, and names the unchecked claims.
- A requirements-only plan returns `needs_enrichment`, gains no implementation sections, and prints `/ce-plan`.
- The passport is written under `.context/compound-engineering/rebase/` and is git-ignored, or it falls back to the run scratch with a report; it never appears inside the plan.
- The plan contains no `status`, `rebased`, `rebase_base`, `last_rebased`, or Rebase section.
- The global command loads the skill by ID; `autoinvoke` is false; the skill does not auto-invoke `ce-work`.
- The `rebase-evidence` agent is installed and denies edit, webfetch, websearch, and external directories; the evidence roles use it.
- The README documents invocation, states, base quality, coverage, probe safety, installation, uninstallation, and the no-auto-`ce-work` boundary.
- Abandoned experiments, temporary repos, and scratch files are removed; no generated probe or test artifact is left in the project.

---

## Risks & Dependencies

- **No git repo in the current workspace.** Tests create temporary repos; the skill's no-git path is survey-only and never `current`.
- **Permissioned agent unavailable.** The run blocks rather than falling back to a shell-capable `explore` agent.
- **Probe injection.** A plan from another session is untrusted. Typed ops, no shell strings, no network, path boundaries, timeouts, and output caps are the mitigation.
- **Passport tampering or staleness.** The passport is a cache; the plan wins, schema validation runs on read, the claim index and sets are re-derived, and the digest guard blocks a concurrent write.
- **Second-run ambiguity.** An uncommitted rebase is accepted only when the plan digest and HEAD match the passport's post-run record; any other dirty state is targeted, not `current`.
- **Partial landing.** v1 blocks rather than tombstoning units; changed write-set paths require a pre-handoff confirmation.
- **Formatter churn.** OpenCode may format after edits. The atomic script writes bytes directly and returns a diff; churn is restored or reported.
- **HTML anchorless plans.** Fail closed with a read-only report instead of regex surgery.
- **Global install.** The install script writes outside the repo; it is reversible, manifest-backed, refuses unmanaged destinations, and does not edit OpenCode config.
- **CE plugin updates.** The helper adapts small functions but never imports from the versioned CE cache.

---

## Alternatives Considered

- **In-plan passport.** Rejected: CE forbids engineering-process metadata inside the plan (`plan-sections.md:449–451`); all run state lives in the sidecar.
- **Digest-keyed passport.** Rejected: a plan edit or `ce-plan` enrichment would orphan the base and probe history. The passport is keyed by target repo identity and repo-relative path with section digests.
- **Four parallel evidence agents.** Rejected: locator, write-set, and design checks depend on the base and changed-path set. Git ancestry is an inline preflight; three roles run in parallel.
- **Stateless grounding diff.** Rejected: it re-derives every run and cannot distinguish a moved target from a claim that was never true.
- **Replayable unit deltas.** Deferred: it requires strong implementation units and is a later extension for full plans.
- **Running tests and builds during the rebase.** Rejected: they mutate caches, artifacts, and databases. They are mirrored as execution-time verification, not run here.
- **Auto-invoking `ce-work`.** Rejected: the product boundary is a printed command; the user decides when execution starts.
- **Full HTML rewrite.** Rejected: source-text regex surgery can drop structure. HTML is patched only through stable anchors.
- **Exhaustive anchor reconstruction.** Deferred: v1 searches only commits touching the plan path, with a bounded candidate set.

---

## Documentation / Operational Notes

- `README.md` is the operator entry point: install, uninstall, invocation, states, base quality, coverage, sidecar location, probe safety, limitations, and troubleshooting.
- `SKILL.md` is a router; each phase names the reference it must read before acting. Keep it compact.
- The command body loads the skill by ID and passes `$ARGUMENTS`; it does not interpolate the plan path into a shell block.
- The sidecar is machine-local. When the target repo does not ignore `.context/compound-engineering/rebase/`, the skill uses the run scratch and reports the fallback.
- The skill performs no branch, commit, or code operation. `ce-work` owns implementation.

---

## Sources / Research

- `docs/plans/2026-12-02-1131-feat-rebase-plan-skill-plan.md` — the originating requirements-only unified plan, enriched in place.
- `ce-plan/references/plan-sections.md` — unified plan contract; section registry; Verification Contract; stable IDs; no process metadata.
- `ce-plan/references/resume.md` — requirements-only plans are enrichment inputs, not resume targets.
- `ce-work/references/input-triage.md` — material prerequisite verification and blocker behavior.
- `ce-doc-review/SKILL.md` — document review does not establish repo truth; unreadable paths stop dispatch.
- `ce-handoff/SKILL.md` — current verified state is authoritative; pasted sources are valid; do not force a resume.
- `ce-compound-refresh/references/classify.md` — descriptive drift versus implementation conflict; unverifiable is not false.
- OpenCode docs: skills, commands, agents, tools, and permissions (global discovery, `$ARGUMENTS`, `subagent: false`, per-dispatch model, `explore`, `question`, formatter behavior).
- Machine-local research dossiers: `/tmp/compound-engineering-501/ce-plan-research/c256ee53/repo-research.md`, `agent-native.md`, and `spec-flow.md`.
- Machine-local ideation artifact: `/tmp/compound-engineering-501/ce-ideate/97181789/2026-12-02-rebase-plan-skill-ideation.html`.
- External patterns: Spec Kit's approved-drift reconcile, living-plan reconciliation, artgraph's which-side-moved hashing, and the git rebase model of replaying a delta onto a new base.
