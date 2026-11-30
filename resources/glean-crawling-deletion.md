# Glean: how deletions are detected in connectors

- **Link**: https://docs.glean.com/connectors/crawling-deletion
- **Type**: vendor product documentation
- **Reliability**: known from search excerpts, not opened in full. Documentation of a product, so it describes Glean's behaviour, not a general standard.

## Summary

Glean handles deletions in two ways. Sources that emit deletion events through APIs or webhooks (the excerpts name SharePoint, Google Drive, Box, Slack and Confluence) have content removed from the index after the notification is processed, typically within minutes to a few hours. For sources without such events, scheduled full crawls find and remove stale content. If a notification is lost, the deleted item stays in the index until the next full crawl, and admins can hide documents manually in the meantime.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 2 Freshness and deletions | Same two-path model as ours: events as the fast path, full reconciliation as the guarantee (system-design §4.2, §7.1, §7.2). |
| 2 Freshness and deletions | The "lost event leaves a ghost document" window supports our tiered deletion SLO (15 min on events, 24 h on reconciliation, A-11) and the deletion verifier (§7.4). |
| 1 Permissions | A manual "hide document" control is a possible emergency measure to add next to our fail-closed rule (§6.3). |

## Idea to consider

A fast manual hide for urgent removals while waiting for reconciliation.
