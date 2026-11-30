# Dropbox Dash: knowledge graphs, MCP and DSPy

- **Link**: https://dropbox.tech/machine-learning/vp-josh-clemm-knowledge-graphs-mcp-and-dspy-dash
- **Type**: engineering blog (first-party), Josh Clemm, VP Engineering, 28 January 2026
- **Reliability**: read in full. High: written by the company that built the system.

## Summary

Dropbox describes how Dash, its AI search and assistant over a user's work apps, is built. Connectors are custom crawlers, one per source, because each source has its own rate limits, API quirks and ACL system. Content is normalized to Markdown, enriched with titles, metadata and links, and embedded. The index is hybrid: BM25 plus dense vectors, with several personalized ranking passes. They compare federated retrieval (query each app live) with an index and choose the index, calling it "a lot of work" but better at scale. A graph database was tried and dropped for latency and query-pattern reasons. They compute knowledge bundles (summaries of graph neighbourhoods) asynchronously and index them like any other content. Agents get one retrieval "super tool" instead of 5 to 10, context is capped near 100,000 tokens, and large tool results are stored outside the context window. Quality is measured with an LLM judge scoring relevance 1 to 5, calibrated against human labels (8% disagreement on the first prompt), plus thumbs up/down feedback and DSPy prompt optimization.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 3 Heterogeneous sources | Confirms connectors are per-source custom work, driven by rate limits and ACL differences (system-design §4, §8.2 C1). |
| 4 Cross-department knowledge model | Precomputed graph bundles indexed as content is an alternative to our Postgres graph with depth-2 queries (§5.4, §8.2 C7). |
| 5 Retrieval quality | Hybrid BM25 + vectors with multiple ranking passes matches our C6 and reranking choice (§8.2). |
| 6 Safe agent access | One retrieval tool and a token budget support keeping the gateway's tool set small (§6.1). |
| 7 Quality evaluation | LLM judge calibrated on human labels is a concrete method for §10.1. |
| 8 Scale and cost | Index versus federated trade-off, same as our "materialize vs federate" row (§9). |

## Not covered by the post

Deletions, how ACLs are stored, synced or checked (only that results are "ACL'd to you"), incremental sync and change detection, chunking, embedding and reranker models. It gives no answer to challenges 1 and 2.
