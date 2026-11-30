# AWS: rethinking access control for RAG with Amazon Quick and Bedrock

- **Link**: https://aws.amazon.com/blogs/machine-learning/rethinking-access-control-for-rag-with-amazon-quick-and-amazon-bedrock/
- **Type**: vendor blog (AWS)
- **Reliability**: known from search excerpts, not opened in full.

## Summary

AWS describes real-time ACL checks added on top of existing pre-retrieval filtering for Amazon Quick and Bedrock Knowledge Bases, checking permissions with the authoritative source at query time to avoid stale or incorrectly mapped ACL data.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 1 Permissions at the moment of action | Another statement of the "mirror plus live check" pattern. It also frames the problem as stale or wrongly mapped ACLs, which are our two risks (A-15 and A-16 in assumptions). |

## To do

Check whether it explains the cost of the live check, and for which sources it is available.
