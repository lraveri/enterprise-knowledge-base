# Phase 3: system-design.md

Goal: the system as it should run, at the assumed scale and constraints. Cite `A-nn`, `FR-n`, `QP-n` where they drive a choice.

## Structure

1. **Problem framing**
   1.1 What the system must guarantee, and which designs each guarantee rules out.
   1.2 Where we question the problem statement.
2. **Architecture overview**: the main planes, then a component table `| # | Component | Responsibility |` with IDs `C1…`. Processing steps get `T1…`.
3. **Diagrams**: system diagram with data flow and transformations, plus a sequence diagram for each critical flow (the main one, and the hardest one such as failure recovery). Provide Mermaid text; add a drawn diagram if useful and render it to check it.
4. **Thematic sections** following the requirements, for example: interfaces and contracts, data model, security, failure handling, operations and evolution.
5. **Technology choices**: `| Component | Choice | Why | Alternatives rejected |`, and build versus buy for the platform as a whole.
6. **Trade-offs**: `| Trade-off | We chose | We gave up | Why |`.
7. **Quality**: `| Dimension | Question | Key metric |`, how it is verified before release, how it is monitored in operation, and `| Signal | Automatic action | Human action |`.
8. **Risks**: `| Risk | Likelihood | Impact | Mitigation | Residual |`.

## Quality bar

- Every `FR-n` and `QP-n` is visibly answered.
- Describe failure, not only the happy path.
- Name the operational cost against the assumed team size.
- Do not claim a product capability you have not checked; mark it "to verify".
