import math

from kb.bootstrap import build_chat, build_embedder, build_reranker
from kb.config import Settings
from kb.providers.fake import FakeChatProvider, FakeEmbeddingProvider
from kb.providers.protocols import ChatTurn, ToolCall, tool_result_message, user_message

SEARCH_TOOL = {
    "toolSpec": {
        "name": "search_policies",
        "description": "Search",
        "inputSchema": {"json": {"type": "object"}},
    }
}


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_embeddings_are_deterministic_and_normalized() -> None:
    provider = FakeEmbeddingProvider()
    first = provider.embed_query("parental leave in Italy")
    second = FakeEmbeddingProvider().embed_query("parental leave in Italy")
    assert first == second
    assert len(first) == provider.dimension
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0)


def test_similar_texts_score_higher_than_unrelated_texts() -> None:
    provider = FakeEmbeddingProvider()
    query = provider.embed_query("How many weeks of parental leave?")
    related, unrelated = provider.embed_documents(
        [
            "The primary carer receives 22 weeks of parental leave.",
            "Hotels are capped at EUR 180 per night in Europe.",
        ]
    )
    assert cosine(query, related) > cosine(query, unrelated)


def test_empty_text_still_gets_a_unit_vector() -> None:
    vector = FakeEmbeddingProvider().embed_query("")
    assert math.isclose(sum(v * v for v in vector), 1.0)


def test_document_embedding_counter_tracks_texts_not_queries() -> None:
    provider = FakeEmbeddingProvider()
    provider.embed_documents(["a text", "another text"])
    provider.embed_query("a query")
    assert provider.embedded_texts == 2


def test_chat_first_calls_the_search_tool_with_the_question() -> None:
    turn = FakeChatProvider().converse(
        "system", [user_message("Can I work abroad?")], [SEARCH_TOOL]
    )
    assert turn.tool_calls[0].name == "search_policies"
    assert turn.tool_calls[0].arguments == {"query": "Can I work abroad?"}


def test_chat_answers_from_tool_results_with_citations() -> None:
    call = ToolCall(id="call-1", name="search_policies", arguments={"query": "abroad"})
    evidence = {
        "evidence": [
            {
                "item_id": "policies:policy:remote-work",
                "section_path": ["Remote work", "Working from abroad"],
                "text": "Up to 30 working days per year.",
            }
        ]
    }
    messages = [
        user_message("Can I work abroad?"),
        ChatTurn(text="", tool_calls=[call]).as_message(),
        tool_result_message(call, evidence),
    ]
    turn = FakeChatProvider().converse("system", messages, [SEARCH_TOOL])
    assert turn.tool_calls == []
    assert "[policies:policy:remote-work §Remote work › Working from abroad]" in turn.text


def test_chat_says_so_when_there_is_no_evidence() -> None:
    call = ToolCall(id="call-1", name="search_policies", arguments={"query": "x"})
    messages = [
        user_message("x"),
        ChatTurn(text="", tool_calls=[call]).as_message(),
        tool_result_message(call, {"evidence": []}),
    ]
    assert "could not find" in FakeChatProvider().converse("s", messages, [SEARCH_TOOL]).text


def test_factory_returns_fake_providers() -> None:
    settings = Settings(provider="fake")
    assert isinstance(build_embedder(settings), FakeEmbeddingProvider)
    assert isinstance(build_chat(settings), FakeChatProvider)
    assert build_reranker(settings) is None
