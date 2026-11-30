# Glean: Notion connector (deletion threshold and non-ACL sources)

- **Link**: https://docs.glean.com/connectors/native/notion/about
- **Type**: vendor product documentation
- **Reliability**: known from search excerpts, not opened in full.

## Summary

Two behaviours matter. First, pages missing from a completed full crawl are deleted only if the number of deletions stays under a 10% threshold, which protects the index from a source error wiping most of the content. Second, the crawl-based Notion index is not permission-aware, because the crawl APIs do not expose document-level permission lists. For that case Glean offers a live mode that fetches permission-aware content at query time through per-user OAuth.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 2 Freshness and deletions | The mass-deletion threshold is a safeguard our design does not state yet. Candidate addition to §7.3 (failure handling). |
| 1 Permissions | Direct example of a source with low ACL fidelity served by a live per-user check, which is our rule in §6.3 point 3 and A-15. |
| 3 Heterogeneous sources | Shows that connectors have different capabilities, which our `Capabilities` contract (`acl_fidelity`) expresses. |

## Idea to consider

Add a "deletion circuit breaker" to reconciliation: if more than a set share of an item set disappears in one run, quarantine the deletions and alert instead of applying them. Applies to the Confluence experiment as well.
