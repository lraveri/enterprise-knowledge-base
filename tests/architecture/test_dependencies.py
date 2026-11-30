"""Dependency rules of the feature packages (CODING_STANDARDS.md §2), checked on the source tree.

Entry points call services; services use storage, providers and other features; storage and
providers depend on no feature and no entry point; nothing depends on an entry point.
"""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[2] / "src" / "kb"
ENTRY_POINTS = ("kb.cli", "kb.mcp", "kb.evaluation")
FEATURES = ("kb.ingestion", "kb.retrieval", "kb.authorization")
COMPOSITION = ("kb.bootstrap", "kb.config")


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def kb_imports(package: str) -> dict[str, set[str]]:
    paths = [PACKAGE / f"{package}.py"] if (PACKAGE / f"{package}.py").exists() else []
    paths += list((PACKAGE / package).rglob("*.py")) if (PACKAGE / package).is_dir() else []
    assert paths, f"no module found for {package}"
    return {
        str(path.relative_to(PACKAGE)): {
            module for module in imported_modules(path) if module.startswith("kb.")
        }
        for path in paths
    }


@pytest.mark.parametrize(
    ("package", "forbidden"),
    [
        ("models", (*FEATURES, *ENTRY_POINTS, *COMPOSITION, "kb.storage", "kb.providers")),
        ("errors", ("kb.",)),
        ("storage", (*FEATURES, *ENTRY_POINTS, *COMPOSITION, "kb.providers")),
        ("providers", (*FEATURES, *ENTRY_POINTS, *COMPOSITION, "kb.storage")),
        ("authorization", ("kb.ingestion", "kb.retrieval", *ENTRY_POINTS, *COMPOSITION)),
        ("ingestion", ("kb.retrieval", "kb.authorization", *ENTRY_POINTS, *COMPOSITION)),
        ("retrieval", ("kb.ingestion", *ENTRY_POINTS, *COMPOSITION)),
        ("mcp", ("kb.storage.database", "kb.storage.search", "kb.bootstrap", "kb.cli")),
        ("evaluation", ("kb.storage", "kb.bootstrap", "kb.cli")),
    ],
)
def test_dependencies_point_inwards(package: str, forbidden: tuple[str, ...]) -> None:
    violations = {
        module: sorted(name for name in imports if name.startswith(forbidden))
        for module, imports in kb_imports(package).items()
    }
    assert {module: names for module, names in violations.items() if names} == {}


def test_retrieval_reads_principals_only_through_authorization() -> None:
    source = (PACKAGE / "retrieval" / "service.py").read_text()
    assert "PrincipalRepository" not in source
    assert "ChunkFilter(" not in source


def test_only_bootstrap_chooses_implementations() -> None:
    concrete = ("kb.providers.bedrock", "kb.providers.fake", "kb.storage.database")
    users = {
        module
        for package in ("ingestion", "retrieval", "authorization", "mcp", "evaluation", "cli")
        for module, imports in kb_imports(package).items()
        if any(name.startswith(concrete) for name in imports)
    }
    assert users <= {"cli/common.py"}
