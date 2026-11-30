# AWS: enterprise search for agents with Bedrock Managed Knowledge Base

- **Link**: https://aws.amazon.com/blogs/machine-learning/build-enterprise-search-for-agents-with-amazon-bedrock-managed-knowledge-base/
- **Type**: vendor blog (AWS)
- **Reliability**: known from search excerpts, not opened in full. A product announcement, so read it for design ideas, not as neutral evidence.

## Summary

The post describes a managed knowledge base for agents on AWS. Per the excerpts, it adds real-time ACL checks against the source system on top of pre-retrieval filtering, so it does not rely on potentially stale or wrongly mapped ACL copies.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 1 Permissions at the moment of action | An AWS service combining index pre-filter and live source check is the same layering as our §6.3 points 1 and 3. Useful as external support for the design. |
| 6 Safe agent access | Shows a managed alternative to our gateway; relevant to the "build vs buy" discussion (§8.1, Amazon Q Business). |

## To do

Read the full post to find which sources support live checks and what latency cost it reports.
