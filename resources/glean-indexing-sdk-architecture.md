# Glean Indexing SDK: connector architecture

- **Link**: https://developers.glean.com/libraries/indexing-sdk/concepts/architecture
- **Type**: vendor developer documentation
- **Reliability**: known from search excerpts, not opened in full.

## Summary

The SDK frames a connector as a pipeline. The developer writes only the source-specific stages (fetch and transform). The SDK handles batching, retries, uploads and cleanup of stale documents.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 3 Heterogeneous sources | Same separation as our connector contract: the source-specific part is small, the rest of the system does not depend on any source (system-design §4.1, `kb/connectors/base.py`). |
| 2 Freshness and deletions | Stale-document cleanup is done by the platform, not by each connector, which is how our sync engine treats missing IDs. |

## To do

Read the full page to see how the SDK identifies stale documents (full re-upload and diff, or explicit deletes), and compare with our `enumerate()` plus hash approach.
