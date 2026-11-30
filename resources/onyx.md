# Onyx (open-core enterprise search and AI platform)

- **Links**: https://onyx.app/ · https://github.com/onyx-dot-app/onyx · https://docs.onyx.app/
- **Type**: product documentation and source code
- **Reliability**: license files, README, pricing page, selected documentation pages and the permission code were read on 2026-11-28. Features not found in those pages are reported as "not found", which is not proof they are missing. Nothing was installed or tested.

## Summary

Zoom announced the acquisition of Onyx on 2026-10-23; Onyx says it stays standalone, open source and self-hostable ([Zoom](https://news.zoom.com/zoom-acquires-onyx-adding-open-source-enterprise-knowledge-search-to-zoom-ai-services/), [Onyx](https://onyx.app/blog/onyx-joins-zoom), both known from search excerpts). This is a factor for any adoption decision.

Onyx (formerly Danswer) is open core. Code outside the `ee` directories is MIT. Code under `backend/ee`, `web/src/ee` and `web/src/app/ee` is under the Onyx Enterprise License: free to modify for development and testing, but production use needs a paid, per-seat subscription.

Mirroring source permissions is a paid feature. The code is in `backend/ee/onyx/external_permissions`. In the Community Edition, connector documents are visible either to everyone or only to the owner of the connector credential. The Business plan is listed at 20 USD per user per month, billed annually; SCIM group sync and region-specific data processing are Enterprise, priced on request.

| Topic | What was found |
|-------|----------------|
| Index and stores | OpenSearch (moved from Vespa), PostgreSQL, Celery workers |
| Connectors | About 50; 16 listed as permission-syncing |
| Content refresh | Pull every 30 minutes by default |
| Deletions | Pruning every 7 days by default |
| Permission refresh | Per connector, 5 minutes to 30 minutes for most; 6 hours or 24 hours for a few (Zoom, Egnyte, Outlook documents) |
| Query-time authorization | ACL filter in the index, with the user's groups read at query time; a per-user check against the source only for Salesforce |
| MCP server | All editions; search, web search and URL fetch, under the token owner's permissions |
| Warehouse or metric queries, entity graph, agent-specific permission scope | Not found |

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 1 Permissions | Same shape as §6.3 points 1 and 3: index pre-filter on principal IDs, live check for a hard source. Default refresh intervals are above our 5-minute target (A-11). |
| 2 Freshness and deletions | Default pruning of 7 days is far from our 24-hour target. Intervals are configurable; the cost at the shorter values was not assessed. |
| 3 Heterogeneous sources | A readable reference implementation of connectors with different capabilities. |
| 6 Safe access for agents | Confirms MCP with the caller's own permissions. |

## Ideas to consider

- Add Onyx to the build-versus-buy comparison in system-design §8.1. It differs from the options there because it can be self-hosted in the company's own cloud.
- Consider it as a source of long-tail connectors or as a retrieval-quality benchmark.
- Reusing code: only the MIT part. Permission sync cannot be copied or run in production without a subscription.
