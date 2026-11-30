# Coding standards

These rules apply to all Python code in `src/`, `tests/` and `scripts/`. They are binding for humans and agents. When a rule and existing code disagree, the rule wins and the code is a refactoring candidate.

## 1. Toolchain

| Concern | Tool | Rule |
| --- | --- | --- |
| Python | 3.12+ (`.python-version` pins the local interpreter) | Use modern syntax: `X \| None`, `list[str]`, `match`, `typing.Self`. |
| Dependencies and virtualenv | `uv` | Add packages with `uv add` (or `uv add --dev`). Never edit `uv.lock` by hand. Commit `uv.lock`. |
| Lint and format | `ruff check` and `ruff format` | Zero warnings. No `# noqa` without a reason in the commit message. |
| Type checking | `mypy --strict` on `src/` | Zero errors. `Any` is allowed only at I/O boundaries (raw JSON, SDK responses) and must be validated into a typed model right away. |
| Tests | `pytest` | `uv run pytest` must pass before any change is considered done. |

Everything runs through `uv run …` so the locked environment is always used.

## 2. Project structure

The package uses the `src/` layout (`src/kb`) and is a **modular monolith organised by feature**: each package owns one responsibility (ingesting sources, deciding access, retrieving evidence, storing data), with a light layering inside it: entry points call services, services hold the business logic, repositories hold the SQL.

```
src/kb/
  __main__.py              python -m kb: delegates to cli.app
  bootstrap.py             composition root: builds providers, repositories and services from Settings
  config.py                Settings (pydantic-settings)
  logger.py                logging configuration, called once by each entry point
  models.py                models shared by several features: identifiers, KnowledgeItem, Chunk, Employee, StoredItem
  errors.py                KbError hierarchy

  ingestion/               sources to PostgreSQL
    connectors.py          ContentConnector and PrincipalConnector protocols, the policy and directory sources
    pipeline.py            parse, normalize, chunk, flag, embed (functions)
    models.py              PolicyFrontMatter, PolicyRecord, DirectorySnapshot, sync reports
    service.py             DirectorySyncService, ContentSyncService, run_cycle()
  authorization/
    service.py             AuthorizationService: who the caller is, the search filter, can_read
  retrieval/
    service.py             RetrievalService: search, get_policy, source status
    ranking.py             rank fusion, reranking, applicability boost
    models.py              Evidence, SearchResult, SourceStatus
  storage/                 PostgreSQL
    database.py            engine, sessions, Repositories, schema checks, Alembic commands
    models.py              SQLAlchemy ORM models
    repositories.py        repositories and the records they return
    search.py              full-text and pgvector queries with the ACL filter in SQL
    migrations/            Alembic environment and versions/
  providers/
    protocols.py           EmbeddingProvider, RerankProvider, ChatProvider, message types
    bedrock.py, fake.py

  mcp/                     entry point: MCP gateway (server.py) and the HR assistant (agent.py)
  cli/                     entry point: Typer app, one module per command group
  evaluation/              entry point: golden set and runner

tests/                     one folder per feature, plus architecture/, cli/, mcp/, evaluation/, e2e/
  conftest.py              database fixtures, used only by the tests that ask for them
  support/                 builders, scenario helpers and source copies shared by the tests
```

Rules (checked by `tests/architecture/test_dependencies.py`):

- Entry points (`cli`, `mcp`, `evaluation`) parse input, call a service and format output; no business logic. `mcp` and `evaluation` receive services; only `cli` asks `bootstrap` for them.
- Services may use `storage` repositories directly, the `providers.protocols` interfaces and other features' services (`retrieval` uses `authorization`). `ingestion` does not use `retrieval` or `authorization`, and vice versa.
- `storage` and `providers` depend on no feature and no entry point; `models` and `errors` depend on nothing else in `kb`.
- `bootstrap.py` is the only module that chooses implementations (Bedrock or fake, the PostgreSQL database). Each entry point builds only what it needs.
- Every read of knowledge goes through `AuthorizationService`: the retrieval service never reads principals itself and never builds a search filter.
- One module, one responsibility. A module above ~300 lines or a function above ~40 lines is a signal to split.
- No logic in `__init__.py` files.
- No module-level side effects (no connections, no client creation, no `load_dotenv()` at import time).
- Names: `snake_case` for modules, functions and variables; `PascalCase` for classes; `UPPER_SNAKE_CASE` for constants. Private helpers start with `_`.

### 2.1 Why this structure, and which abstractions remain

The first version followed a hexagonal layout (`core/domain`, `core/ports`, `core/services`, `infra`). For a code base of this size it cost more than it gave: one concept was spread over three folders, every repository had a `Protocol` with a single implementation, and the in-memory fakes behind those protocols re-implemented the rules most worth testing (the ACL filter, supersession) in Python, so they could pass while the SQL was wrong. Organising by feature keeps what changes together in one place.

Abstractions kept, because they have real alternative implementations or make tests simpler:

| Abstraction | Why it stays |
| --- | --- |
| `EmbeddingProvider`, `RerankProvider`, `ChatProvider` | Bedrock and the deterministic fake are interchangeable; the fake makes the suite run without AWS. |
| `ContentConnector`, `PrincipalConnector` | The contract every source implements (system-design.md §4.1); file sources now, SaaS sources in production. |

Removed: repository and search protocols, and their in-memory fakes. Services depend on the concrete repositories, and the tests that exercise them run on the real PostgreSQL (about 15 seconds for the whole suite). If a second storage engine is ever needed for one workload, an interface is introduced for that workload then.

## 3. Typing

- Every function, method and attribute has type annotations, including return types (`-> None` too).
- Use `pydantic.BaseModel` for data that crosses a boundary (files, HTTP, MCP, LLM output, settings). Use `@dataclass(frozen=True, slots=True)` for internal value objects that need no validation.
- Prefer immutable data: frozen dataclasses, `tuple` over `list` for fixed collections, `Mapping`/`Sequence` in parameter types.
- Use `typing.Protocol` for interfaces instead of abstract base classes, and only where there are interchangeable implementations (§2.1).
- Use `Literal` or `enum.StrEnum` for closed sets of values; never compare against bare strings scattered in the code.
- Use `NewType` for identifiers that must not be mixed up (for example `ItemId`, `PrincipalId`).
- No `# type: ignore` without an error code and a reason (`# type: ignore[import-untyped]`).

## 4. Persistence

### 4.1 ORM

- PostgreSQL access goes through **SQLAlchemy 2.0** with typed declarative mappings (`Mapped[...]`, `mapped_column`). Raw SQL strings in Python are not allowed, except inside migrations.
- ORM models live in `storage/models.py` (or one module per aggregate when the file grows). They are persistence models: repositories validate rows into the shared models (`StoredItem`, `Employee`) on the way out, so a corrupted row fails in the repository and never reaches a service.
- Each aggregate has a repository class in `storage/repositories.py`. Services never see a `Session` or an ORM class.
- Sessions are short-lived and come from the one `sessionmaker` of `storage.database.Database`. Each public repository method is one atomic operation on one aggregate and runs in its own `with sessions.begin():` block; nothing else opens transactions, and no code calls `commit()` by hand. When a use case needs several aggregates in one transaction, add a repository method or a unit of work instead of passing sessions to services.
- Queries are explicit about what they load: no lazy loading in loops (use `selectinload` / `joinedload`), no `SELECT *` style access of unused columns in hot paths.

Alternatives considered: raw `psycopg` (rejected: no schema-as-code, SQL strings spread across the code, manual row mapping); SQLModel (rejected: couples API models and tables, less mature typing); an async ORM stack (rejected: the POC workload is batch and CLI driven, async adds complexity without benefit).

### 4.2 Migrations

- Schema changes are managed with **Alembic**. The schema is never created with `create_all()` outside tests.
- One migration per entity for the initial schema (for example `items`, `raw_versions`, `principals`, `acl_entries`, `sync_state`, `audit_log`), then one migration per logical change. Never edit a migration that has been applied; add a new one.
- Every migration has a working `downgrade()`.
- Migration file names are descriptive: `0003_create_acl_entries.py`, not autogenerated hashes only.
- Autogenerated migrations are always reviewed and cleaned by hand before being kept.
- Constraints are named explicitly (`naming_convention` on the `MetaData`) so migrations are deterministic.

### 4.3 Search

- Chunk search lives in `storage/search.py` and is written with the SQLAlchemy expression language like any other query. Vector and full-text indexes are created by migrations, never implicitly on first write.
- An item and its chunks are written in the same transaction; a content change is never stored without its chunks.

## 5. Configuration

- All configuration is read by a single `Settings` class (`pydantic-settings`), loaded once in the composition root and passed down explicitly. Services never read `os.environ`.
- Secrets have type `SecretStr` and are never logged.
- `.env.example` lists every variable with a safe default. `.env` is never committed.

## 6. Logging

- Use the standard `logging` module. Every module declares `logger = logging.getLogger(__name__)`. No `print()` outside CLI output meant for the user.
- Logging is configured once, in `logger.py`, called from the `cli` and `mcp` entrypoints. Libraries and services never call `basicConfig`.
- Two output formats, chosen by settings: human-readable for local runs, JSON lines for anything else, so logs can be shipped and queried.
- Pass context as structured data, not inside the message: `logger.info("item indexed", extra={"item_id": item_id, "chunks": n})`. Use lazy formatting (`logger.debug("x=%s", x)`), never f-strings in log calls.
- Levels: `DEBUG` internals; `INFO` business events (sync started/completed, item indexed); `WARNING` recoverable anomalies; `ERROR` failed operations; `logger.exception(...)` inside `except` blocks to keep the traceback.
- Never log secrets, tokens, full document bodies, or personal data beyond the identifiers needed to trace a request.

## 7. Errors

- Define a small hierarchy rooted in one base exception in `kb/errors.py` (for example `KbError` → `NotFoundError`, `PermissionDeniedError`, `SourceError`).
- Catch specific exceptions only. No bare `except:` and no `except Exception:` except at the entrypoint boundary, where the error is logged and turned into an exit code or an MCP error.
- Wrap third-party exceptions where they enter (`storage`, `providers`) and re-raise with `raise DomainError(...) from exc`, so services do not depend on SDK exception types.
- Fail fast on invalid input: validate at the boundary with Pydantic and trust typed data inside.

## 8. External services

- Every network call (Bedrock, PostgreSQL) has an explicit timeout.
- Retries use bounded exponential backoff with jitter and only on retryable errors (throttling, timeouts, 5xx). Writes are retried only when idempotent.
- Clients (boto3, SQLAlchemy engine) are created once in `bootstrap.py` and reused.
- Every external dependency sits behind a port with a fake adapter, so the whole system runs offline in tests.

## 9. Functions and classes

- Prefer small pure functions; keep I/O at the edges.
- Pass dependencies through the constructor (dependency injection). No global singletons, no hidden state.
- Keyword-only arguments (`*`) for boolean flags, for optional parameters, and for every parameter after the third. Exempt are signatures whose parameter names are an external contract: MCP tools and Typer commands.
- No mutable default arguments.
- Use `pathlib.Path` for paths, `datetime` with timezone (`datetime.now(UTC)`) for timestamps; naive datetimes are not allowed.
- Use context managers for every resource (files, sessions, clients).
- Prefer composition over inheritance; inheritance only for true "is-a" relationships.

## 10. Documentation

- Follow the repository rule in `AGENTS.md`: no inline comments; short docstrings (one to three lines) on modules, public classes and non-obvious functions, explaining what the component stands in for and why it behaves as it does.
- Names should make comments unnecessary. If code needs an explanation, first try a better name or an extracted function.
- Docstrings may cite the spec they implement (for example `system-design.md §5.2`).

## 11. Testing

- Tests are grouped by feature, like `src/kb`: `tests/ingestion/`, `tests/retrieval/`, `tests/authorization/`, `tests/storage/`, `tests/providers/`, `tests/mcp/`, `tests/cli/`, `tests/evaluation/`, plus `tests/architecture/` and `tests/e2e/`.
- A test module that needs the Compose database is marked `integration` (`pytestmark`); one that needs Bedrock is marked `e2e`. `uv run pytest -m "not integration and not e2e"` runs without Docker or AWS.
- Services are tested on the real PostgreSQL, not on in-memory fakes of the repositories, so the SQL rules are what the tests exercise. Model providers use the deterministic fake. Mock only at the true external boundary (Bedrock, a missing database).
- One behaviour per test, named after it: `test_acl_change_does_not_trigger_reembedding`.
- Arrange / act / assert structure; shared setup goes into fixtures in `conftest.py`, not into helper inheritance.
- Integration tests run against a real PostgreSQL with pgvector, apply the Alembic migrations, and clean up after themselves.
- Each acceptance criterion in `specs/poc-spec.md` is covered by at least one test whose docstring cites it.
- Measure coverage with `pytest-cov`; target at least 85% on the feature packages.

## 12. Security

- Parameterised queries only (guaranteed by the ORM). Never build SQL or shell commands with string concatenation of user input.
- Permission filters are applied in the query, never by post-filtering results in Python.
- `yaml.safe_load` only. No `eval`, `exec` or `pickle` on external data.

## 13. Definition of done

A change is done when:

1. `uv run ruff format --check .` and `uv run ruff check .` pass.
2. `uv run mypy src` passes.
3. `uv run pytest` passes, and `uv run pytest -m integration` passes when the change touches persistence or search.
4. New behaviour has tests, and schema changes have a migration with a working downgrade.
5. The relevant spec is updated if behaviour changed.
