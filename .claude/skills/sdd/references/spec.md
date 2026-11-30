# Phase 4: spec.md

Goal: what will be built now, precise enough to test. It may be the whole design, one release, one feature or a prototype.

## Structure

1. **Goal**: what this build has to show or deliver, in terms of the quality properties.
2. **Use cases**, with example inputs, including one that must be refused.
3. **Scope**: in scope `| Capability | Design counterpart |`; out of scope `| Not built | Reason |`.
4. **Simplifications**, only if the build takes shortcuts: `| ID | Simplification | Relaxes | Behavior it replaces |` (`S-nn` cites the `A-nn` it relaxes). Otherwise omit the section.
5. **Data**: formats, one example each, and the test cases the data must contain to make failures visible (edge, invalid, forbidden and outdated records).
6. **Architecture**: diagram, `| Module | Responsibility | Design component |`, storage schema.
7. **Behavior**: step by step for each flow, including errors and what happens when something is missing.
8. **Configuration**: `| Variable | Default | Meaning |`.
9. **Tooling**: `| Choice | Why |`, with rejected alternatives.
10. **Acceptance criteria**: `| ID | Criterion |`.
11. **Evaluation**, where quality is more than pass or fail: metrics and data used to measure them.
12. **Outputs**: what is delivered.
13. **Decisions on former open points**: `| ID | Question | Decision |`.

## Acceptance criteria

This is the section the code is written against, so make each one observable: a given situation, an action, a result that a test can assert. Include negative cases and failure injection ("if the second write fails, ..."). Say which criteria need real external services; the others should run without them.

Weak: "Permissions are respected."
Strong: "A user without role X gets the same response for a restricted record as for a nonexistent ID."
