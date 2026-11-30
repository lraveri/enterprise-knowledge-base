import json

import pytest
from mcp import Client
from support.builders import make_retrieval
from support.scenarios import TODAY

from kb.mcp.server import build_server
from kb.storage.database import Repositories

pytestmark = pytest.mark.integration

GIULIA = "giulia.rossi@example.com"
SALARY = "policies:policy:salary-bands"


@pytest.fixture
def make_server(synced, repos: Repositories):
    _, embedder, index, _ = synced
    retriever = make_retrieval(repos, index, embedder, today=lambda: TODAY)
    return lambda user: build_server(retriever, repos.audit, user_email=user, agent="test-agent")


async def call(server, tool: str, arguments: dict | None = None) -> dict:
    async with Client(server) as client:
        result = await client.call_tool(tool, arguments or {})
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


async def test_ac13_tools_take_no_identity_argument(make_server) -> None:
    async with Client(make_server(GIULIA)) as client:
        tools = (await client.list_tools()).tools
    assert {tool.name for tool in tools} == {"search_policies", "get_policy", "source_status"}
    for tool in tools:
        properties = set(tool.input_schema.get("properties", {}))
        assert not properties & {"user", "user_email", "email", "identity", "principal"}


async def test_search_returns_evidence_with_citations(make_server) -> None:
    result = await call(make_server(GIULIA), "search_policies", {"query": "parental leave weeks"})
    first = result["evidence"][0]
    assert first["item_id"] == "policies:policy:parental-leave-it"
    assert first["citation"].startswith("[policies:policy:parental-leave-it §")
    assert {"applies_to_user", "synced_at", "stale", "flags"} <= set(first)


async def test_ac04_restricted_policy_is_invisible_through_every_tool(make_server) -> None:
    server = make_server(GIULIA)
    search = await call(
        server, "search_policies", {"query": "salary bands senior engineer", "top_k": 10}
    )
    assert SALARY not in [e["item_id"] for e in search["evidence"]]
    denied = await call(server, "get_policy", {"item_id": SALARY})
    missing = await call(server, "get_policy", {"item_id": "policies:policy:does-not-exist"})
    assert denied == missing == {"found": False, "message": "Policy not found."}


async def test_ac10_unknown_user_gets_nothing(make_server) -> None:
    for user in ["someone@unknown.example.com", None, "luca.ferri@example.com"]:
        server = make_server(user)
        assert (await call(server, "search_policies", {"query": "parental leave"}))[
            "evidence"
        ] == []
        assert (await call(server, "get_policy", {"item_id": "policies:policy:remote-work"}))[
            "found"
        ] is False


async def test_ac14_every_call_is_audited(make_server, repos: Repositories) -> None:
    server = make_server(GIULIA)
    await call(server, "search_policies", {"query": "parental leave"})
    await call(server, "get_policy", {"item_id": "policies:policy:remote-work"})
    await call(server, "source_status")
    entries = repos.audit.entries()
    assert [entry.tool for entry in entries] == [
        "search_policies",
        "get_policy",
        "source_status",
    ]
    assert all(entry.user_email == GIULIA and entry.agent == "test-agent" for entry in entries)
    assert entries[0].returned_item_ids and entries[0].query_hash
    assert "parental" not in entries[0].query_hash
    assert entries[1].returned_item_ids == ["policies:policy:remote-work"]


async def test_top_k_is_clamped(make_server) -> None:
    result = await call(make_server(GIULIA), "search_policies", {"query": "policy", "top_k": 500})
    assert len(result["evidence"]) <= 10


async def test_source_status_reports_every_source(make_server) -> None:
    status = await call(make_server(GIULIA), "source_status")
    assert {s["source"] for s in status["sources"]} == {"directory", "policies"}
    assert all(s["within_slo"] for s in status["sources"])
