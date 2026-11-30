# Enterprise knowledge base for AI agents

## The problem

A global company keeps its knowledge in many systems, owned by different departments and changing every day. AI agents need that knowledge to be **accurate, current and authorized at the moment they act**.

This repository contains the design of a production system that solves this, and a proof of concept (POC): an HR assistant that answers employees' questions about company policies. The PDF document explains both.

## Build the PDF

Requires [tectonic](https://tectonic-typesetting.github.io/). The first build downloads the LaTeX packages, so it needs a network connection.

```bash
make -C report pdf
```

The document is written to `report/output/main.pdf`.

## Run the demo

Requirements: Docker with Compose and [uv](https://docs.astral.sh/uv/). Run every command from the repository root.

### 1. Set up (once)

```bash
docker compose up -d --wait
```

```bash
uv sync
```

```bash
cp .env.example .env
```

### 2. Choose the provider

The provider is set by `PROVIDER` in `.env`.

| Value | Needs AWS | What you get |
|-------|-----------|--------------|
| `fake` (default in `.env.example`) | No | Shows permissions, sync and deletion. Answers are raw excerpts and may be off topic. |
| `bedrock` | Yes | Real answers from Claude, with embeddings and reranking from Cohere on Amazon Bedrock. |

For `bedrock`, also set `AWS_PROFILE` and `AWS_REGION` in `.env` to a profile and region with access to `cohere.embed-multilingual-v3`, `cohere.rerank-v3-5:0` and Claude Sonnet 5.5. With AWS SSO, log in first:

```bash
aws sso login --profile <your-profile>
```

### 3. Run

> **Warning:** the demo deletes all data in the local knowledge base. The files in `data/sources` are not modified.

```bash
./scripts/demo.sh
```

The script asks questions as different employees, changes a copy of the sources, syncs and asks again. Check the `Sources:` list under each answer: it shows which policies were used.

| Step | What happens | Expected result |
|------|--------------|-----------------|
| 1 | Reset and sync | No errors |
| 2, 3 | An Italian and a Canadian employee ask about parental leave | Each gets the policy of their country |
| 4 | An engineer asks about salary bands | The restricted policy is not among the sources |
| 5 | The engineer joins the People team | The salary bands are now visible |
| 6 | The remote work policy changes from 30 to 40 days | The answer uses the new text |
| 7 | A restricted policy is opened to another group | A user who could not see it now can |
| 8 | The remote work policy is deleted | It is no longer among the sources |
| 9 | `kb status` | Freshness of each source |
| 10 | Sync from the original sources | The knowledge base is back to normal |

A recorded run with Bedrock is in [`docs/demo-output.txt`](docs/demo-output.txt).

## Ask your own questions

Create the schema and load the sources:

```bash
uv run kb db upgrade
```

```bash
uv run kb sync
```

```bash
uv run kb ask --user giulia.rossi@example.com "How many weeks of parental leave do I get?"
```

After changing `PROVIDER`, reload the knowledge base (this deletes the local data):

```bash
uv run kb reset --yes && uv run kb sync
```

### Sample employees

Use one of these addresses with `--user` to ask as that employee:

| Email | Who | Notes |
|-------|-----|-------|
| `giulia.rossi@example.com` | Italy, engineering | Ordinary employee |
| `marco.bianchi@example.com` | Italy, People team | Can read salary bands |
| `lucia.fernandez@example.com` | Spain, sales | Manager |
| `emma.tremblay@example.com` | Canada, product | |
| `noah.smith@example.com` | United States, finance | Manager |
| `olivia.johnson@example.com` | United States | Contractor |
| `luca.ferri@example.com` | Italy | Deactivated: gets nothing |

## Commands

| Command | What it does |
|---------|--------------|
| `kb db upgrade` | Applies pending database migrations |
| `kb sync [--watch --interval 30]` | One sync cycle, or a loop |
| `kb ask --user EMAIL "QUESTION"` | Asks the assistant as that employee |
| `kb serve [--user EMAIL]` | Runs the MCP server on stdio (identity from `USER_EMAIL` by default) |
| `kb status` | Freshness of each source and number of chunks |
| `kb reembed` | Rebuilds every chunk and embedding from the stored policies, without reading the sources |
| `kb eval [--answers] [--output FILE]` | Evaluates on the golden set; fails on any permission leak |
| `kb reset --yes` | Deletes all knowledge base data |

Run them with `uv run`.

### Use it from another MCP client

```json
{
  "mcpServers": {
    "kb-hr-policies": {
      "command": "uv",
      "args": ["--directory", "/path/to/this/repo", "run", "kb", "serve"],
      "env": { "USER_EMAIL": "giulia.rossi@example.com" }
    }
  }
}
```

## Tests and checks

Tests that need neither the database nor AWS:

```bash
uv run pytest -m "not integration and not e2e"
```

The whole suite needs the Compose database:

```bash
uv run pytest --cov=kb
```

The smoke test on Bedrock needs AWS credentials:

```bash
uv run pytest -m e2e
```

Lint, format and types:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

To run the same checks on every commit, install the pre-commit hook once:

```bash
uv run pre-commit install
```

## Evaluation

The evaluation asks the questions in [`eval/golden.yaml`](eval/golden.yaml), each as a given employee, and checks which policies come back. Use `PROVIDER=bedrock` for meaningful quality numbers; with `fake`, retrieval only matches words.

The knowledge base must be in sync with the original sources:

```bash
uv run kb sync
```

```bash
uv run kb eval
```

To also let the agent answer and have Claude judge whether each answer is supported (slower, and billed with `bedrock`):

```bash
uv run kb eval --answers --output eval/results/bedrock-answers.json
```

This overwrites the report stored in the repository.

| Metric | Meaning |
|--------|---------|
| `recall@5` | Share of the expected policies found in the top 5 results |
| `hit@1` | The first result is an expected policy |
| `leaks` | Policies the employee must never see, found in the top 20; must be 0 |
| `validity_errors` | Policies not currently in force, found in the top 20 |
| `groundedness` | With `--answers` only: indicative score given by Claude |

The command exits with code 1 only on a permission leak. Check the other metrics in the output.

## Project structure

```text
report/         LaTeX source of the PDF document
specs/          problem, assumptions, system design, POC spec, tasks
docs/           architecture diagram, recorded demo output
src/kb/         the POC code, one package per feature: ingestion, authorization, retrieval,
                storage, providers; entry points mcp, cli, evaluation
data/sources/   synthetic policies and employee directory
eval/           golden set and evaluation results
scripts/        guided demo, directory generator
tests/          tests, one folder per feature, plus architecture and end-to-end tests
```

Python code follows [`CODING_STANDARDS.md`](CODING_STANDARDS.md).
