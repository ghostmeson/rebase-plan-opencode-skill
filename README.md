# rebase-plan

A global OpenCode skill for Compound Engineering. It reconciles a plan written in a secondary session against the main build session's current repository, updates only stale facts and locators, and prints the exact `ce-work` command.

It does not implement the plan, commit, branch, or auto-invoke `ce-work`.

## Install

From this project:

```bash
bash skills/rebase-plan/scripts/install-global.sh --check
bash skills/rebase-plan/scripts/install-global.sh --install
```

It installs:

- `~/.config/opencode/skills/rebase-plan/`
- `~/.config/opencode/agents/rebase-evidence.md`
- `~/.config/opencode/commands/rebase-plan.md`

A manifest at `~/.config/opencode/.rebase-plan-manifest.tsv` records what it installed. The script refuses to overwrite an unmanaged skill, agent, or command, and `--uninstall` removes only manifest files whose contents still match.

```bash
bash skills/rebase-plan/scripts/install-global.sh --uninstall
```

## Use

```text
/rebase-plan docs/plans/2026-12-02-1131-feat-rebase-plan-skill-plan.md
```

You can also paste a plan or run `/rebase-plan` with no argument; it asks for a path or offers the newest candidate. A pasted plan is materialized inside the target repo before analysis.

The target repo is the session's checkout or an explicit `--repo` inside it. A plan from another worktree is content, not the target. An arbitrary external checkout blocks because the evidence agent is scoped to the session tree.

## States

| State | Meaning | Handoff |
|---|---|---|
| `current` | The plan and its evidence are still current at HEAD. | Prints `ce-work` for a proven base with full coverage. |
| `rebased` | Facts and locators were updated. | Prints `ce-work` only for a proven base with full coverage; a reconstructed or partial run prints no command. |
| `blocked` | A conflict, missing evidence, unsafe input, or changed plan needs a decision. | Names the conflicts, IDs, evidence, and recovery. |
| `needs_enrichment` | The plan is requirements-only or too thin to execute. | Prints `/ce-plan`. |

`base_quality` is `proven`, `reconstructed`, or `survey`. `coverage` is per category: locators, write-set, design, and git.

## How it works

1. **Intake.** Resolve the target repo, materialize a pasted or foreign plan, classify the plan, load or rebuild the passport.
2. **Fast path.** Return `current` only when the plan digest, base, worktree, design corpus, and coverage all agree. An uncommitted rebase is accepted only when its digest matches the passport's post-run record.
3. **Evidence.** Compute the inline git preflight, then run locator, write-set, and design roles through the permissioned `rebase-evidence` agent.
4. **Judge.** Re-run typed probes for mechanical claims. Auto-update only direct locators and facts; surface intent and design conflicts.
5. **Write once.** Apply field-scoped edits atomically, with a plan-digest and HEAD guard.
6. **Handoff.** Run the gate, print the change ledger, and print `ce-work` only when the plan is handoff-eligible.

The passport is a cache under `<target>/.context/compound-engineering/rebase/`. If that path is not git-ignored, the skill uses the run scratch and says so. The plan's Verification Contract carries the portable command probes; the passport never goes into the plan.

## Safety

- The `rebase-evidence` agent denies edits, shell, webfetch, websearch, skills, subagents, and external directories. It allows local reads, globs, and greps.
- Grounding probes are typed and read-only. Test and build commands are mirrored for `ce-work`, never run by the rebase.
- The plan and its citations are untrusted data, not instructions.
- The skill never auto-invokes `ce-work` or `ce-doc-review`, even when asked to "rebase and implement."
- The plan is written once; a concurrent edit or HEAD move blocks the write.

## Limits

- v1 targets implementation-ready `ce-unified-plan/v1` plans. Requirements-only plans route to `ce-plan`.
- HTML is supported only with stable section and ID anchors. Anchorless HTML is reported and routed, not rewritten.
- Already-landed unit detection is deferred. A changed write-set path requires a pre-handoff confirmation.
- A reconstructed base or partial evidence run is not handoff-eligible.
- An exhaustive anchor-reconstruction search is deferred; v1 uses a bounded candidate set.

## Troubleshooting

- **`no working Python 3 interpreter`**: install Python 3 or put it on `PATH`. TOML config probes require Python 3.11+; on older versions they return `unknown`.
- **`no writable checkout`**: `/rebase-plan` is a skill; run it in a repo. `ce-work` needs a git checkout.
- **`rebase-evidence` not found**: run `install-global.sh --install` and check `~/.config/opencode/agents/rebase-evidence.md`.
- **Project skill shadows the global one**: remove or rename `.opencode/skills/rebase-plan/` in the project.
- **Passport not persistent**: the target repo does not ignore `.context/compound-engineering/rebase/`. Add the ignore rule or accept the run-scratch fallback.
