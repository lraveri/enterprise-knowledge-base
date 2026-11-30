# How Dash uses context engineering

- **Link**: https://dropbox.tech/machine-learning/how-dash-uses-context-engineering-for-smarter-ai
- **Type**: engineering blog (first-party), Sean-Michael Lewis, 17 November 2025
- **Reliability**: read in full. High, but short on numbers.

## Summary

Dash replaced several per-app retrieval tools with a single tool backed by its universal search index (a server-side index combining documents and messages from many sources). With many tools the model often had to call all of them and did not do so reliably. Query construction moved into a dedicated search sub-agent, and results are filtered so the model sees only the most relevant context. The post notes that MCP tool definitions consume tokens and that "context rot" degrades accuracy on long jobs. It gives no metrics for the improvement.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 6 Safe agent access | Evidence for a narrow tool surface and a single access layer instead of exposing each source (system-design §6.1). |
| 5 Retrieval quality | Returning only the most relevant evidence supports our "evidence, not answers" and minimization choices (§6.1, §6.4). |
| 8 Scale and cost | Token cost of tool definitions and long contexts is a real cost driver to mention in trade-offs (§9). |

## Not covered by the post

Ingestion, permissions, deletions, evaluation numbers, and authentication for MCP clients.
