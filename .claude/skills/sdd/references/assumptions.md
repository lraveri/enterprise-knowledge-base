# Phase 2: assumptions.md

Goal: close every open question with an explicit, challengeable assumption.

## Structure

Open with the ID convention and the confidence levels:

- **High**: standard in this context, or directly implied by the problem.
- **Medium**: a reasonable default that a stakeholder could plausibly contradict.
- **Low**: a deliberate bet to validate before implementation.

Then one section per theme (scale, platform, data, security, compliance, scope, interfaces, whatever fits):

```markdown
| ID | Assumption | Rationale | Closes | Conf. | If wrong |
```

## Quality bar

- Put numbers where the problem has none: sizes, rates, latency, freshness. A range is fine.
- "If wrong" says what changes in the design. It is how the owner decides where to spend attention.
- Pick a scale that can be defended, not the largest imaginable.
- Every `OQ-n` appears in some `Closes` cell.
- Assumptions describe the real context. Do not weaken them to make the first build easier.
