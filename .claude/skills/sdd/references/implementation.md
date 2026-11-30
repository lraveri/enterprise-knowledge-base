# Phases 6 and 7: implementation, testing, review

## Loop per task

1. Read the spec sections the task cites.
2. Write the tests for its acceptance criteria.
3. Write the code, following `CODING_STANDARDS.md` and `AGENTS.md`.
4. Run lint, type check and the full suite.
5. Update the progress log and the matrix.

In the log, record what was built, what was checked, and every **change from the spec** with its reason. Update the spec too if behavior differs.

## Testing

- Exercise real dependencies where practical; fake only what needs credentials, money or shared environments.
- Add fault-injection tests for the consistency and safety guarantees.
- Run the real external services at least once and record the results with the date.
- A surprising metric is a suspect measurement first: read the individual cases before tuning anything.
- Check the main flow end to end from a clean state, and record the run.

## Review

- Every acceptance criterion names the test or recorded run that proves it. No proof, not passed.
- Run a code review over the whole package (`code-review`, `adversarial-reviewer` or another review skill if installed). Fix findings with regression tests, or explain why not.
- Re-read the design for consistency with what was built.
- Write or update the README (setup, usage, tests, known limits) and verify it from a clean checkout.

Report failures and skipped steps as they are.
