# Microsoft ISE: document-level access for RAG over SharePoint

- **Link**: https://devblogs.microsoft.com/ise/sharepoint-doc-level-access/
- **Type**: engineering blog (Microsoft ISE), April 2026
- **Reliability**: known from search excerpts, not opened in full. First-party engineering team, so likely the most concrete of the permission sources.

## Summary

Per the excerpts, materialized permissions go stale, so the post recommends periodic re-ingestion. It also warns that unexpanded groups cause silent overexposure. A related comparison in the search results notes that syncing users and groups alone does not carry SharePoint item-level ACLs or sensitivity labels.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 1 Permissions at the moment of action | Names the failure modes we must test: stale mirror and unexpanded groups. We expand groups at query time (system-design §6.3 point 1), which addresses the second. |
| 3 Heterogeneous sources | Item-level ACLs and labels are source-specific work, which is why connectors import ACLs and not only identities (§4.4). |

## To do

Open the post and extract the concrete approach to expanding nested groups and the refresh frequency it suggests. This is the best candidate for a deeper write-up on challenge 1.
