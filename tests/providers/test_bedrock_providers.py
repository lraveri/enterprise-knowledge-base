import io
import json

import pytest

from kb.providers.bedrock import (
    BedrockChatProvider,
    BedrockEmbeddingProvider,
    BedrockRerankProvider,
)
from kb.providers.protocols import user_message


class RecordingClient:
    def __init__(self, response: dict) -> None:
        self.response = response
        self.requests: list[dict] = []

    def invoke_model(self, **request):
        self.requests.append(request)
        return {"body": io.BytesIO(json.dumps(self.response).encode())}

    def converse(self, **request):
        self.requests.append(request)
        return self.response


def test_cohere_requests_use_input_types_and_batches() -> None:
    client = RecordingClient({"embeddings": [[0.1] * 1024] * 96})
    provider = BedrockEmbeddingProvider("cohere.embed-multilingual-v3", client)
    vectors = provider.embed_documents(["text"] * 100)
    provider.embed_query("question")
    bodies = [json.loads(request["body"]) for request in client.requests]
    assert [len(body["texts"]) for body in bodies] == [96, 4, 1]
    assert [body["input_type"] for body in bodies] == [
        "search_document",
        "search_document",
        "search_query",
    ]
    assert len(vectors) == 96 + 96
    assert provider.embedded_texts == 100


def test_unsupported_embedding_model_is_rejected() -> None:
    with pytest.raises(ValueError):
        BedrockEmbeddingProvider("some.other-model", RecordingClient({}))


def test_converse_parses_text_and_tool_calls() -> None:
    client = RecordingClient(
        {
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [
                        {"text": "Let me check."},
                        {
                            "toolUse": {
                                "toolUseId": "t1",
                                "name": "search_policies",
                                "input": {"query": "q"},
                            }
                        },
                    ],
                }
            }
        }
    )
    turn = BedrockChatProvider("model", client).converse(
        "sys", [user_message("q")], [{"toolSpec": {}}]
    )
    assert turn.text == "Let me check."
    assert turn.tool_calls[0].name == "search_policies"
    assert client.requests[0]["toolConfig"] == {"tools": [{"toolSpec": {}}]}
    assert "temperature" not in client.requests[0]["inferenceConfig"]


def test_rerank_scores_come_back_in_input_order() -> None:
    client = RecordingClient(
        {"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.2}]}
    )
    provider = BedrockRerankProvider("cohere.rerank-v3-5:0", client)
    assert provider.rerank("vacation days", ["a", "b"]) == [0.2, 0.9]
    body = json.loads(client.requests[0]["body"])
    assert (body["top_n"], body["api_version"], body["documents"]) == (2, 2, ["a", "b"])
    assert provider.rerank("vacation days", []) == []
