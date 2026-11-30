# System design: Enterprise knowledge base for AI agents

This describes the production system at the scale and under the constraints stated in `assumptions.md`. It is not simplified to match the POC. Assumptions are cited as `A-xx`, requirements as `FR-x` and `QP-x`.

## 1. Problem framing

### 1.1 What the system must guarantee

The problem calls for knowledge that is **accurate, current and authorized at the moment an agent acts** (QP-1…3). Those three properties drive the design more than any component choice:

- **Authorized at the moment of action** rules out designs that check permissions only at ingestion time. Group memberships and ACLs change after content is indexed, so authorization has to be evaluated, at least partly, at query time.
- **Current** has no number in the problem. We turn it into per-change-type SLOs (A-11) and make staleness visible to agents (A-12) instead of promising real time.
- **Accurate** depends less on the model than on the data. Outdated copies, duplicates and conflicting definitions between departments are the main source of wrong answers. Provenance, systems of record (A-23) and explicit concept mappings (A-25) address that.

### 1.2 Where we question the problem statement

1. **"A knowledge base" suggests one kind of knowledge. There are three, and they need different access, not different stores.** The HR chatbot (EX-1) needs document retrieval. The roadmap agent (EX-2) needs relations and aggregates: which customers asked for which feature, pipeline value per feature, story points per epic. A search returns the most relevant results, not every matching record, and LLMs add numbers badly over retrieved text. The design therefore gives agents **three ways to access knowledge behind one access layer** (A-22):
   - **search** the content (semantic and keyword search over chunks);
   - **query** structured operational data (typed queries that aggregate in the database);
   - **explore** the entity graph that connects departments.

   All three live in **one PostgreSQL database** (Aurora PostgreSQL in production). Content, embeddings, entities, operational records and permissions can then be updated in one transaction and joined in one query.
2. **"Without manual intervention" holds for data changes, not for schema changes** (A-26). We automate additions, edits, deletions and permission changes. Breaking schema changes are detected and contained automatically, but a human fixes them.
3. **"Authorized" needs a subject.** We assume agents act on behalf of a user and never see more than that user, or, when they run on their own, more than their service account (A-13, A-14). Agents with broader access would be a policy decision with real consequences, to be taken explicitly, never designed around silently.
4. **Build versus buy is a real question.** Products such as Amazon Bedrock Managed Knowledge Base or Glean already ship connectors with permission mirroring. They are built to retrieve relevant information; EX-2 also needs deterministic aggregations and joins across departments, which retrieval does not give. §8.1 explains why we propose a platform the company owns, built on AWS services, what we still buy, and what is still worth trying.
5. **Specialized stores are not justified yet.** A search cluster, a warehouse and a graph database would each be best in their own domain, but at about 50 requests per second (A-29) and with 4–6 engineers (A-10), the hard problems are ingestion, freshness and authorization, not storage throughput. One PostgreSQL database is good enough for all three kinds of knowledge, removes synchronization between stores, and scales in steps (§8.3). A workload moves to a specialized engine only when benchmarks or production metrics show that PostgreSQL is the limit.

## 2. Architecture overview

Data connection (§4) addresses FR-1, knowledge representation (§5) FR-2, agent access (§6) FR-3 and self-maintenance (§7) FR-4.

The system has two planes:

- the **data plane** moves content from sources to agents;
- the **control plane** knows which sources, schemas, principals, agents and policies exist, and how healthy everything is.

| # | Component | Responsibility |
|---|-----------|----------------|
| C1 | **Connectors** | One per source system. Detect changes (events, deltas, CDC), fetch content and permissions, enumerate IDs for reconciliation. |
| C2 | **Ingestion orchestrator** | Schedules connector work: backfills, incremental syncs, reconciliation. Enforces rate limits; retries; keeps cursors. |
| C3 | **Raw landing zone** | Immutable, versioned copy of what each source returned, in the EU region. Used for replay, audit and debugging. |
| C4 | **Change bus** | Carries change events (upsert, delete, ACL change, principal change) from connectors to processing, with fan-out. |
| C5 | **Processing pipeline** | Turns raw records into knowledge: parse, normalize, classify, enrich, link entities, chunk, embed. |
| C6 | **Content search** | Chunks with their embeddings and full-text vectors, searched by keyword and by similarity, filtered by the item ACL, region, data class and effective dates. |
| C7 | **Entity graph** | Core entities (Person, Team, Customer, Feature, …) and the relations between them, across departments. |
| C8 | **Operational data** | Typed tables of the records and daily aggregates agents need, imported from the sources (A-22), and the predefined queries over them. |
| C9 | **Permission service** | Principals, group memberships, item ACLs mirrored from sources, central policies. Answers "can principal P see item I now?" |
| C10 | **Knowledge gateway** | The single access layer for agents (MCP and HTTP). Authentication, retrieval, authorization, citations, freshness, audit. |
| C11 | **Catalog and control plane** | Registry of sources, owners, data contracts, SLOs, sync state, agent registrations and their scopes. |
| C12 | **Observability and evaluation** | Metrics, traces, freshness canaries, evaluation suites, audit log, alerting. |

C6, C7, C8, the ACL mirror of C9 and C11 are **schemas of one Aurora PostgreSQL cluster**, the knowledge store. They stay separate components in the code, behind their own interfaces, so a workload can move to a specialized engine later without changing the rest (§8.3).

## 3. Diagrams

### 3.1 System diagram (components, data flow, transformations)

![Production architecture](../docs/system-architecture.drawio.png)

The PNG embeds its draw.io source: open it in draw.io to edit. The same diagram as Mermaid text, readable in any Markdown viewer:

```mermaid
flowchart TB
  subgraph SRC["Source systems (owned by departments)"]
    S1["Docs & wikis<br/>Drive / SharePoint / Confluence"]
    S2["Ticketing<br/>Jira / Zendesk"]
    S3["CRM<br/>Salesforce"]
    S4["HRIS<br/>Workday / Personio"]
    S5["Internal DBs"]
    IDP["Identity provider<br/>Okta / Entra ID"]
  end

  subgraph ING["Ingestion"]
    C1["C1 Connectors<br/>webhook · delta poll · CDC<br/>· ID enumeration"]
    C2["C2 Orchestrator<br/>Step Functions: backfill, sync,<br/>reconciliation, rate limits"]
    C3[("C3 Raw landing zone<br/>S3, versioned, EU region")]
    C4[["C4 Change bus<br/>SNS + SQS"]]
  end

  subgraph PROC["C5 Processing pipeline"]
    T1["T1 Parse & extract<br/>parsing libraries, Textract"]
    T2["T2 Normalize<br/>to KnowledgeItem<br/>+ contract validation"]
    T3["T3 Classify<br/>data class, PII, region"]
    T4["T4 Enrich<br/>language, applicability,<br/>dedup, system of record"]
    T5["T5 Link entities<br/>IDs first, LLM second"]
    T6["T6 Chunk<br/>structure-aware,<br/>contextual headers"]
    T7["T7 Embed<br/>Bedrock multilingual"]
  end

  subgraph STORE["Knowledge store: Aurora PostgreSQL (writer + read replicas)"]
    C6[("C6 Content search<br/>chunks, pgvector, full text")]
    C7[("C7 Entity graph<br/>node and edge tables")]
    C8[("C8 Operational data<br/>typed tables, aggregates")]
    C9[("C9 ACL mirror<br/>principals, memberships")]
  end
  AVP["C9 Central policies<br/>Verified Permissions"]

  subgraph ACCESS["Access"]
    C10["C10 Knowledge gateway<br/>MCP + HTTP<br/>search · query · explore"]
  end

  AG["AI agents<br/>HR chatbot, roadmap agent, …"]

  subgraph CTRL["Control plane & quality"]
    C11[("C11 Catalog<br/>sources, contracts, SLOs,<br/>cursors, agent registry")]
    C12["C12 Observability & eval<br/>canaries, golden sets,<br/>audit log, alerts"]
  end

  S1 & S2 & S3 & S4 & S5 --> C1
  IDP -->|"users, groups (SCIM)"| C1
  C2 -->|schedules| C1
  C1 -->|raw payload| C3
  C1 -->|"change events:<br/>upsert / delete / acl / principal"| C4
  C4 --> T1 --> T2 --> T3 --> T4 --> T5 --> T6 --> T7
  C3 -.->|replay| T1
  T7 -->|"one transaction per item:<br/>content, chunks, ACL"| C6
  T5 -->|"entities, relations"| C7
  T2 -->|"records, aggregates"| C8
  C4 -->|"acl & principal events"| C9
  AG <-->|"MCP tools<br/>(user-delegated token)"| C10
  C10 -->|"hybrid search,<br/>ACL filter in the query"| C6
  C10 -->|"entity lookup / traversal"| C7
  C10 -->|"typed queries,<br/>row-level security"| C8
  C10 -->|"principals"| C9
  C10 -->|"central policy check"| AVP
  C10 -.->|"live recheck for<br/>sensitive classes"| C1
  C11 -.-> C2
  C11 -.-> C10
  C1 & T7 & C10 -.->|"metrics, traces, audit"| C12
```

### 3.2 Query flow (agent asks a question)

```mermaid
sequenceDiagram
  autonumber
  actor U as Employee
  participant A as Agent (HR chatbot)
  participant G as Knowledge gateway
  participant P as Permission service
  participant I as Content search (PostgreSQL)
  participant S as Source (live recheck)

  U->>A: "How many days of parental leave do I get?"
  A->>G: search_knowledge(query) with token {sub: user, act: agent}
  G->>G: validate token, load agent scope from registry
  G->>P: principals(user) = user + groups (fresh), attributes (country, employment type)
  G->>I: hybrid search, in the same query: item ACL ∩ principals,<br/>region, data class, applicability(country), effective date
  I-->>G: candidate chunks
  G->>G: rerank, boost system of record, dedupe
  G->>P: check(user, agent, items) under central policy
  opt sensitive data class
    G->>S: live permission check as user
  end
  G-->>A: evidence: chunks + citations + as_of + staleness flags
  A-->>U: grounded answer with sources
  G->>G: audit log (principal, agent, query hash, item ids)
```

### 3.3 Delete flow (record removed in the source)

```mermaid
sequenceDiagram
  autonumber
  participant Src as Source system
  participant C as Connector
  participant R as Reconciliation job
  participant B as Change bus
  participant W as Processing workers
  participant K as Knowledge store (PostgreSQL)
  participant L as Raw landing zone
  participant V as Deletion verifier

  alt source emits delete events
    Src-->>C: webhook / delta: item X deleted
    C->>B: delete(X, source_version)
  else source emits no delete events
    R->>Src: enumerate current IDs
    R->>R: diff with catalog: X missing
    R->>B: delete(X, detected_by=reconciliation)
  end
  B->>W: delete(X)
  W->>K: one transaction: delete item X; chunks, ACL rows,<br/>graph node and edges cascade
  W->>L: tombstone X (purge immediately if erasure request)
  W->>V: register deletion(X)
  V->>K: verify no row references X
  V->>L: verify X is tombstoned or purged
```

## 4. Data connection

### 4.1 Connector contract

Every source is integrated through the same contract, whatever its protocol. The rest of the system never depends on a specific source.

| Operation | Purpose |
|-----------|---------|
| `changes(cursor) → events, cursor'` | Incremental changes since a cursor: from webhooks, delta APIs or CDC. |
| `fetch(item_id) → raw record` | Current state of one item: content, metadata, version. |
| `acl(item_id) → principals` | Who can read the item, in the source's own terms (users, groups, roles, sharing links). |
| `enumerate() → stream of (item_id, version)` | Full ID listing, used for reconciliation and to detect deletions. |
| `principals() → users, groups, memberships` | Source-local principals, for mapping to IdP identities (A-16). |
| `capabilities()` | What the source supports: events, delta, delete events, ACL fidelity, rate limits. Drives scheduling and the authorization mode (§6.3). |

Each connector registers a **data contract** in the catalog (C11): the schema it emits, the owning department, the steward, the freshness SLO and the ACL fidelity level.

### 4.2 Change detection strategies

Sources differ in what they offer, so a connector combines up to three mechanisms:

1. **Push (webhooks, event subscriptions, platform events).** Lowest latency. We treat events as **hints, not truth**: an event triggers `fetch()` of the current state. This removes problems with out-of-order or partial event payloads.
2. **Pull (delta APIs with cursors, or `updated_since` polling).** Used when there are no events, or as a safety net that catches missed events.
3. **CDC with AWS Database Migration Service on internal databases** (A-09). Reads the database's change log, including deletes.

On top of these, **reconciliation** runs for every source: a scheduled `enumerate()` compared against the catalog. It is the only reliable way to detect deletions in sources that emit no delete events, and it measures how many changes the event path missed (§10.3). It runs daily by default; hourly for small or critical sources.

### 4.3 Throughput, backfill and rate limits

- **Two lanes per source**: an *incremental* lane and a *backfill* lane, with separate rate-limit budgets. A multi-week initial backfill must never delay freshness for live changes (A-09).
- The orchestrator (C2) holds each source's rate-limit budget and adapts to `429` and `Retry-After` responses.
- Connectors are stateless workers. Cursors and progress live in the orchestrator's durable state, so a crash resumes instead of restarting.

### 4.4 Identity and permission ingestion

- The IdP connector imports users, groups and memberships through SCIM or the IdP API (A-07). That is the identity backbone.
- Each source connector also imports its own principals and maps them to IdP identities, through email or SCIM external IDs. **A principal that cannot be mapped is denied** (A-16), and the mapping failure rate is a monitored metric (§10.3).
- Permission changes are **first-class events**, not side effects of content updates: a sharing change in Drive produces an `acl_changed` event, and the item is not re-embedded.

### 4.5 Which connectors first

A team of 4–6 engineers (A-10) cannot build and maintain 30–60 high-quality connectors together. We therefore:

- **build first** the connectors for the ~8–10 sources that carry the most value or the most complex permissions (document platform, wiki, CRM, HRIS, ticketing, IdP);
- **add the other sources as needed**. Until then they are served by live federation (A-15), or not at all.

Rejected: building everything at once (beyond the team's capacity), and buying the long tail from a connector or unified-API vendor (an external service outside the AWS stack, and its permission export would have to be verified source by source). The cost of this choice is that secondary sources are covered later.

## 5. Knowledge representation

### 5.1 Three surfaces, one database, one identity scheme

| Surface | Holds | Agent access | Answers | Example |
|---------|-------|--------------|---------|---------|
| Content (C6) | Chunks of documents, pages, ticket descriptions, with embeddings and full-text vectors | Search | "What does the policy say?" | Parental leave policy, Italy. |
| Entity graph (C7) | Core entities and relations across departments | Explore | "What is connected to what?" | Customer *Acme* → requested → Feature *Bulk export* → implemented by → Epic *ENG-412*. |
| Operational data (C8) | Imported records and daily aggregates, in typed tables | Query | "How much? How many? Trend?" | Open pipeline value of customers requesting *Bulk export*; story points completed last quarter per team. |

A single source record can feed more than one surface. A Jira issue, for example, becomes chunks of its description (content), an `Issue` node linked to its epic and to the customers it mentions (graph), and a row with status, story points, team and dates (operational data).

All three share **stable global identifiers**: `<source>:<type>:<native_id>`, for example `salesforce:account:0015g00000XYZ` or `confluence:page:123456`. Every chunk, node and metric row can be traced back to a source record, which is the basis for citations, deletion and authorization.

### 5.2 Canonical item model

Every content record, whatever its source, is normalized (T2) into a `KnowledgeItem`:

```yaml
KnowledgeItem:
  id: confluence:page:123456
  source: confluence
  source_url: https://wiki.example.com/pages/123456
  type: policy
  title: Parental leave — Italy
  language: it
  owner_department: people
  system_of_record: true
  data_class: internal
  region: eu
  version: 17
  source_updated_at: 2026-10-02T09:14:00Z
  synced_at: 2026-10-02T09:16:41Z
  acl:
    fidelity: exact
    principals: [group:okta:all-employees-it, group:okta:people-team]
  applicability:
    countries: [IT]
    employment_types: [employee]
    effective_from: 2026-01-01
    effective_to: null
    supersedes: confluence:page:98765
  entities: [core:location:IT, core:policy_area:parental_leave]
  content:
    sections:
      - path: [Eligibility]
        text: "..."
      - path: [Duration, Mandatory leave]
        text: "..."
```

Design notes:

- **Sections are kept**, not flattened into plain text, so chunks follow the document's structure and citations can point to a section.
- **`applicability` and `supersedes`** are what let the HR chatbot answer "which policy applies to *me* today" instead of "a policy that mentions this word". They come from source metadata when available, otherwise from LLM extraction with a confidence score; low-confidence values go to steward review (A-24).
- **`acl.fidelity`** (`exact`, `coarse` or `none`) records how faithfully the source's permissions were mirrored, and decides the authorization mode at query time (§6.3).
- **`system_of_record`** marks the authoritative copy (A-23). Non-authoritative copies are ranked down, or excluded for some types such as policies.

### 5.3 Chunks

Chunks are derived from sections (T6):

- split on structure first (headings, list items, table rows), then on size, targeting about 300–800 tokens;
- each chunk carries a **contextual header**, for example `Parental leave — Italy › Duration › Mandatory leave`, prepended before embedding. Short chunks taken out of context are a major retrieval failure mode;
- each chunk **inherits the item's ACL, region, data class and applicability**, so filters work at chunk level without joins;
- each chunk records the embedding model and version that produced its vector, so re-embedding can be planned and verified (§7.5).

### 5.4 Entity graph and cross-department relations

The graph holds a **small core model** owned by the platform team with department stewards (A-25):

```text
Person ─memberOf→ Team ─partOf→ Department
Person ─locatedIn→ Location
Policy ─appliesTo→ Location | EmploymentType
Customer ─hasDeal→ Deal ─requests→ Feature
Feature ─trackedBy→ Epic ─contains→ Issue
Feature ─partOf→ Product
Document ─mentions→ <any entity>
```

Rules that keep it correct across departments:

1. **Deterministic links first.** Most cross-department links already exist as identifiers in the data: a Jira key in a Salesforce field, an email in a ticket, a product code in a contract. T5 resolves those first.
2. **LLM-based linking second**, only above a confidence threshold, recorded with `method: llm` and its confidence. Agents can see how a link was made. Low-confidence links go to a review queue; they are never served as facts.
3. **Different definitions stay separate.** If Sales and Finance define "customer" differently, the graph keeps `sales:Customer` and `finance:Customer` as distinct namespaced types, mapped to `core:Customer` through a steward-approved `sameAs` mapping with documented differences. Nothing is merged silently.
4. **The graph holds structure, not numbers.** Deal amounts, story points and headcount live in the operational tables (C8), keyed by the same identifiers, so one SQL join goes from a feature to the deals that request it and to their amounts.

### 5.5 Operational data

There is no warehouse to query (A-08). Connectors therefore **import the records and aggregates agents need** into typed tables: deals, feature requests, issues with their story points and status, headcount by team. Not every row of every system: high-volume events (page views, ad impressions, logs) stay in their source, and only their daily aggregates per customer or campaign are imported. Each row keeps its source identifier, `source_updated_at` and the ACL of the record it comes from, so freshness, deletion and authorization work as for content.

Agents reach this data through **named metrics and predefined, typed queries**, for example `pipeline_value(customer_ids, period)` or `story_points(team, period)`. They are not given free-form SQL. The database computes the aggregate over every row the user may see, so the number is deterministic and complete, which a ranked search result is not.

Storing the data does not settle who defines a metric. Each metric has a definition owned by the department steward (A-25), versioned with its query and tested against the source system's own reports. If a warehouse appears later, `query_metric` can delegate the metrics it owns to it, behind the same tool.

## 6. Agent access

### 6.1 One gateway, narrow tools

Agents reach knowledge only through the **knowledge gateway** (C10), over MCP or HTTP (A-27). The gateway exposes a small set of typed tools rather than raw query languages:

| Tool | Returns |
|------|---------|
| `search_knowledge(query, filters?)` | Ranked evidence chunks with citations, `as_of` and staleness flags. |
| `get_item(id, section?)` | A full item or one section, with metadata. |
| `find_entities(name or attributes, type)` | Matching entities from the graph. |
| `related(entity_id, relation, depth ≤ 2)` | Neighbouring entities, with how each link was established. |
| `query_metric(metric, dimensions, filters)` | Values computed in the database through predefined queries, over the rows the user may see. |
| `source_status(source?)` | Freshness and health of the sources behind an answer. |

`search_knowledge` and `get_item` are the *search* access, `query_metric` the *query* access, `find_entities` and `related` the *explore* access.

**The gateway returns evidence, not final answers.** Agents generate answers. The knowledge base stays independent of models and agent frameworks, does not pay for a second LLM call, and every agent can show the same citations. A thin `answer` convenience tool can be added later for simple chatbots, built on the same evidence.

### 6.2 Identity: who is asking

- Agents authenticate with **OAuth 2.1 against the IdP**. For user-facing agents, the agent obtains a **delegated token** through token exchange (RFC 8693): the subject is the user, and an `act` claim identifies the agent (A-13).
- Each agent is registered in the catalog with a **human sponsor, a purpose and a scope**: allowed tools, departments and data classes. A scheduled agent with no user uses its service identity, limited to its registered scope.
- **Effective permission = source ACL ∩ central policy ∩ agent scope** (A-14). An agent never widens what its user can see.

### 6.3 Authorization at the moment of action

Mirrored ACLs are fast but can be stale. Live checks are current but slow and rate-limited. We combine them, according to each item's ACL fidelity and data class:

1. **Filter inside the search query.** Item ACLs are stored once, as **group and user IDs, not expanded user lists**, in the same database as the chunks. The search query joins them, so it reads the ACL as it is at that moment. At query time the gateway expands the user into their current groups from the permission service, which is fed by IdP events within minutes (A-11). A membership or ACL change therefore takes effect on the next query, with no chunk rewritten.
2. **Central policy check before returning.** Each candidate item is checked against **central policies** held in Amazon Verified Permissions (written in Cedar) over identity-provider groups: data class, region, agent purpose.
3. **Live re-check for sensitive classes or low fidelity.** For `restricted` data, or items with `acl.fidelity ≠ exact`, the gateway asks the source directly with the user's delegated token before returning content (A-15). It costs latency and is reserved for the cases where a mistake costs the most.
4. **Fail closed.** If the permission service or a required live check is unavailable, the item is dropped and the response says so.
5. **Graph and metrics follow the same rules.** A graph node carries the ACL of the source record it comes from, and an edge is served only if the user can see both of its ends. Traversal filters at every hop, so a path never goes through a node the user cannot see: from a feature a product manager may see, `related` does not reach a strategic account through a deal they may not see. Metric queries run with PostgreSQL **row-level security** policies keyed on the caller's principals, set per transaction by the gateway, so an aggregate only ever adds rows the user may see; IDs that return no visible row are reported as missing, without saying whether they are hidden or absent. The policies are enforced by the database, not by the query text, so an ID the graph hides is also filtered if an agent passes it anyway.
6. **Read replicas and lag.** Searches and metric queries can run on Aurora read replicas. Their lag is normally well under a second, small next to the 5-minute revocation target (A-11). The check of `restricted` items reads ACLs from the writer, so a revocation of sensitive access never waits for a replica.

### 6.4 Other safety measures

- **Over-sharing guard.** Content shared as "anyone with the link" or "whole domain" is technically readable by everyone, but often not meant to be found. Indexing makes it findable. Such items are treated as owner-only by default until the owner confirms, and owners get an over-sharing report. Enterprise search rollouts often fail on exactly this.
- **Prompt injection through content.** Retrieved text is untrusted data. The gateway returns it in clearly delimited fields, flags chunks that contain instruction-like patterns, and never puts content into tool names or system fields. Agents are responsible for treating evidence as data; the gateway reduces the risk but cannot remove it.
- **Residency.** Everything runs in one EU region (A-17), so personal data never leaves the EU and every query sees one database. Items keep a region attribute, so a second region can be added if a North American requirement appears.
- **Minimization.** Tools return the chunks needed, not whole documents by default. PII fields are redacted according to policy and agent purpose.
- **Quotas and rate limits** per agent and per user, to contain both runaway agents and bulk exfiltration.
- **Audit.** Every call is logged with principal, agent, tool, query hash, returned item IDs and the authorization decisions. The log is immutable and retained per policy. It keeps identifiers, not content (A-18), and it supports access reviews and incident response.

## 7. Self-maintenance

### 7.1 Principles

- **Idempotent, version-guarded writes.** Every write is keyed by `item_id` and guarded by `source_version` (compare-and-set). Duplicate or out-of-order events cannot roll knowledge back.
- **One transaction per item.** An item's content, chunks, ACL, entity links and operational rows are written in one database transaction. Agents never see a new text with an old ACL, or chunks of a deleted item, and there is no second store to repair after a crash. Embeddings are computed before the transaction, so a model failure leaves the previous version in place.
- **Events are hints, reconciliation is the truth** (§4.2). The event path gives low latency; reconciliation guarantees eventual correctness.
- **Every derived artefact can be traced to its item ID**, so it can be found, updated and deleted.
- **The raw landing zone allows replay.** The knowledge store can be rebuilt from raw records, for example after a chunking change.
- **Large destructive changes are held back** (§7.3). An error in a source API must not wipe the knowledge base.

### 7.2 Propagation per change type

| Change in source | Detected by | What the system does | Target (A-11) |
|------------------|-------------|----------------------|---------------|
| Item created | event, delta or reconciliation | full pipeline T1–T7, insert | 15 min (events) / 1 h (polled) |
| Item content edited | event, delta or reconciliation | re-run the pipeline; in one transaction, write the new version, replace its chunks and update its entity links | same |
| Item metadata only | event or delta | update metadata fields in place, no re-embedding | same |
| Item deleted | delete event, or missing from reconciliation | delete the item; chunks, ACL rows, graph node and edges go in the same transaction; tombstone raw; deletion verifier confirms | 15 min (events) / 24 h (reconciliation) |
| Item ACL changed | ACL event or delta | replace the item's ACL rows; chunks are not touched | 5 min |
| Group membership changed | IdP or source principal events | update the permission service only; no index change | 5 min |
| User offboarded | IdP deactivation | all tokens and principals revoked; access drops immediately | immediate |
| Erasure request (GDPR) | privacy workflow | purge raw, chunks, graph and logs content for the subject; see §11 | 24 h |
| Schema change, additive | contract validation (T2) | new fields accepted and stored; alert for information | automatic |
| Schema change, breaking | contract validation (T2) | quarantine affected records, keep serving last valid version marked stale, alert the owner | human fix |
| Embedding or chunking change | release process | build new embeddings next to the current ones (blue/green), evaluate, switch | planned |

### 7.3 Failure handling

- Each pipeline stage retries with backoff. Persistent failures go to a **dead-letter queue** per source, visible on the dashboard, with replay tooling.
- **Poison records** (unparsable files, huge attachments) are quarantined with the reason recorded. The previous version, if any, stays served and flagged.
- **Backpressure**: if processing falls behind, bulk and backfill work is throttled first, so incremental changes keep their SLO.
- Bulk bursts (A-05), such as a mass permission change, are recognized and processed as ACL-only updates, without re-embedding.
- **Destructive change threshold.** Before applying a synchronization, the orchestrator counts what it would destroy. If it exceeds **10% of the items known for that source**, nothing is destroyed until the source owner confirms, and an alert is raised. The count is cumulative over a rolling 24-hour window, so that many small batches cannot slip through; small sources also need a minimum absolute number; the value is configurable per source. The default follows Glean's Notion connector, which deletes pages missing from a full crawl only within a 10% threshold.

| Change | Above the threshold |
|--------|---------------------|
| Deletions, from events or reconciliation | held until confirmed |
| Content emptied or failing validation in bulk | held; last valid version stays served |
| Access removed | applied immediately, never held |
| Access widened | held until confirmed |
| Ordinary edits, even in bulk (migrations, reorganizations) | applied |
| Re-embedding run missing more than 10% of the items | the current embeddings keep serving |
| Erasure requests | applied immediately |

  While changes are held, the affected items are served flagged as unverified, and `restricted` items are hidden. The cost: a legitimate mass deletion waits for a person and can exceed the deletion SLO (A-11). An identity provider returning an empty list is a removal of access, so it is applied and locks users out, with an urgent alert. Rejected: no threshold (one faulty API response can empty the index); holding every bulk change (legitimate migrations would block constantly).

### 7.4 Deletion guarantees

Deletion is where knowledge bases usually leak, so it gets its own controls:

- foreign keys with cascading deletes make chunks, ACL rows, graph nodes and operational rows go with their item in the same transaction;
- a **deletion verifier** checks the database and the raw landing zone for leftovers by item ID after each delete;
- a **weekly full audit** compares the item IDs in the raw landing zone against the database and reports orphans;
- **caches**: the gateway caches nothing that contains content, only query embeddings, so there is nothing else to purge;
- derived artefacts created later (summaries, evaluation samples) must register their source item IDs, or they are not allowed into production.

### 7.5 Model and pipeline evolution

Embedding models get deprecated and improved. Each chunk records its embedding model version. A model change means a **blue/green re-embedding**: the new vectors are written to a new column or table, with its own index, from the chunk text already stored; the golden sets are run against it (§10.1); the search switches to it only if quality does not regress. The old vectors are kept for fast rollback.

## 8. Technology choices

### 8.1 Platform: build on owned components, buy where it is commodity

| Option | Why considered | Decision |
|--------|----------------|----------|
| **Amazon Bedrock Managed Knowledge Base** | Managed search in the same cloud, European regions, filtering on source permissions with live checks for some sources. | **Rejected as the core**: native connectors only for files, wikis, document platforms and web pages; no entity graph or structured data in the managed variant; scheduled synchronization daily at most. **Worth trying first** on the sources it fits. |
| **Glean** (enterprise search with an agent API) | Mature connectors with permission mirroring, custom fields (for example Jira story points), a knowledge graph, fast to start. | **Rejected as the core.** Its search returns a limited set of results ranked by relevance, not every matching record, so totals such as story points per team or pipeline value per feature need queries to each source; joins across departments are not its model. The company's knowledge model, freshness and authorization rules would live in a closed product, and the vendor still operates the deployment even inside the customer's cloud account. Worth trying as a benchmark for retrieval quality. |
| **Onyx** (open source) | Can be hosted in the company's own cloud. | **Rejected as the core**: copying source permissions needs a paid licence, deletions are checked every 7 days by default, and no entity graph was found. Worth trying. |
| **Amazon Q Business** | AWS-native, ACL-aware connectors. | **Rejected**: closed to new customers. |
| **Gemini Enterprise / Azure AI Search** | Managed retrieval with connectors. | **Rejected**: different cloud (A-06). |
| **Owned platform on AWS services** | Full control of the model, authorization and freshness; search, query and explore over one database. | **Chosen.** The team has strong AWS experience and is small (A-10), so it uses AWS managed services. The cost is engineering effort and months to reach the coverage of a product. |

What we build and what we reuse:

| Part | Strategy | Why |
|------|----------|-----|
| Document parsing, OCR, embeddings, reranking, LLMs | Buy (AWS and Bedrock services) | Commodity, and better done by specialists. |
| Connectors | Build for the main sources first (§4.5); reuse open-source client libraries and parsers inside them | Permission export and change detection are where generic connectors fall short. |
| Knowledge model, entity resolution, cross-department queries | Build | This is what makes the platform specific to the company, and what products do not give. |
| Authorization layer | Build on reused parts (IdP, Verified Permissions, PostgreSQL row-level security) | The rules are the company's; the enforcement mechanisms are standard. |
| MCP gateway | Build on the official MCP SDK | Thin, but it is where authorization, audit and contracts meet. |

The parts we build have to justify their development and maintenance cost. The next step before implementation is to run the products above on the two example use cases, and keep building only what they cannot do.

### 8.2 Per component

| Component | Choice | Why | Alternatives rejected |
|-----------|--------|-----|-----------------------|
| C1 Connectors | **Custom Python connectors** on AWS Fargate behind the contract in §4.1; **AWS Database Migration Service** for internal databases | Permission export and change detection are the hard parts, and generic ELT tools do not handle them. | **AWS Lambda**: a function stops after 15 minutes, while a first load or a reconciliation of a large source lasts hours, and source rate limits make connectors wait for long periods. **Connector or unified-API vendor** for the long tail: external service (§4.5). **Debezium**: capable, but one more component to run. **Airbyte / Fivetran**: built for tables into a warehouse; weak on unstructured content and permissions. **LlamaHub-style loaders**: no ACLs, no deltas, no deletions. |
| C2 Orchestrator | **AWS Step Functions** with **Amazon EventBridge Scheduler** | Long-running, stateful work: multi-week backfills, saved progress, retries, schedules, with nothing to run. | **Temporal**: expresses and tests complex connector logic better, but adds a vendor or a cluster to run. **Amazon Managed Workflows for Apache Airflow (MWAA)**: built for scheduled batch pipelines rather than per-item, event-driven work, and its environment is always running. **AWS Batch**: suited to finite jobs but not to events, and it would still need an orchestrator on top. **Cron plus queues**: no durable state, so resume logic gets rebuilt by hand. |
| C3 Raw landing zone | **S3**, versioned, in the EU region, lifecycle rules per data class, KMS encryption | Cheap, durable, regional. It is the replay source. | **Raw copies in the database**: storage costs more and every backup would carry them. **Amazon EFS**: a shared file system that costs more and adds nothing for files written once and read rarely. **Data lakehouse tables (Iceberg)**: useful for analytics, unnecessary to store raw payloads for replay. |
| C4 Change bus | **SNS + SQS** (FIFO where ordering per item matters) | Managed, no operations, handles the expected volumes and bursts (A-05). Replay comes from S3, and version guards (§7.1) make strict ordering unnecessary. | **Kafka / MSK**: replay and ordering are strong, but replay is already provided by S3 and correctness by version guards; the operational cost and expertise are not justified at tens of thousands of events per day. Revisit at 100× volume. **Kinesis**: shard management with no benefit over SQS here. |
| C5 Processing compute | **ECS Fargate** workers consuming SQS | Stateless, autoscaling, little operational work. Embedding and LLM calls go to Bedrock, so no GPUs. | **EKS**: more control, more operations, not needed by a small team. **Lambda**: 15-minute limit and memory limits hurt document parsing of large files. |
| T1 Parsing | **Parsing libraries** in our containers for web and office files; **Amazon Textract** for PDFs and scans | Structure matters for chunking; content stays inside the account. | **Docling**: good layout analysis, one more third-party component; to revisit if parsing quality is not enough. **Unstructured.io API / LlamaParse**: documents leave the account. |
| T3 PII detection | **Amazon Bedrock Guardrails** sensitive information filters, with custom patterns for local identifiers | Managed, and it supports English, Italian, French, German and Spanish. Detection quality must be tested on company documents. | **Microsoft Presidio**: runs in-account and is customizable, but is one more component to run and tune. **Amazon Comprehend PII**: detects PII only in English and Spanish, not in Italian or French (A-21). |
| T4/T5 LLM enrichment | **Claude on Bedrock**, structured output, only where deterministic methods fail | Applicability extraction and entity linking need language understanding; Bedrock keeps data in-account (A-19). | Enriching every item with an LLM: cost, and every generated artefact is one more thing to delete and to trust. |
| T7 Embeddings | **Cohere Embed Multilingual on Bedrock** (Titan Text Embeddings v2 as fallback) | Multilingual content and queries (A-21); in-account. | Self-hosted open models (e.g. BGE-M3): cheaper at very large scale, but GPU operations for a small team. To revisit if embedding cost dominates. |
| C6 Content search | **Aurora PostgreSQL** with **pgvector** (HNSW, iterative scans for filtered queries, `halfvec` when size matters) and PostgreSQL **full-text search** (per-language configurations, GIN index); the two rankings fused with reciprocal rank fusion | Same database as items, ACLs, graph and operational data: the ACL filter is a join on current data, an item and its chunks change in one transaction, and there is no second store to keep in sync, back up and monitor. Good enough at the expected load (A-29); scales in steps (§8.3). | **Amazon OpenSearch Service** (BM25 + k-NN, hybrid query, efficient filtered vector search): the strongest option for ranking and for vector search at ~10⁸ chunks, and the one to move to if benchmarks show PostgreSQL is the limit (§8.3). Rejected for now: a distributed system to operate and a second store to keep consistent with PostgreSQL (dual writes, a repair process, ACLs copied onto every chunk and updated on each change), for a team of 4–6 engineers. **Pinecone / Turbopuffer**: strong vector search, but external processors (residency, A-17) and weaker lexical search. **Vespa**: the most capable for hybrid ranking and filtering; too heavy to run. **Weaviate / Qdrant**: one more system with no clear gain. |
| T6 Reranking | **Cohere Rerank on Bedrock** | Cross-encoder reranking is the largest single gain in retrieval precision; multilingual. | No reranking: lower precision. LLM-based reranking: higher latency and cost. |
| C7 Entity graph | **Aurora PostgreSQL** with node and edge tables, recursive queries limited to depth 2 | The graph is modest (millions of nodes), queries are 1–2 hops, the team knows SQL, and it shares the database with the content and operational data it links. | **Neptune / Neo4j**: better for deep traversals and graph algorithms; one more system and query language for queries we do not need yet. Revisit if multi-hop reasoning becomes central. **No stored graph, links resolved at query time** from the identifiers in the sources: one less store to keep in sync and to purge, but identifiers are stored on one side only (a Jira key in a CRM field), so "which deals request this feature" becomes a scan of the CRM; each hop is a call to a different source, with its own latency and rate limits; and links found by an LLM cannot be computed per query. **Graph in the vector index**: relations become text, and joins become guesses. |
| C8 Operational data | **Typed tables in Aurora PostgreSQL**, filled by the connectors, with materialized views for daily aggregates, row-level security, and predefined queries exposed as tools | There is no warehouse (A-08). Records live next to the graph and the content they relate to, so a cross-department question is one SQL query, authorized by the same ACL model. | **A data warehouse** (Redshift, Snowflake): built for analytics at much larger scale, but it does not exist, would be a project of its own, and would be one more store to keep in sync and authorize; it can be added later as an optional tool for official metrics. **Live queries to each source**: always current, but rate-limited, no joins across departments, and each source authorizes differently. **dbt Semantic Layer or Cube**: one more product; useful if a warehouse appears. **Text-to-SQL for agents**: error-prone and hard to authorize. |
| C9 Permission service | **ACL mirror in Aurora PostgreSQL** + **Amazon Verified Permissions** (Cedar) for central policies | Item ACLs are mostly flat principal lists plus group membership, which Postgres handles well, in the same database as the chunks and rows they protect. Verified Permissions covers central attribute-based rules (data class, purpose, region) in a reviewable, testable language. | **OpenFGA / SpiceDB** (Zanzibar-style): they would duplicate source ACLs into yet another system to keep in sync. **OPA/Rego**: good, but self-run. **Row-level security only**: enough for mirrored ACLs, but central rules would be spread across SQL policies. |
| C10 Gateway | **Python service (FastAPI + MCP SDK)** on ECS Fargate behind API Gateway / ALB, OAuth 2.1 with the IdP | MCP for agents, HTTP for everything else, one code path for authorization and audit. | Exposing the stores directly to agents: no single place for authorization, audit or contracts. A vendor "AI gateway": does not know our authorization model. |
| C11 Catalog | **Aurora PostgreSQL** (sources, contracts, cursors, SLOs, agent registry) | Transactional state, small, in the same database as everything it describes. | **DataHub / OpenMetadata**: excellent for discovery and lineage; we can publish to them, but they should not be the system of record for runtime state. |
| C12 Observability | **Amazon CloudWatch** for metrics and logs, with **Bedrock model invocation logging** (metadata only) and a request ID carried through every log line (§10.2); audit log to **S3 with Object Lock** | Managed and in-region. One query language over gateway and model logs. Retrieval-specific analysis has to be built on logged requests. | **AWS X-Ray / OpenTelemetry tracing**: better span views, but more instrumentation than one gateway and one model provider need. **Grafana with Langfuse**: better for retrieval and model traces, but more to run. **LangSmith**: SaaS processing of retrieved content. |

### 8.3 One database, and how it scales

Putting everything in PostgreSQL is a bet that it is good enough for each workload, not that it is the best at each. The bet is cheap to start and has a planned way out. It scales in steps, each taken only when a metric asks for it:

1. **Vertical scaling and tuning.** Larger instances, index tuning, connection pooling through RDS Proxy. At about 50 requests per second (A-29) this is expected to be enough for a long time.
2. **Read replicas.** Aurora supports up to 15 replicas on shared storage. Separate custom endpoints isolate the workloads: agent searches, metric queries, and ingestion and re-embedding on the writer. Checks of sensitive access read from the writer (§6.3).
3. **Partitioning.** The largest tables (chunks, operational rows) are partitioned by source, domain or period, so indexes stay small and old partitions can be detached or kept without embeddings.
4. **Extraction of a workload.** Only when PostgreSQL is a measured limit, the workload that hits it moves to a specialized engine behind the same component interface: vector and keyword search to OpenSearch, heavy analytics to a warehouse, deep traversals to a graph database. The cost of a second store is then paid for a measured reason.

What these steps do not solve: read replicas add read capacity but share the writer and its storage, so they do not scale writes; partitioning is not sharding. Writes are not the expected bottleneck: tens of thousands of changes per day (A-05), with bursts absorbed by the change bus.

**Vector volume is the number to watch** (A-04). With 1,024-dimension `float32` embeddings:

| Embedded chunks | Raw vectors |
|-----------------|-------------|
| 1 million | 4.1 GB |
| 10 million | 41 GB |
| 50 million | 205 GB |
| 100 million | 410 GB |

These are vectors only, without HNSW indexes, text and row overhead. The size can be cut by half with `halfvec`, by a further two to four times with lower-dimension embeddings, and by embedding only current, authoritative content and keeping old history lexical-only. Beyond about 10⁷ chunks, filtered vector search (selective ACL filters on a large HNSW index) needs a **benchmark on real data** against the latency target (A-28) before more sources are onboarded. The design does not assume PostgreSQL holds at 10⁸ chunks without that benchmark; it also does not add a search cluster on the basis of a volume that is still an estimate.

## 9. Trade-offs

| Trade-off | We chose | We gave up | Why |
|-----------|----------|------------|-----|
| **Materialize vs federate** | Materialize content and the operational data agents need; federate only sources whose permissions cannot be mirrored (A-15) | Live freshness: imported data is as current as its sync (A-11) | Content needs heavy processing that cannot run per query; aggregates and joins across departments need the data in one place; there is no warehouse to federate to (A-08). |
| **One database vs specialized stores** | PostgreSQL for content, graph, operational data, ACLs and catalog | BM25 ranking and proven vector search at 10⁸ chunks (OpenSearch); analytics at warehouse scale | One transaction per item, no synchronization or repair between stores, one system to back up, monitor and secure, for a team of 4–6. Scales in steps, and a workload moves out when a benchmark shows the limit (§8.3). |
| **Mirrored ACLs vs live checks** | Mirror plus post-check; live checks only for sensitive classes | Absolute currency for ordinary content (up to ~5 min lag); some latency on sensitive queries | Live checks everywhere would hit source rate limits and latency targets (A-28). Mirroring alone would violate "at the moment they act". |
| **Freshness vs cost** | Events + polling + daily reconciliation, with tiered SLOs | Real-time everywhere | Most sources do not support it, and most knowledge does not need it. Tighter reconciliation can be bought per source when justified. |
| **Evidence vs answers** | The gateway returns evidence | A turnkey "ask anything" endpoint | Model independence, one LLM call instead of two, and consistent citations across agents. |
| **Central model vs departmental ownership** | Small core model plus namespaced departmental concepts | One clean global schema | A global schema would be wrong for someone and politically impossible to maintain. |
| **LLM enrichment vs determinism** | Deterministic first, LLM only where needed, with confidence and review | Richer metadata everywhere | Each LLM-produced field can be wrong and is another artefact to delete. |
| **Stored graph vs links at query time** | A stored graph of entities and relations | One less store to synchronize and to purge on deletion (A-18) | Links are stored on one side only, cross-department hops would each call a different source, and LLM-found links cannot be computed per query (§8.2). |
| **Postgres graph vs graph database** | Postgres | Deep traversal and graph algorithms | Our queries are shallow; one less system to operate. |
| **Imported metrics vs governed warehouse metrics** | Metrics computed in the knowledge store, with steward-owned definitions | Official numbers maintained by a data team | There is no warehouse (A-08). The risk of diverging figures is managed by owned, versioned definitions tested against source reports. |
| **Build vs buy** | Own the platform and its connectors, main sources first | Time-to-first-value of an off-the-shelf product; early coverage of secondary sources | Control over model, authorization and residency. A product could be live in weeks; this platform needs months to reach that coverage. |
| **One region vs two** | A single EU region for all data | Data close to North American users (about 100 ms more latency); independence from an outage of the whole region | EU residency by construction, one deployment for a small team, and cross-department queries with no joins across regions (A-17). Availability comes from several availability zones in the region. A second region can be added if a legal requirement appears. |
| **No content caches** | No content caching in the gateway | Lower latency for repeated queries | Caches undermine deletion and authorization at the moment of action. Query-embedding caching gives most of the gain safely. |
| **Automation vs protection** | Hold large destructive changes for confirmation (§7.3) | Full self-maintenance in those cases; some deletions on time | A faulty source answer could otherwise empty the knowledge base. |

## 10. Quality evaluation

Quality covers more than answer quality. A wrong answer from a language model is still a successful response: no error is raised and no alert fires. Quality is therefore checked in three ways: **rules that must always hold** (binary, release-blocking), **measures that must not get worse** (thresholds and comparison with production), and **signals from production**. We track eight dimensions, each with an owner and a threshold.

| Dimension | Question | Key metric |
|-----------|----------|------------|
| Freshness | Is knowledge as current as promised? | Propagation lag p95 per change type and source, against A-11. |
| Completeness | Is everything that should be there, there? | Item count per source vs `enumerate()`; reconciliation drift. |
| Deletion | Is everything deleted that should be? | Orphans found by verifier and weekly audit (target: 0). |
| Authorization | Does anyone see what they should not? | Permission-leak test failures (target: 0, release-blocking). |
| Retrieval quality | Are the right items found? | Recall@k, nDCG@10 on golden sets, per department and language. |
| Groundedness | Is evidence sufficient and faithful? | Faithfulness and citation precision of reference-agent answers, judged by an LLM calibrated on human labels. |
| Agent trajectories | Does the agent use the tools well? | Right tools chosen, number of calls per task, loops. |
| Service | Is it fast, available, affordable? | Latency p95, availability, cost per 1,000 queries, embedding cost per day. |

### 10.1 Offline evaluation (before every change)

**Golden sets per department**, owned by the department stewards: questions in several languages, the items that should be retrieved, the facts an answer must contain, and **who may and may not see the answer**.

**Rules that must always hold.** Binary checks that run in CI next to the unit tests. A single failure blocks the release.

- **Permission leaks**: every golden question is also run as users who must *not* see the answer.
- **Deletion**: an item removed in its source disappears from results, citations and stored versions (staging scenarios also cover create, edit and ACL change within the SLO).
- **Agent scope**: an agent never sees more than its principal (A-13, A-14).
**Measures that must not get worse.** Answers are not deterministic, so their quality is measured against thresholds instead of being asserted.

- **Retrieval**: recall@k and nDCG@10 per department and language. Cheap and deterministic, it runs on every change.
- **Answers**: correctness against the golden facts and faithfulness to the evidence, judged by an LLM whose verdicts are first compared with human labels.
- **Agent trajectories**: on scripted tasks, whether the agent picks the right tools and finishes in a reasonable number of calls.
- Each evaluation runs **several times** and reports mean and spread. **Model and prompt versions are pinned**, and a new model version from the provider is treated as a release.
- **Every change** to parsing, chunking, embedding, ranking, prompts or model runs the suite against shadow embeddings or a staging copy of the database. It is promoted only if no tracked metric regresses beyond its tolerance.

### 10.2 Online evaluation (in production)

- **Tracing.** The gateway assigns a request ID to every call and writes it to structured logs at every step: authorization decisions, retrieval with item IDs, versions and scores, prompt version, tool calls. **Bedrock model invocation logging** sends model ID, token counts and the same request ID, passed in the Converse `requestMetadata`, to **CloudWatch Logs**, so one CloudWatch Logs Insights query rebuilds a whole request. **Logs hold identifiers, never content**, as the audit log does: text delivery is disabled in the invocation logging configuration, which still writes a record with metadata for every call, and since prompts are pinned and item versions are kept, the prompt of any request can be rebuilt from the log. The log group gets an explicit retention, because Bedrock keeps logs until the configuration is deleted.
  - *Why no content in logs.* CloudWatch Logs cannot delete a single event, so content there would survive deletions and erasure requests until the retention expires (against A-18). It would also give whoever reads the logs every department's content outside the authorization model (A-14). Content therefore lives only where it can be deleted by item ID and authorized.
  - *Break-glass.* During an incident, full text logging can be enabled for a limited time, into a separate log group with one-day retention, with the approval recorded in the audit log.
  - *Rejected*: **Full content logging with a short retention**: best for debugging, but an exception to A-18 and a path around authorization. **Full content to S3, deleted per item**: deletable, but needs an index from items to log objects and still bypasses authorization. **OpenTelemetry tracing** with a trace backend (X-Ray, Langfuse): better span views, but one more piece of infrastructure that a single gateway calling one model provider does not need; it becomes worth it with many services or chained agents.
  - *Given up*: the exact answer text of requests that were not sampled. Outputs are not deterministic, so it cannot be rebuilt.
- **Sampled answer review.** Golden sets remain the release gate; production sampling covers questions they do not. Judging every answer would roughly double model cost, so an LLM judge scores a **privacy-filtered sample, stratified by department and source**, asynchronously and off the request path. The answers of sampled requests are stored in an evaluation table in the knowledge store, linked to the items they cite, so deleting an item deletes its samples (A-18). **Suspicious cases are oversampled**: empty answers, low retrieval scores, a question rephrased right after. With no expected answer, this measures faithfulness only. Low scores go to human review by stewards.
- **Canary documents.** A synthetic document with a unique token is created, edited, re-permissioned and deleted in every source on a schedule, using a dedicated test principal. The gateway is then queried as an allowed and a disallowed user. This measures end-to-end freshness, deletion and authorization on the real path, through the real source APIs, continuously. It is the most direct evidence that the system "maintains itself".
- **User and agent signals**: thumbs up/down, "no answer" rate, citation click-through, agent retries and reformulations, tool errors.
- **Content gaps.** Unanswered or poorly supported questions are clustered by topic with the embeddings already computed for retrieval. When a cluster passes a threshold, the steward of the owning department, taken from the catalog (C11), is notified automatically.

### 10.3 Monitoring

Per source: sync lag, event backlog, error and dead-letter rates, quarantined records, **reconciliation drift** (changes the event path missed, which measures how reliable each source's events are), ACL mapping failures, rate-limit saturation, staleness of served content.

Per gateway: latency per tool, authorization denials, live-check failures, leak-canary results, quota hits.

Per quality: golden-set metrics on a nightly run against production, canary results, judge scores over time, cost.

### 10.4 Actions when problems arise

| Signal | Automatic action | Human action |
|--------|------------------|--------------|
| Source past its freshness SLO | Mark affected content stale in responses; increase polling or reconciliation frequency | Owner investigates the connector or the source API |
| High reconciliation drift | Raise reconciliation frequency for that source | Fix the event subscription |
| Leak canary fails or leak reported | **Kill switch**: stop serving the source or data class; page on-call | Incident process, access review from the audit log, fix and replay |
| Orphans after deletion | Re-run purge for those IDs | Root-cause the missed path |
| Large destructive change held (§7.3) | Flag items as unverified, hide restricted ones | Source owner confirms or rejects |
| Schema break | Quarantine, serve last valid version as stale, alert owner | Update the connector contract |
| Retrieval regression after a release | Switch back to the previous embeddings | Analyze failing golden questions |
| Groundedness drop on a topic | Flag topic to steward | Fix source content (often outdated or duplicated documents) or extraction |
| Content-gap cluster past threshold | Notify the owning department's steward | Add or update the missing content |
| New model version from the provider | Run the full offline suite before switching | Approve or keep the pinned version |
| Cost anomaly | Throttle backfill and re-embedding | Review volumes and model choices |

Many quality problems are **content problems** (outdated policies, contradictory copies), not system problems. The dashboards are therefore shared with department stewards, who own their content's quality.

## 11. Risks

| Risk | Likelihood | Impact | Mitigation | Residual |
|------|------------|--------|------------|----------|
| **ACL fidelity varies by source**: some permission models cannot be mirrored faithfully | High | Leak or over-restriction | Fidelity level per source, live checks, coarse fallback, leak suites | Depends on each source's API; must be assessed source by source before onboarding. |
| **Over-sharing becomes visible**: content shared too broadly becomes findable | High | Exposure of sensitive content that is "technically allowed" | Link-shared content owner-only by default, over-sharing reports | Requires owner engagement; cultural, not only technical. |
| **Prompt injection through indexed content** | Medium | Agents manipulated by document text | Content delimited and flagged, narrow read-only tools (A-20) | Cannot be eliminated at the knowledge-base layer. |
| **Identity mapping gaps** (guests, contractors, legacy accounts) | Medium | Over-restriction, or leaks if mapping is wrong | Deny on unmapped principals; mapping failure metric | Needs an explicit policy for external principals. |
| **Erasure in free text**: personal data mentioned inside documents cannot be found completely | High | Incomplete GDPR erasure | PII detection index of person mentions; legal review of the approach | Erasure of free-text mentions is best-effort (A-18). |
| **Source events are unreliable** | High | Freshness breaches | Reconciliation, drift monitoring | Deletion lag up to 24 h for some sources. |
| **A source API error looks like a mass deletion** | Medium | Knowledge base wiped | Destructive change threshold (§7.3) | Legitimate mass deletions wait for confirmation; errors below the threshold still pass. |
| **Backfill duration** under API rate limits | High | Weeks before full coverage | Separate lanes, prioritized sources | Time-to-coverage is a planning constraint. |
| **Embedding cost at scale** (A-04) | Medium | Budget | Quantization, tiering (lexical-only for old, low-value content), re-embedding only on change | Depends on real volumes. |
| **PostgreSQL limits at scale**: filtered vector search on ~10⁸ chunks, or analytical queries competing with agent searches | Medium | Latency targets missed (A-28) | Benchmarks before onboarding beyond ~10⁷ chunks, `halfvec`, partitioning, workload-specific read replicas, a component interface per surface so one can move to a specialized engine (§8.3) | A migration of one workload, planned months ahead if the benchmarks fail. |
| **Metric definitions diverge from department figures** without a warehouse | Medium | Agents report numbers Finance or Sales do not recognize | Steward-owned, versioned definitions; tests against source reports; each answer cites the metric and its `as_of` | Requires steward time; official metrics move to a warehouse if one is built. |
| **Model deprecation** on Bedrock | Medium | Forced re-embedding | Version per chunk, blue/green rebuild from raw | Planned cost every 1–2 years. |
| **LLM-extracted metadata is wrong** (e.g. wrong policy applicability) | Medium | Wrong answers that look authoritative | Confidence thresholds, steward review, source metadata first | Residual errors on long-tail documents. |
| **Steward capacity**: golden sets and review queues need department time | High | Evaluation decays | Small sets, tooling, quality dashboards shared with stewards | Organizational commitment required. |
