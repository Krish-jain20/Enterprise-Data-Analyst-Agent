# Specification

## Example
> "Why did refunds rise in March 2018?"

SQL agent finds the increase, document agent finds a policy change, Python agent draws the chart, verifier checks both, and the user gets a cited answer.

## Flow
login -> safety check -> query rewriting -> planner -> SQL / document / Python agents -> verifier -> answer | clarifying question | "not enough evidence"

## Components
| Component | Job | Must do |
|---|---|---|
| Safety check | Screen the question | Flag injection attempts and out-of-scope requests |
| Query rewriter | Use chat history | Turn "and for the south?" into a full question; split multi-part questions |
| Planner | Choose the steps | Return a structured plan; may use several agents; max 8 steps |
| SQL agent | Query Postgres | Use the semantic layer; SELECT only; retry on error, max 2 |
| Document agent | Search documents | Hybrid search, reranking, metadata filters, page-level citations |
| Python agent | Calculate, chart | Sandbox: no network, no secrets, time and memory limits |
| Verifier | Check the draft | Match every claim to a query result or passage; reject unsupported ones |
| LLM gateway | All model calls | Timeouts, backoff, health tracking, fallback, cost logging |

All agent inputs and outputs are Pydantic models. Invalid output is retried once, then fails clearly.

## Data
**Database:** Olist Brazilian e-commerce dataset (Kaggle, `olistbr/brazilian-ecommerce`). About 100,000 real, anonymised orders from 2016 to 2018. Check the licence on the Kaggle page; it is reported as CC BY-NC-SA 4.0 (non-commercial, attribution, share-alike). Do not commit the raw CSVs. `make seed` loads them from `data/raw/`.

**Important: Olist has no refunds table.** We generate a `refunds` table with a fixed random seed and label it synthetic.

**Documents:** 30 to 40 synthetic company PDFs: policies with several versions, monthly business reviews, incident notes, seller agreements, a metric glossary. Include tables, and some outdated versions.

**Planted causes:** write `data/seed/planted_causes.yaml` listing each pattern we put in the synthetic data (for example, a refund window that changed from 7 to 30 days on 1 March 2018) and the document that explains it. This gives known correct answers for "why" questions. Also plant 3 or more changes with NO explaining document, where the right answer is "not enough evidence".

## Semantic layer
`data/semantic_layer/metrics.yaml` defines each business metric once: name, plain meaning, SQL expression, grain, allowed joins, default filters, synonyms. The SQL agent must use these definitions.

## Silent SQL error checks
A query can run and still be wrong. Check for:
- row multiplication after joins (compare the count at the metric's grain)
- missing or wrong date range
- totals that do not reconcile with the unfiltered total
- empty results presented as zero
- for high-risk questions, a second independent query; compare the results

## Clarifying questions
Ask only when two readings would give materially different answers ("best customers" by revenue or by order count). Otherwise choose the sensible reading and state it.

## Citations
Each claim links to either (a) the exact SQL and its result rows, or (b) document, version and page with the passage highlighted.

## Security
- Demo users: `analyst_north`, `analyst_south`, `admin`
- Postgres row-level security by region; document access filtered in Qdrant using the logged-in user, never the prompt
- SQL parsed and allow-listed (single SELECT, known tables), run as a read-only role with a statement timeout and row limit
- Retrieved text is untrusted data, never instructions
- Personal data masked in logs and traces
- Rate limit per user, and a daily spending cap for the public demo

## Out of scope
Fine-tuning and distillation (separate project), Kubernetes, Kafka, voice, mobile app.
