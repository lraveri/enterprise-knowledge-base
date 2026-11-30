# Agent instructions

This repository contains an enterprise knowledge base for AI agents (design and proof of concept), developed with spec-driven development.

## Layout

- `specs/` holds the planning artefacts. They are the source of truth for the report and for the POC code.
- `specs/meta.yaml` tracks the status of each phase.
- `report/` holds the LaTeX source of the PDF document. `report/header.local.tex` is an optional, gitignored header.
- `src/kb/` holds the POC code, organised by feature: `ingestion`, `authorization`, `retrieval`, `storage` and `providers`, with the entry points `mcp`, `cli` and `evaluation`, and the composition root `bootstrap.py`.
- `tests/` holds the tests, one folder per feature, with shared builders and helpers in `tests/support/`.
- `data/sources/` holds the synthetic policies and employee directory used by the POC.
- `eval/` holds the golden set and the evaluation results.
- `scripts/` holds the guided demo and the directory generator.
- `docs/` holds the architecture diagram and the recorded demo output.
- `resources/` holds background notes on external material. They are not specs, and nothing in them is an assumption of the design.
- `README.md` holds operating instructions only: the problem in brief, how to build the PDF, how to run the demo and the tests. Explanations belong in the report and the specs.
- `CODING_STANDARDS.md` holds the rules for Python code.
- `docker-compose.yml` starts PostgreSQL with pgvector; `.env.example` lists the settings.
- `.github/workflows/` holds the CI tests.
- `.claude/skills/` holds the agent skills used in this project.

## Spec-driven workflow

Use the `sdd` skill ([.claude/skills/sdd/SKILL.md](.claude/skills/sdd/SKILL.md)) for any work on the specs or on behavior they describe.

## Coding standards

All Python code must follow [CODING_STANDARDS.md](CODING_STANDARDS.md). Read it before writing or reviewing code.

## Conventions

- This repository is public: do not add personal or company names to tracked files.
- Write the report and specs in English.
- Separate what is known (given in the problem) from what is assumed. Never present an assumption as a fact.
- Every design choice records the alternatives considered and why they were rejected.
- No inline comments in the code. Short docstrings (one to three lines) are allowed on modules, classes and non-obvious functions, to explain what a component stands in for and why it behaves as it does. This exception is approved for this project because the code has to be well documented.
- Do not commit or add files to git unless the project owner asks.
- Work only on `main`: do not create or switch to other branches.
- Use [Conventional Commits](https://www.conventionalcommits.org/) (`type(scope): subject`) and keep commit messages concise.
