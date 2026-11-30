"""Bedrock errors leave the providers as ProviderError, whatever boto3 raised."""

import pytest
from botocore.exceptions import EndpointConnectionError

from kb.errors import ProviderError
from kb.providers.bedrock import (
    BedrockChatProvider,
    BedrockEmbeddingProvider,
    BedrockRerankProvider,
)


class DownBedrock:
    def invoke_model(self, **_: object) -> None:
        raise EndpointConnectionError(endpoint_url="https://bedrock")

    def converse(self, **_: object) -> None:
        raise EndpointConnectionError(endpoint_url="https://bedrock")


def test_bedrock_errors_become_provider_errors() -> None:
    with pytest.raises(ProviderError):
        BedrockEmbeddingProvider("cohere.embed-multilingual-v3", DownBedrock()).embed_query("q")
    with pytest.raises(ProviderError):
        BedrockChatProvider("model", DownBedrock()).converse("system", [], [])
    with pytest.raises(ProviderError):
        BedrockRerankProvider("cohere.rerank-v3-5:0", DownBedrock()).rerank("q", ["d"])
