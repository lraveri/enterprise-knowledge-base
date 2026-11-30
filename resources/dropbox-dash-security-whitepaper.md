# Dropbox Dash security architecture whitepaper

- **Link**: https://www.dropbox.com/cms/content/dam/dropbox/warp/en-us/dash/Dash-Security-Architecture-Overview_Whitepaper.pdf
- **Type**: vendor security whitepaper (PDF)
- **Reliability**: known only from search excerpts, not opened in full. Treat the points below as unverified until read.

## Summary

According to the excerpts, connectors are Dropbox services that index content from cloud apps (Dropbox, Google Workspace, SharePoint, OneDrive and others) and run incremental refreshes so recent versions stay searchable. Content is de-duplicated, enriched and protected as it enters the search index and the metadata graph. Dash is said to respect the permissions already set in each connected tool, and the paper notes that permission-based results depend on fresh content.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 1 Permissions at the moment of action | Source of a claim that permission-correct results depend on freshness, which is our argument for permission events as first-class (system-design §4.4). |
| 2 Freshness and deletions | Mentions incremental refresh as the update mechanism. |

## To do

Open the PDF and check whether it says how permissions are synced and how deletions are handled. If so, this becomes the best Dropbox source for challenges 1 and 2.
