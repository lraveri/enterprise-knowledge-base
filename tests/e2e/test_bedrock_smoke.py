"""Smoke test against the real Bedrock models; runs only with `-m e2e` and AWS credentials."""

import math

import boto3
import pytest
from botocore.exceptions import BotoCoreError

from kb.config import Settings
from kb.providers.bedrock import BedrockChatProvider, BedrockEmbeddingProvider
from kb.providers.protocols import user_message

pytestmark = pytest.mark.e2e


def bedrock_available() -> bool:
    try:
        return boto3.Session().get_credentials() is not None
    except BotoCoreError:
        return False


@pytest.mark.skipif(not bedrock_available(), reason="no AWS credentials")
def test_bedrock_smoke() -> None:
    settings = Settings()
    embedder = BedrockEmbeddingProvider(settings.embedding_model_id)
    query = embedder.embed_query("How many vacation days do I have?")
    italian, unrelated = embedder.embed_documents(
        [
            "I dipendenti hanno diritto a 26 giorni lavorativi di ferie retribuite per anno.",
            "Hotels are capped at EUR 180 per night in Europe.",
        ]
    )
    assert len(query) == embedder.dimension
    dot = sum(a * b for a, b in zip(query, italian, strict=True))
    other = sum(a * b for a, b in zip(query, unrelated, strict=True))
    assert not math.isnan(dot)
    assert dot > other
    answer = BedrockChatProvider(settings.chat_model_id).converse(
        "Answer in one short sentence.", [user_message("Say hello.")], []
    )
    assert answer.text.strip()
