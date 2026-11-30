---
name: sdd
description: Spec-driven development workflow that goes from a problem statement to tested code through approved documents (requirement, assumptions, system design, spec, tasks), with traceable IDs. Use it whenever the user wants to start a project or feature "spec first", turn a brief or problem statement into specs, write any of those documents, resume work in a specs/ folder, or change behavior already described there, even if they never say "SDD".
argument-hint: "[init|requirement|assumptions|design|spec|tasks|implement|review|status]"
---

# Spec-driven development

Each phase produces one document. The project owner approves it before the next phase starts, and code is written against the last document in the chain. The point is that decisions get made, and challenged, while they are still cheap to change.

## Where to start

1. Look for `specs/meta.yaml`. If it exists, read it and the documents marked `done`, then continue from the first phase that is not `done`. State which phase that is before working on it.
2. If it does not exist, run phase 0.
3. If the argument names a phase, go to it, but say so first if an earlier phase is not `done`.
4. `status` only reports the phase table and the traceability check. It changes nothing.

## Phases

| # | Phase | Output | `meta.yaml` key | Read before writing |
|---|-------|--------|-----------------|---------------------|
| 0 | Setup | `specs/`, `meta.yaml`, `AGENTS.md` | | `references/setup.md` |
| 1 | Requirement | `specs/requirement.md` | `requirements` | `references/requirement.md` |
| 2 | Assumptions | `specs/assumptions.md` | `assumptions` | `references/assumptions.md` |
| 3 | System design | `specs/system-design.md` | `system_design` | `references/system-design.md` |
| 4 | Spec | `specs/spec.md` | `spec` | `references/spec.md` |
| 5 | Task plan | `specs/tasks.md` | `task_planning` | `references/tasks.md` |
| 6 | Implementation | code and tests | `implementation` | `references/implementation.md` |
| 7 | Testing and review | updated matrix and log | `testing` | `references/implementation.md` |

Read only the reference for the phase you are in.

When the build is a proof of concept of a larger design, the spec is `specs/poc-spec.md` and its key is `poc_spec`. The POC code starts only after that spec is approved.

Deliverables beyond the code, such as an AI-SDLC write-up (how AI was used, part of phase 6) or a report built from the specs, get their own `meta.yaml` key (`ai_sdlc_writeup`, `report`) and follow the same gate.

## The gate

Status values: `todo`, `in_progress`, `review`, `done`, `not_applicable`.

- Set `in_progress` when you start a document and `review` when you hand it over.
- Only the owner's approval makes it `done`. Then, and not before, start the next phase.
- When you hand a document over, list the decisions the owner has to confirm, especially low-confidence assumptions and places where you disagree with the problem statement. A bare "please review" invites a rubber stamp.
- The owner may let you run several tasks or phases without stopping. Follow that for the scope they named, and keep the progress log current so the trail stays reviewable.
- Skip a phase by marking it `not_applicable` with the owner's agreement, for example no system design for a small feature.

## Traceability

IDs are what keep the documents consistent. Keep them stable: never renumber, retire an ID instead.

| Prefix | Meaning | Defined in | Must be referenced by |
|--------|---------|------------|-----------------------|
| `FR-n` | functional requirement | requirement | design |
| `QP-n` | quality property | requirement | design |
| `OQ-n` | open question | requirement | at least one assumption (`Closes`) |
| `A-nn` | assumption | assumptions | design, spec |
| `Cn` | component | system design | spec modules |
| `P-nn` | assumption that holds only for the proof of concept | assumptions | spec |
| `S-nn` | simplification, only if the build covers less than the design | spec | cites an `A-nn` or `P-nn` |
| `AC-nn` | acceptance criterion | spec | a task and a row of the matrix |
| `T-nn` | task | tasks | progress log |

When the system design is `not_applicable`, the spec addresses `FR-n` and `QP-n` directly.

After writing or changing a spec, run the check and fix what it reports:

```bash
python3 .claude/skills/sdd/scripts/check_traceability.py specs
```

It checks links between IDs, not whether the content is any good.

## Rules that hold in every phase

- **Known and assumed stay apart.** Facts given in the problem go in the requirement; everything you had to suppose gets an assumption ID. Never present an assumption as a fact, because the owner can only correct what they can see.
- **Every design choice records the alternatives and why they were rejected.**
- **Challenge the problem statement** where it is vague, contradictory or unrealistic, and write the challenge down.
- **The design is not bent to fit what will be built first.** If a first release, prototype or demo covers less, the spec declares each shortcut.
- **Verify facts about the environment** (library versions, service limits, what is actually installed) instead of relying on memory.
- **Changes go through the same chain.** When behavior changes after approval, update the affected spec, add tasks, then code. If implementation shows a spec was wrong, change the spec and record why.
- **No commits, publications or cloud resource changes** without an explicit request.
- **Keep private material private.** No secrets or personal data in tracked files, and ask before quoting confidential input in a repository that others can read.

Write documents in the language the owner chose in phase 0, and talk to them in theirs.
