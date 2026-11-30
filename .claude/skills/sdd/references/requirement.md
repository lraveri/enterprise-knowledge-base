# Phase 1: requirement.md

Goal: restate the problem so that what is **given** is separated from what is **open**. No assumptions and no solutions here.

## Structure

```markdown
# Problem: <title>

One line: what this document does, and that assumptions live in `assumptions.md`.

## 1. Context
Facts from the problem statement, and any examples of use it gives.

## 2. What the system must do
| ID | Requirement |        FR-n
| ID | Property | Meaning |  QP-n, the qualities the result must have

## 3. Scope of this project
What has to be delivered and the limits given.

## 4. Open questions
| ID | Question | Why it matters |   OQ-n
```

## How to find open questions

Look at every noun and adjective in the statement and ask what number, owner or boundary it lacks. "Fast" has no number. "Secure" has no threat. "Users" has no count or role. Usual areas: users and volumes, latency and availability, data and its lifecycle, identity and permissions, compliance, integrations, failure behavior, existing platform and team.

"Why it matters" names the design decision the answer drives. A question that drives nothing is dropped.
