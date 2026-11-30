# Assumptions

Every assumption has an ID that other documents cite. Each one states what is assumed, why, which open question from `requirement.md` it closes, how confident we are, and what changes if it turns out to be wrong.

Confidence levels:

- **High**: standard for a company of this kind, or directly implied by the problem.
- **Medium**: a reasonable default that a stakeholder could plausibly contradict.
- **Low**: a deliberate bet that has to be validated before implementation.

Production assumptions (`A-xx`) apply to the system design and must not be weakened to match the POC. POC simplifications (`P-xx`) apply only to the POC; each one cites the production assumption it simplifies.

## 1. Organization and scale

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-01 | We assume a mid-sized global company of about **1,500–2,500 employees**, with offices in the EU (Italy and other countries) and North America (Canada, US). | Anchors "global company" to a scale we can defend instead of a hypothetical one. | OQ-2, OQ-6 | Medium | At 50k+ employees, the design holds but per-tenant sharding, index partitioning and connector throughput need a second look. |
| A-02 | About **8–12 departments** own sources: Sales, Marketing, Customer Success, Product, Engineering, Data, Finance, People, Legal, IT. | Matches the departments named in the problem plus usual support functions. | OQ-1 | High | More departments mean more connectors, not a different design. |
| A-03 | There are about **30–60 source systems**, mostly SaaS. Typical categories: document and wiki platforms (Google Drive or SharePoint, Confluence, Notion), ticketing (Jira, Zendesk), CRM (Salesforce or HubSpot), HRIS (Workday, Personio or similar), ERP and finance (NetSuite, SAP), code (GitHub) and chat (Slack). The exact products are unknown, so the design stays vendor-agnostic. | Mid-size tech companies run a long tail of SaaS tools, each owned by one department. | OQ-1 | Medium | If most data sits in on-premise databases instead, CDC (Debezium-style) becomes the main connector type instead of APIs and webhooks. |
| A-04 | **Volumes.** Unstructured content: about 2–10 million items (documents, pages, tickets, files, including history), 5–20 TB of raw binaries, a few hundred GB of extracted text. Structured operational data: tens of millions of rows in the CRM and ticketing systems, of which agents need a selected subset and daily aggregates (tens of GB). Chunks: up to about 10⁸ in the long run, if long histories of tickets and chat are indexed. | Order-of-magnitude estimate for the size in A-01. | OQ-2 | Low | The number of embedded chunks is the most sensitive number. 10⁸ vectors of 1,024 dimensions are about 410 GB before indexes, which is where a single PostgreSQL cluster needs benchmarks (system design §8.3) and embedding cost dominates the budget. |
| A-05 | **Rate of change**: 0.5–2% of content items change per day (tens of thousands of events per day), with bursts of up to millions of events from bulk operations such as migrations, reorganizations or mass permission changes. | Normal editing activity plus occasional bulk operations. | OQ-2 | Low | Bursts are what sizes the ingestion queue and the re-embedding budget, not the daily average. |

## 2. Platform and existing infrastructure

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-06 | **AWS** is the primary cloud. LLM and embedding models are consumed through **Amazon Bedrock**. | Consistent with the provider chosen for the POC. Keeps data inside the company's cloud account and region. | OQ-14 | Medium | On GCP or Azure, the managed components change (Vertex AI, Azure OpenAI and equivalent stores); the architecture does not. |
| A-07 | A central **identity provider** (Okta or Entra ID) exists, with SSO and SCIM provisioning to most SaaS tools. Users are identified by a stable corporate identity (email or IdP ID). | Standard for a company of this size. Mapping principals across sources is impossible without it. | OQ-4, OQ-14 | High | Without a central IdP, identity resolution across sources becomes its own project and a top risk. |
| A-08 | **No governed data warehouse exists.** Structured data lives in the operational systems (CRM, ticketing, HRIS, ERP), and each department computes its own figures there or in spreadsheets. | Nothing in the problem mentions one, and building one is a project of its own, larger than this one. The knowledge base therefore imports the records and aggregates its agents need (A-22), and does not wait for a warehouse. | OQ-10, OQ-14 | Medium | If a warehouse exists or is built, its official metrics are exposed as an additional, optional query tool behind the same gateway, and the knowledge base stops computing the metrics that the warehouse owns. |
| A-09 | Sources are reachable through **APIs with service credentials** (OAuth apps or service accounts with read scope, including permission metadata). A few internal databases are reachable through private networking. **API rate limits** are the binding constraint, especially for the initial backfill. | Typical SaaS integration reality. | OQ-1 | High | If admin-level read scopes are not granted, permission mirroring is incomplete and those sources must be served through live, user-delegated queries only. |
| A-10 | The system is built and run by a **small platform team (4–6 engineers) with strong AWS experience**, with a data steward in each department. Connectors are added a few at a time. Because the team is small, AWS managed services are preferred where the cost difference is reasonable, and **fewer storage systems are preferred to specialized ones** until measurements show that one is needed. | Operational load is the hidden cost of this kind of system, and every additional store adds synchronization, backups, monitoring and failure modes. | OQ-14 | Medium | A larger team could run specialized engines (a search cluster, a warehouse, a graph database) from the start. |

## 3. Freshness ("current")

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-11 | "Current" is defined as **freshness SLOs per class of change**, not as real time: | The problem gives no number. Tiered targets let us spend on freshness where it matters. A source that needs a tighter target is synchronized more often by its own connector; 24 hours is acceptable in general for deletions without events. Mass destructive changes held for confirmation are an accepted exception to these targets. | OQ-3 | Low | Stricter targets push more sources toward live federation (A-22) and raise cost. |
|  | – **permission revocations**: effective within 5 minutes, or checked live for sensitive classes (see A-15); |  |  |  |  |
|  | – **content changes from sources with change events**: p95 within 15 minutes; |  |  |  |  |
|  | – **content changes from polled sources**: within 1 hour; |  |  |  |  |
|  | – **deletions from sources without delete events**: within 24 hours, via reconciliation; |  |  |  |  |
|  | – **erasure requests** (GDPR and similar): all derived artefacts purged within 24 hours. |  |  |  |  |
| A-12 | The knowledge base does not hide staleness. Every answer carries `as_of` / `last_synced_at` per source, and content past its SLO is flagged to the agent instead of being silently served. | Agents, and the humans behind them, can only judge currency if they can see it. | OQ-3 | High | — |

## 4. Identity and authorization ("authorized at the moment they act")

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-13 | By default, an agent acts **on behalf of a human principal** (the user who invoked it). Autonomous or scheduled agents run under a **service identity** with an explicit, narrower scope and a named human sponsor. | An agent never sees more than the identity it acts for: the user's permissions, or the service account's permissions when it runs on its own. Without a principal, "authorized" has no subject. Delegation is the only model that keeps users from seeing through an agent what they could not see directly. | OQ-4 | Medium | If the company wants agents with broader access than their users (for example an HR agent answering from data the user cannot open), that needs an explicit "purpose-based" policy, approved per agent, with output filtering. |
| A-14 | **Effective permission = source permissions ∩ central policy ∩ agent scope.** Source permissions are the baseline. The knowledge base **never broadens** access; central policy can only restrict further (for example by PII class or by agent purpose). Central policy is based on the groups and policies defined in the central identity provider (A-07). | The source owners stay authoritative, which respects departmental ownership (FR-1). | OQ-5 | Medium | A central-only model would be simpler but would diverge from sources and create two places to manage access. |
| A-15 | Not every source exposes its permissions faithfully through its API (field-level security in HRIS, complex CRM sharing rules). For those, the knowledge base does not mirror permissions. It either queries the source **live with the user's delegated token**, or restricts access to a coarse group defined in central policy. | Mirroring permissions badly is worse than not mirroring them. | OQ-5 | High | — |
| A-16 | Source principals (users and groups) can be mapped to IdP identities through email or SCIM IDs. **A principal that cannot be mapped is denied, never allowed.** | Fail closed. | OQ-5 | High | If many external or guest principals exist, an explicit mapping table becomes necessary. |

## 5. Compliance, residency and deletion

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-17 | GDPR applies to EU employees and EU personal data. Canadian (PIPEDA) and US state privacy laws apply to North American data. **The system is deployed in a single AWS region in the EU (Frankfurt, `eu-central-1`)**, and all data, North American data included, is stored and processed there. Models are called through EU inference profiles, so requests stay in EU regions. Items keep a region attribute, so a second region can be added later without changing the model. | EU personal data then never leaves the EU by construction. We assume that the North American laws allow employee and business data to be stored in the EU under contractual safeguards. One deployment is what a team of 4–6 engineers can run (A-10), and cross-department queries never join data across regions. The extra latency for North American users (about 100 ms) fits the 1.5 s target (A-28). | OQ-6 | Medium | If a North American law or customer contract requires local storage, a second region is added for that data, with cross-region queries limited to non-personal knowledge. Whether that is needed is a legal decision, not an engineering one. |
| A-18 | A deletion in a source means a **hard delete of every derived artefact**: chunks, embeddings, graph nodes and edges, caches, LLM-generated summaries and evaluation samples. The raw landing zone keeps versions only for a retention period per data class, and erasure requests purge it as well. Audit logs keep identifiers and hashes, not content. Mentions of a person inside the free text of other documents are erased on a best-effort basis. | Derived artefacts are where deletion usually leaks. | OQ-7 | High | — |
| A-19 | Company data sent to a language model **is not used to train it**. The design takes this as given for Amazon Bedrock. | The AWS data protection terms for Bedrock state it, and it is a precondition for processing company data. | OQ-6 | High | Sensitive classes must use a different inference path or be excluded from LLM processing. |

## 6. Scope of the knowledge base

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-20 | **Agents only read.** Writing back to sources (creating tickets, updating records) is out of scope; it belongs to separate action tools with their own authorization and approval flows. | The problem asks for knowledge access. Mixing reads and writes widens the security surface and the blast radius. | OQ-8 | Medium | If write-back is required, the access layer gains an action gateway with human-in-the-loop approval. |
| A-21 | Content is **multilingual**: mostly English, plus Italian, French (Canada) and other EU languages. Queries and documents can be in different languages. | Follows from the office locations in A-01. | OQ-9 | High | — |
| A-22 | "Knowledge" covers two different kinds of data, served differently but stored in the same database: | Document retrieval cannot answer "pipeline value by feature request this quarter" reliably: a search returns the most relevant results, not all matching records, and a model adds numbers badly. Aggregations must run in the database, over every authorized record. | OQ-10 | Medium | If agents only ever need document retrieval, the operational tables are not built and the design reduces to the content and graph surfaces. |
|  | – **content** (policies, wiki pages, documents, ticket descriptions, specs): materialized, enriched, chunked and embedded for search; |  |  |  |  |
|  | – **operational data** (deals, tickets, story points, headcount): the records and daily aggregates that agents need, **imported** into typed tables and queried through typed tools with SQL. Not every row of every system: billions of events stay in their source, and only their aggregates are imported. Sources whose permissions cannot be mirrored are queried live instead (A-15). |  |  |  |  |
| A-23 | Content has a **system of record per content type** (for example: HR policies are authoritative only in the HR policy space; copies elsewhere are not). Duplicates and outdated copies exist and must be ranked down or excluded. | Contradictory copies are the most common cause of wrong answers in enterprise retrieval. | OQ-11 | Medium | Without designated systems of record, accuracy (QP-1) depends on heuristics only. |
| A-24 | Content formats include HTML or wiki pages, Office documents, PDFs (some scanned and needing OCR), spreadsheets and ticket records. HR policies carry, or can be given, **metadata about applicability**: country, employment type, effective date, owner. | Needed to answer "which policy applies to *me*". | OQ-1 | Medium | If policies have no structured applicability, it has to be extracted by an LLM and reviewed, which is an accuracy risk. |

## 7. Semantics and schema evolution

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-25 | Each department **owns the definitions of its own concepts**. A small **core model** (Person, Team, Location, Customer, Product, Feature, Project, Document, Policy) is owned by the platform team together with the department stewards. When departments define the same concept differently, both definitions are kept as distinct, namespaced concepts with an explicit mapping; they are never merged silently. | Forcing one global schema across departments fails politically and technically. Silent merges produce confidently wrong answers. | OQ-11 | Medium | — |
| A-26 | Source schemas may change. **Additive changes** are absorbed automatically. **Breaking changes** cause the connector to quarantine affected records, keep serving the last valid version flagged as stale, and alert the owning team, which fixes the connector as part of normal integration maintenance. | "Without manual intervention" is realistic for data changes, not for schema changes. We challenge that part of FR-4 explicitly. | OQ-12 | High | — |

## 8. Access layer

| ID | Assumption | Rationale | Closes | Conf. | If wrong |
|----|------------|-----------|--------|-------|----------|
| A-27 | Agents connect through **MCP** as the primary protocol, with an equivalent HTTP API for clients that do not speak MCP. | MCP is the emerging standard for exposing tools to agents across frameworks and vendors. | OQ-13 | Medium | Any protocol works; the important part is one consistent contract (FR-3). |
| A-28 | **Interactive agents**: p95 retrieval latency of 1.5 seconds or less, excluding LLM generation; 99.9% availability for the access layer. **Batch agents** (for example roadmap generation) tolerate seconds to minutes per query. | Chat users notice latency; batch agents do not. | OQ-13 | Low | Tighter latency limits how much live federation and live permission checking is affordable. |
| A-29 | Peak load is about **50 retrieval requests per second**: a few thousand employees, several agents, several tool calls per agent turn. | Small in absolute terms. The hard parts are freshness and authorization, not throughput. | OQ-13 | Low | — |

## 9. POC simplifications

Each simplification relaxes the production assumption it cites.

| ID | Simplification | Relaxes |
|----|----------------|---------|
| P-01 | One use case: the **HR policy chatbot** (EX-1). | — |
| P-02 | Two mocked sources. (1) A folder of Markdown policy documents with front matter (country, audience, employment type, effective date, owner, allowed groups), standing in for a document platform such as Confluence or Google Drive. (2) A JSON or CSV employee directory (country, department, role, employment type, groups), standing in for the HRIS. | A-03, A-09, A-24 |
| P-03 | Change detection through **polling plus content hashing**. Deletions are detected through **full reconciliation** on every sync cycle. Webhooks and CDC are not implemented. | A-11 |
| P-04 | The caller's identity is passed explicitly (CLI argument or request header) and trusted. There is no IdP and no delegated token. | A-07, A-13 |
| P-05 | Permissions come only from the policy front matter and from the directory groups. No central policy engine. | A-14, A-15 |
| P-06 | One local PostgreSQL instance with pgvector, started with Docker Compose, holds items, chunks, embeddings, permissions, sync state and audit, as in production. No managed cluster, read replicas or partitions, and raw versions are kept in PostgreSQL instead of S3. | A-10 |
| P-07 | Answers, embeddings and reranking use **Amazon Bedrock** (a Claude model for answers, a Bedrock embedding model, Cohere Rerank) in one region. A deterministic offline fake provider exists so that tests run without AWS credentials. | A-06, A-17 |
| P-08 | Volumes are tens of policy documents and about 50–200 employees. Content is mostly English, with at least one non-English document to exercise multilingual retrieval. | A-04, A-21 |
| P-09 | Single region, as in production (A-17), but local instead of AWS. Deletion covers chunks, embeddings and the raw copy; there are no caches or summaries to purge. | A-17, A-18 |
| P-10 | The access layer is an **MCP server**, plus a small CLI client to demonstrate the flow. | A-27 |
| P-11 | Quality is evaluated with a small golden set (about 20–30 questions), including permission-leak tests and freshness tests (edit, then delete, then ask again). | — |
