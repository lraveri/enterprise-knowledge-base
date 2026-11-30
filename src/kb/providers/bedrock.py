"""Amazon Bedrock providers: Cohere or Titan embeddings, Cohere Rerank, and Claude (Converse API).

Credentials and region come from the standard AWS environment (`AWS_PROFILE`, `AWS_REGION`).
The providers only invoke models; they never create or change AWS resources.
"""

import json
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from kb.errors import ProviderError
from kb.providers.protocols import ChatTurn, Message, ToolCall, ToolSpec

COHERE_BATCH_SIZE = 96
COHERE_MAX_CHARS = 2048
EMBEDDING_DIMENSION = 1024
MAX_ANSWER_TOKENS = 1500
RERANK_API_VERSION = 2
CONNECT_TIMEOUT_SECONDS = 10
READ_TIMEOUT_SECONDS = 120


def _runtime_client() -> Any:
    return boto3.client(
        "bedrock-runtime",
        config=Config(
            retries={"max_attempts": 8, "mode": "adaptive"},
            connect_timeout=CONNECT_TIMEOUT_SECONDS,
            read_timeout=READ_TIMEOUT_SECONDS,
        ),
    )


class BedrockEmbeddingProvider:
    """Embeds with Cohere Embed Multilingual (document and query input types) or Titan v2."""

    dimension = EMBEDDING_DIMENSION

    def __init__(self, model_id: str, client: Any = None) -> None:
        if not model_id.startswith(("cohere.embed", "amazon.titan-embed-text-v2")):
            raise ValueError(f"unsupported embedding model: {model_id}")
        self.model_id = model_id
        self.client = client or _runtime_client()
        self.embedded_texts = 0

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.embedded_texts += len(texts)
        return self._embed(texts, "search_document")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "search_query")[0]

    def _embed(self, texts: list[str], input_type: str) -> list[list[float]]:
        if self.model_id.startswith("cohere."):
            vectors: list[list[float]] = []
            for start in range(0, len(texts), COHERE_BATCH_SIZE):
                batch = [
                    text[:COHERE_MAX_CHARS] for text in texts[start : start + COHERE_BATCH_SIZE]
                ]
                body = {"texts": batch, "input_type": input_type, "truncate": "END"}
                vectors += self._invoke(body)["embeddings"]
            return vectors
        return [
            self._invoke({"inputText": text, "dimensions": EMBEDDING_DIMENSION, "normalize": True})[
                "embedding"
            ]
            for text in texts
        ]

    def _invoke(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self.client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body),
                contentType="application/json",
                accept="application/json",
            )
        except (BotoCoreError, ClientError) as error:
            raise ProviderError(f"{self.model_id}: {error}") from error
        result: dict[str, Any] = json.loads(response["body"].read())
        return result


class BedrockRerankProvider:
    """Scores each document against the query with Cohere Rerank; scores keep the input order."""

    def __init__(self, model_id: str, client: Any = None) -> None:
        self.model_id = model_id
        self.client = client or _runtime_client()

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        body = {
            "query": query,
            "documents": [document[:COHERE_MAX_CHARS] for document in documents],
            "top_n": len(documents),
            "api_version": RERANK_API_VERSION,
        }
        try:
            response = self.client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body),
                contentType="application/json",
                accept="application/json",
            )
        except (BotoCoreError, ClientError) as error:
            raise ProviderError(f"{self.model_id}: {error}") from error
        scores = [0.0] * len(documents)
        for result in json.loads(response["body"].read())["results"]:
            scores[int(result["index"])] = float(result["relevance_score"])
        return scores


class BedrockChatProvider:
    """Claude through the Bedrock Converse API, with tool use."""

    def __init__(self, model_id: str, client: Any = None) -> None:
        self.model_id = model_id
        self.client = client or _runtime_client()

    def converse(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> ChatTurn:
        request: dict[str, Any] = {
            "modelId": self.model_id,
            "system": [{"text": system}],
            "messages": messages,
            "inferenceConfig": {"maxTokens": MAX_ANSWER_TOKENS},
        }
        if tools:
            request["toolConfig"] = {"tools": tools}
        try:
            content = self.client.converse(**request)["output"]["message"]["content"]
        except (BotoCoreError, ClientError) as error:
            raise ProviderError(f"{self.model_id}: {error}") from error
        text = "".join(block.get("text", "") for block in content)
        calls = [
            ToolCall(id=use["toolUseId"], name=use["name"], arguments=use.get("input", {}))
            for block in content
            if (use := block.get("toolUse"))
        ]
        return ChatTurn(text=text, tool_calls=calls)
