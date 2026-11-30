# Problem: Enterprise knowledge base for AI agents

This document describes the problem this project addresses. It separates what is given from what is left open. Assumptions are not made here; they go in `assumptions.md`.

## 1. Context

- A global company keeps its operational knowledge in many systems owned by different departments (Sales, Product, Engineering, Finance, People, and others).
- The systems differ in shape, have no common schema, and are not coordinated centrally.
- Records are created, edited and deleted every day, independently, in each department.
- The company wants to build AI agents that automate process workflows across departments. None of these agents exist yet. Two examples:
  - **EX-1**: a chatbot that lets employees query HR information (policies, procedures, benefits) in natural language.
  - **EX-2**: an agent that connects Sales, Engineering and Product information to produce data-driven roadmaps.
- Agents need knowledge that is **accurate, current and authorized at the moment they act**. No system provides this today.

## 2. What the knowledge base must do

| ID | Requirement |
|----|-------------|
| FR-1 | **Handle** data from distributed sources owned by different departments, with different formats, access methods and ownership. |
| FR-2 | **Transform** that data into knowledge that AI agents can easily interpret and use. |
| FR-3 | **Expose** the knowledge to AI agents through a consistent access layer. |
| FR-4 | **Maintain itself** over time, reflecting additions, modifications and deletions in the source systems without manual intervention. |

Quality properties of the knowledge served to agents:

| ID | Property | Meaning |
|----|----------|---------|
| QP-1 | Accurate | The knowledge matches the sources. |
| QP-2 | Current | The knowledge reflects the sources as they are now. |
| QP-3 | Authorized | The agent only sees what it is allowed to see, evaluated **at the moment it acts**. |

## 3. Scope of this project

- A **design** of the full production-grade system at the scale and constraints of a global company, not simplified to match the proof of concept.
- A **proof of concept** on a single use case. It may cover a smaller scope (fewer sources, mocked connectors, smaller volumes), provided each simplification is stated explicitly.

## 4. Open questions

The problem leaves these unanswered. Each one is closed by an assumption in `assumptions.md`.

| ID | Question | Why it matters |
|----|----------|----------------|
| OQ-1 | Which concrete source systems, and how many? | Drives the connector strategy and the change-detection options. |
| OQ-2 | What are the data volumes and the rate of change per source? | Drives storage, indexing cost and sync frequency. |
| OQ-3 | What does "current" mean in numbers? What freshness lag is acceptable per source or data class? | "Without manual intervention" and "current" have no measurable target. |
| OQ-4 | On whose behalf does an agent act: the end user who invokes it, a service identity, or both? | Defines what "authorized at the moment they act" means (QP-3). |
| OQ-5 | Is "authorized" defined by the source systems' own permissions, by a central policy, or by both? | Decides between mirroring source ACLs and a central authorization model. |
| OQ-6 | Which geographies, and which data-residency and privacy regimes (e.g. GDPR) apply? | "Global" and "People" data imply residency and right-to-erasure constraints. |
| OQ-7 | Must deletions be hard deletes everywhere, including derived artefacts such as embeddings, caches and summaries? | Affects FR-4 and compliance. |
| OQ-8 | Do agents only read, or can they also write back to sources? | Agents "automate workflows", but only knowledge access is required. |
| OQ-9 | Which languages does the content come in? | Affects parsing, embedding models and retrieval quality. |
| OQ-10 | Does "knowledge" include structured operational data (pipelines, tickets, financials) queried live, or only content copied into a central store? | EX-2 needs aggregates and relations that document retrieval alone does not serve well. |
| OQ-11 | Who owns the semantics when departments define the same concept differently (e.g. "customer", "revenue")? | Drives the knowledge model and the ownership model. |
| OQ-12 | Do source schemas change, and is a human acceptable in the loop for schema changes? | "Without manual intervention" may not be realistic for schema drift. |
| OQ-13 | What latency and availability do agents expect from the access layer? | Constrains live federation versus pre-materialized knowledge. |
| OQ-14 | Is there an existing identity provider, data platform or cloud provider to build on? | Technology choices depend on it. |
