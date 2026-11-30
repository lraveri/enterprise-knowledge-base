# Phase 0: setup

Ask the owner only for what you cannot infer:

- project title and a short ID;
- language of the documents (default English);
- who can read the repository, and whether the input is confidential;
- whether a system design is needed, or the change is small enough to go from assumptions to spec;
- constraints already decided (language, platform, accounts and environments that may be used and how).

Then:

1. Copy `assets/meta.yaml` to `specs/meta.yaml` and fill it in. Record each decision under `decisions` as soon as the owner takes it.
2. Create or extend `AGENTS.md` from `assets/AGENTS.md`, so that any later agent session follows the same process. Do not overwrite existing instructions.
3. Keep confidential input in a gitignored folder.
4. Agree on coding standards before phase 6 at the latest, in `CODING_STANDARDS.md`: toolchain, structure, typing, persistence, logging, errors, testing, definition of done. Adding them after the code exists costs a refactor with its own tasks.
