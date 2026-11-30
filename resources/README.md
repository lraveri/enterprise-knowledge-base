# Resources

External material that informs the design: engineering blogs and documentation about systems close to ours. One file per resource, each with the link, a summary, how reliable our reading is, and the challenge it relates to.

These are background notes, not specs. Nothing here is an assumption of the design. Where the design cites one of these sources, it should name the file.

## The challenges

Numbering used in every file. The first two are the hardest and matter most for the discussion.

| # | Challenge | Where the design answers it |
|---|-----------|-----------------------------|
| 1 | Permissions correct at the moment the agent acts (QP-3) | system-design §4.4, §6.3 |
| 2 | Keeping knowledge current, especially deletions (FR-4, QP-2) | §4.2, §7 |
| 3 | Heterogeneous sources | §4, §8.2 C1 |
| 4 | Knowledge model across departments | §5 |
| 5 | Retrieval quality | §8.2 C6, T6 |
| 6 | Safe access for agents | §6 |
| 7 | Quality evaluation and monitoring | §10 |
| 8 | Scale and cost | §8, §9 |

## Index

| Resource | Type | Read in full | Challenges |
|----------|------|--------------|------------|
| [Dropbox Dash: knowledge graphs, MCP, DSPy](dropbox-dash-knowledge-graphs-mcp-dspy.md) | engineering blog | yes | 3, 4, 5, 6, 7, 8 |
| [Dropbox Dash: context engineering](dropbox-dash-context-engineering.md) | engineering blog | yes | 5, 6, 8 |
| [Dropbox Dash security whitepaper](dropbox-dash-security-whitepaper.md) | vendor whitepaper | no | 1, 2 |
| [Glean: crawling deletion](glean-crawling-deletion.md) | vendor docs | no | 1, 2 |
| [Glean: Notion connector](glean-notion-connector.md) | vendor docs | no | 1, 2, 3 |
| [Glean: Indexing SDK architecture](glean-indexing-sdk-architecture.md) | vendor docs | no | 2, 3 |
| [AWS: Bedrock Managed Knowledge Base](aws-bedrock-managed-kb-enterprise-search.md) | vendor blog | no | 1, 6 |
| [AWS: fine-grained access control](aws-bedrock-kb-fine-grained-access.md) | vendor blog | no | 1, 6 |
| [AWS: rethinking access control for RAG](aws-quick-rethinking-access-control-for-rag.md) | vendor blog | no | 1 |
| [Microsoft ISE: SharePoint document-level access](microsoft-ise-sharepoint-doc-level-access.md) | engineering blog | no | 1, 3 |
| [DataRobot: ACL Hydration](datarobot-acl-hydration.md) | vendor announcement | no | 1 |
| [Onyx](onyx.md) | product docs and source code | partly | 1, 2, 3, 6 |
| [Open-source alternatives to Onyx](open-source-alternatives.md) | repository metadata and READMEs | no | 1, 3, 4 |

## What the sources give us

- **Challenges 1 and 2 have no first-party engineering post from a large company in this set.** The Dropbox posts do not cover permissions or deletions. The best material is vendor documentation (Glean, AWS) and one Microsoft engineering post. This is a gap to say openly in the discussion.
- **Adopted in the design**: a mass-deletion threshold (Glean, Notion connector; system-design §7.3). **Not yet in the design**: a manual hide for urgent removals while waiting for reconciliation (Glean).
- **Confirmations of design choices**: index over federated retrieval (Dropbox), a single narrow access layer for agents (Dropbox, AWS), mirror plus live check for permissions (AWS, Glean), events plus full reconciliation (Glean).

## Reliability

"Read in full" means the page was opened and read. Everything else is known only from search result excerpts and must be opened before it is cited as evidence. Vendor posts describe their own product.

## Searched but nothing usable

No engineering post on this topic was found for Airbnb, Uber, Spotify, Atlassian or Shopify. Generic consultancy and blog posts on permission-aware RAG were left out.
