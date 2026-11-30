"""Deterministic providers for tests and offline runs.

They make the pipeline, sync and authorization testable without AWS. They say nothing about
retrieval or answer quality, which is measured with Bedrock in `kb eval`.
"""

import hashlib
import math
import re
from typing import Any

from kb.providers.protocols import ChatTurn, Message, ToolCall, ToolSpec

WORD = re.compile(r"\w+", re.UNICODE)
MAX_EVIDENCE_IN_ANSWER = 2


def tokens(text: str) -> list[str]:
    return [token for token in WORD.findall(text.lower()) if len(token) > 2]


class FakeEmbeddingProvider:
    """Hashed bag-of-words vectors: texts sharing words are close, unrelated texts are not."""

    model_id = "fake-hashed-bow"

    def __init__(self, dimension: int = 1024) -> None:
        self.dimension = dimension
        self.embedded_texts = 0

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.embedded_texts += len(texts)
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in tokens(text):
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            vector[0] = 1.0
            return vector
        return [value / norm for value in vector]


class FakeChatProvider:
    """Calls the first tool with the user's question, then answers by quoting the evidence."""

    model_id = "fake-extractive"

    def __init__(self) -> None:
        self.calls = 0

    def converse(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> ChatTurn:
        self.calls += 1
        results = _tool_results(messages)
        if not results and tools:
            tool_name = tools[0]["toolSpec"]["name"]
            question = _last_user_text(messages)
            return ChatTurn(
                text="",
                tool_calls=[
                    ToolCall(id=f"call-{self.calls}", name=tool_name, arguments={"query": question})
                ],
            )
        evidence = [record for result in results for record in result.get("evidence", [])]
        if not evidence:
            return ChatTurn(text="I could not find this in the policies you have access to.")
        lines = [
            f"{record['text'].strip()} [{record['item_id']} §{' › '.join(record['section_path'])}]"
            for record in evidence[:MAX_EVIDENCE_IN_ANSWER]
        ]
        return ChatTurn(text="\n\n".join(lines))


def _last_user_text(messages: list[Message]) -> str:
    for message in reversed(messages):
        if message["role"] == "user":
            for block in message["content"]:
                if "text" in block:
                    return str(block["text"])
    return ""


def _tool_results(messages: list[Message]) -> list[dict[str, Any]]:
    return [
        content["json"]
        for message in messages
        if message["role"] == "user"
        for block in message["content"]
        if "toolResult" in block
        for content in block["toolResult"]["content"]
        if "json" in content
    ]
