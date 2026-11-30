# Agent instructions

This repository is developed with spec-driven development.

## Layout

- `specs/` holds the planning artefacts. They are the source of truth for code and documents.
- `specs/meta.yaml` tracks the status of each phase.

## Spec-driven workflow

Use the `sdd` skill for any work on the specs or on behavior they describe. It defines the phases, the approval gate and the traceability rules. The current status of each phase is in `specs/meta.yaml`.

## Conventions

- Write specs in <language>.
- Separate what is known from what is assumed.
- Every design choice records the alternatives considered and why they were rejected.
- Do not commit or push unless the project owner asks.
- Code follows `CODING_STANDARDS.md`.
