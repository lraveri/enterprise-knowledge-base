# Open-source alternatives to Onyx

- **Links**: in the tables below
- **Type**: GitHub repository metadata and README excerpts
- **Reliability**: licenses, stars and archive status were read on GitHub on 2026-11-28. Features are what each project says about itself, seen only in README excerpts. Nothing was installed or tested, and no code was read.

## Summary

PipesHub and SWIRL are the closest alternatives to [Onyx](onyx.md). The others cover retrieval, chat or the knowledge graph, not the whole problem.

### Enterprise search with connectors

| Tool | License | Stars | Approach | Note |
|------|---------|-------|----------|------|
| [PipesHub](https://github.com/pipeshub-ai/pipeshub-ai) | Apache 2.0, separate Enterprise Edition | ~4k | Indexes content, syncs permissions, knowledge graph, MCP | Says it checks the source system's permissions on every tool call; SSO is Enterprise |
| [SWIRL](https://github.com/swirlai/swirl-search) | Apache 2.0, separate Enterprise product | ~3k | Federated: queries sources live with the user's permissions | MCP server is Enterprise only |

### RAG engines and assistant platforms

Source permission sync was not seen in the README excerpts read.

| Tool | License | Stars |
|------|---------|-------|
| [RAGFlow](https://github.com/infiniflow/ragflow) | Apache 2.0 | ~95k |
| [AnythingLLM](https://github.com/Mintplex-Labs/anything-llm) | MIT | ~69k |
| [Dify](https://github.com/langgenius/dify) | Apache 2.0 with additional conditions | ~162k |
| [Open WebUI](https://github.com/open-webui/open-webui) | Own license, requires keeping the branding | ~160k |

### Knowledge graph and agent memory

| Tool | License | Stars | Note |
|------|---------|-------|------|
| [Graphiti](https://github.com/getzep/graphiti) | Apache 2.0 | ~33k | README says ingestion and access control are left to the adopter |
| [Cognee](https://github.com/topoteretes/cognee) | Apache 2.0 | ~34k | Memory platform for agents |

### Discarded

[Airweave](https://github.com/airweave-ai/airweave) (MIT) is archived on GitHub.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 1 Permissions | PipesHub (sync plus check at query time) and SWIRL (federation) are two designs to compare with §6.3. Both are unverified claims. |
| 3 Heterogeneous sources | PipesHub is a possible source of connectors. |
| 4 Knowledge model | PipesHub and Graphiti show graph-based approaches. |

## To verify before citing

- In PipesHub's code, whether the permission check really calls the source at query time, for which connectors and in which edition.
