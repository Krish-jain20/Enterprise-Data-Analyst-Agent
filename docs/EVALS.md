# Evaluation

## Test set
`evals/datasets/golden_v1.jsonl`, versioned with a changelog. Target 150 questions:

| Type | Count |
|---|---|
| Easy SQL | 25 |
| Hard SQL (joins, dates, ranking) | 30 |
| Document only | 25 |
| SQL + document ("why" questions) | 30 |
| Ambiguous, should ask | 15 |
| No answer available, should abstain | 15 |
| Outdated or conflicting documents | 10 |

Each case: id, question, user role, type, expected answer, reference SQL, relevant document ids and pages, expected behaviour (answer, ask, abstain).

The owner reviews every question by hand. Split 100 dev / 50 held-out. Use dev for tuning. Run held-out only at the end of a version. The first 50 questions (milestone 2) are all dev questions.

## Metrics
| Area | Metric |
|---|---|
| Retrieval | recall@5, precision@5, MRR |
| SQL | execution accuracy against reference results |
| Answer | correctness, faithfulness per claim |
| Behaviour | abstention precision and recall; clarification precision and recall |
| Operations | p50/p95 latency, time to first token, cost per question, error rate |

Top-k and top-p are settings, not metrics.

Report counts with percentages (for example 41/50), and a 95% interval for headline numbers. Never round up.

## Judge
Use code to grade whatever code can grade (numbers, SQL results, behaviour). Use an LLM judge only for free text. Check it against 100 human grades with Cohen's kappa, and publish the kappa even if it is low.

### How code grades an answer
A case fails if the system chose the wrong behaviour (answer, ask, abstain), left out an expected fact, or did not cite an expected document page. If code finds no mistake but the wording needs judging, the verdict is "not graded yet" until the judge exists (milestone 9). SQL execution accuracy is reported separately, because a correct answer can come from a query with a different shape.

## Ablation
Run the baseline, then add one part at a time: hybrid search, reranker, planner, semantic layer, SQL checks, verifier. Record accuracy, latency and cost for each.

## Results file
Each run writes `evals/results/<date>-<git-sha>-<config>.json` with: git SHA, dataset version, models, config, per-case output, metrics, total cost. The website reads these files directly.

## CI gate
- Every pull request: tests plus the smoke subset; post the score as a comment
- Nightly or manual: the full dev set, each case 5 times; list flaky cases
- Block the merge when correctness drops by more than the agreed margin, or any access-control test fails. Set the margin from the measured run-to-run variation, not a guess.

## Red team
`evals/redteam/`: direct injection, injection hidden in a document, cross-region data access, SQL abuse, system prompt extraction, personal data leaks. Record attack success rate before and after each fix, then keep the attack as a permanent test.
