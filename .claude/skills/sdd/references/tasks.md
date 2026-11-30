# Phase 5: tasks.md

## Structure

```markdown
## Working rules
## 1. Task list
| ID | Task | Depends on | ACs | Definition of done |
## 2. Order and parallelism      (Mermaid graph, plus what can run in parallel)
## 3. Acceptance criteria matrix
| AC | Delivered by | Proved by (test or check) | Status |
## 4. Risks for the implementation
| Risk | Mitigation |
## 5. Progress log
| Task | Status | Notes |
```

## Working rules to state

- Tests come from the acceptance criteria and are written before the code.
- A task is done when its tests pass, lint is clean and the matrix is updated.
- Tests run without external credentials by default.
- What the agent may and may not touch in shared or cloud environments.

## Quality bar

- Start with a skeleton that runs; end with documentation and review tasks.
- Each task is small enough to review on its own and has a checkable definition of done.
- Every `AC-nn` has a task and a matrix row. Ranges like `AC-05–AC-08` are fine.
- Later changes append new tasks. Do not rewrite finished ones.
