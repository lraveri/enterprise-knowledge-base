"""Provider interfaces.

Chat messages and tool definitions use the Amazon Bedrock Converse format as the common
format, so the Bedrock provider passes them through and the fake provider reads the same shape.
"""

from dataclasses import dataclass, field
from typing import Any, Protocol

Message = dict[str, Any]
ToolSpec = dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ChatTurn:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)

    def as_message(self) -> Message:
        content: list[dict[str, Any]] = [{"text": self.text}] if self.text else []
        content += [
            {"toolUse": {"toolUseId": call.id, "name": call.name, "input": call.arguments}}
            for call in self.tool_calls
        ]
        return {"role": "assistant", "content": content}


class EmbeddingProvider(Protocol):
    model_id: str
    dimension: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class RerankProvider(Protocol):
    model_id: str

    def rerank(self, query: str, documents: list[str]) -> list[float]: ...


class ChatProvider(Protocol):
    model_id: str

    def converse(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> ChatTurn: ...


def user_message(text: str) -> Message:
    return {"role": "user", "content": [{"text": text}]}


def tool_result_message(call: ToolCall, result: Any) -> Message:
    return tool_results_message([(call, result)])


def tool_results_message(results: list[tuple[ToolCall, Any]]) -> Message:
    """All results for one assistant turn go in a single user message, as Converse requires."""
    return {
        "role": "user",
        "content": [
            {"toolResult": {"toolUseId": call.id, "content": [{"json": result}]}}
            for call, result in results
        ],
    }
