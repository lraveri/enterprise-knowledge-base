import pytest
from support.builders import make_retrieval
from support.scenarios import TODAY
from typer.testing import CliRunner

from kb.cli.app import app
from kb.config import get_settings
from kb.mcp.agent import AgentAnswer, run_agent
from kb.mcp.server import build_server
from kb.providers.fake import FakeChatProvider
from kb.storage.database import Repositories

pytestmark = pytest.mark.integration

GIULIA = "giulia.rossi@example.com"


@pytest.fixture
def server_for(synced, repos: Repositories):
    _, embedder, index, _ = synced
    retriever = make_retrieval(repos, index, embedder, today=lambda: TODAY)
    return lambda user: build_server(retriever, repos.audit, user_email=user, agent="kb-agent")


async def test_ac02_answer_has_citations_and_sources(server_for) -> None:
    answer = await run_agent(
        "How many weeks of parental leave do I get?", server_for(GIULIA), FakeChatProvider()
    )
    assert "[policies:policy:parental-leave-it §" in answer.text
    assert answer.sources and answer.sources[0]["item_id"] == "policies:policy:parental-leave-it"
    assert answer.tool_calls == 1
    rendered = answer.render()
    assert "Sources:" in rendered and "synced" in rendered


async def test_agent_says_so_when_nothing_is_accessible(server_for) -> None:
    answer = await run_agent(
        "What are the salary bands?", server_for("someone@unknown.example.com"), FakeChatProvider()
    )
    assert "could not find" in answer.text
    assert answer.sources == []
    assert answer.render().endswith("Sources: none")


def test_render_marks_stale_sources() -> None:
    answer = AgentAnswer(
        "x",
        [{"citation": "[a §b]", "title": "A", "synced_at": "2026-11-27T10:00:00", "stale": True}],
    )
    assert "STALE" in answer.render()


def test_kb_ask_runs_the_gateway_over_stdio(synced, test_database_url, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("PROVIDER", "fake")
    get_settings.cache_clear()
    try:
        result = CliRunner().invoke(
            app, ["ask", "--user", GIULIA, "How many weeks of parental leave do I get?"]
        )
    finally:
        get_settings.cache_clear()
    assert result.exit_code == 0, result.output
    assert "Sources:" in result.output
    assert "policies:policy:parental-leave" in result.output


class ScriptedChat:
    model_id = "scripted"

    def __init__(self, turns) -> None:
        self.turns = list(turns)

    def converse(self, system, messages, tools):
        return self.turns.pop(0)


async def test_tool_errors_are_returned_to_the_model_not_raised(server_for) -> None:
    from kb.providers.protocols import ChatTurn, ToolCall

    bad_call = ToolCall(id="c1", name="search_policies", arguments={"query": "x", "top_k": "five"})
    chat = ScriptedChat(
        [ChatTurn(text="", tool_calls=[bad_call]), ChatTurn(text="Sorry, the search failed.")]
    )
    answer = await run_agent("question", server_for(GIULIA), chat)
    assert answer.text == "Sorry, the search failed."
    assert "error" in answer.tool_results[0]["result"]


def test_reformatted_citations_still_count_as_sources() -> None:
    from kb.mcp.agent import _is_cited

    source = {
        "citation": "[policies:policy:pto-it §Giorni di ferie]",
        "item_id": "policies:policy:pto-it",
        "section_path": ["Giorni di ferie"],
    }
    assert _is_cited(source, "See [policies:policy:pto-it §Permessi ROL, §Giorni di ferie].")
    assert not _is_cited(source, "See [policies:policy:pto-es §Annual vacation].")
