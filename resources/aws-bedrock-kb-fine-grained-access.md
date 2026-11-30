# AWS: fine-grained access control for Bedrock Managed Knowledge Base tools

- **Link**: https://aws.amazon.com/blogs/machine-learning/fine-grained-access-control-for-amazon-bedrock-managed-knowledge-base-tools/
- **Type**: vendor blog (AWS)
- **Reliability**: known from search excerpts, not opened in full.

## Summary

Per the excerpts, a request interceptor injects the verified user identity into each call, a policy layer (AgentCore Policy) validates it independently, and a resource-based policy restricts direct access to the knowledge base. Results are scoped to the user whose identity was injected.

## Link to our challenge

| Challenge | How this resource helps |
|-----------|-------------------------|
| 6 Safe agent access | Close to our gateway design: delegated user identity (OAuth token exchange with an `act` claim), central policy in Cedar, and no direct access to the stores (system-design §6.2, §6.3). |
| 1 Permissions | Policy validated independently of the retrieval layer supports our "post-check" and fail-closed steps. |

## To do

Read the full post for how the interceptor is wired, then compare with our token-exchange design.
