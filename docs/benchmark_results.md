# Synthetic benchmark results

> **Synthetic data only.** 8 generated scenarios + 6 failure-injection variants, mock (rule-based) reasoning mode. These numbers show the agent loop behaves as designed on controlled fixtures; they are NOT a claim about real-world accuracy. Note the fixtures and the rule engine were written by the same author, so ~100% here is expected and mostly validates plumbing, recovery and the no-over-claiming rules; a real LLM or real logs would score lower.

| Metric | Value |
|---|---|
| tool execution success rate | 88% |
| recovery success rate | 100% |
| investigation completion rate | 100% |
| root cause accuracy baseline | 100% |
| root cause accuracy with injected failures | 100% |
| false positive rate | 0% |
| evidence coverage | 100% |
| avg tool calls per investigation | 5.3 |
| avg duration s | 0.06 |
| unresolved investigation rate | 14% |
| runs | 14 |

| Scenario | Run | Correct | FP | Evidence cov. | Calls | Recoveries (ok/total) | Stop |
|---|---|---|---|---|---|---|---|
| db_connection_failure | baseline | yes | no | 100% | 5 | 0/0 | evidence_sufficient |
| bad_deploy_http500 | baseline | yes | no | 100% | 4 | 0/0 | evidence_sufficient |
| latency_spike | baseline | yes | no | 100% | 4 | 0/0 | evidence_sufficient |
| memory_exhaustion | baseline | yes | no | 100% | 4 | 0/0 | evidence_sufficient |
| auth_failure_spike | baseline | yes | no | 100% | 4 | 0/0 | evidence_sufficient |
| log_parsing_failure | baseline | yes | no | 100% | 5 | 1/1 | evidence_sufficient |
| conflicting_evidence | baseline | yes | no | 100% | 6 | 0/0 | plan_exhausted |
| unknown_root_cause | baseline | yes | no | 100% | 6 | 0/0 | plan_exhausted |
| bad_deploy_http500 | inject:log_analyzer:timeout | yes | no | 100% | 5 | 1/1 | evidence_sufficient |
| db_connection_failure | inject:database_health_checker:temporary_failure | yes | no | 100% | 7 | 2/2 | evidence_sufficient |
| latency_spike | inject:metrics_analyzer:malformed | yes | no | 100% | 5 | 1/1 | evidence_sufficient |
| memory_exhaustion | inject:log_analyzer:empty | yes | no | 100% | 5 | 1/1 | evidence_sufficient |
| auth_failure_spike | inject:log_analyzer:parse_exception | yes | no | 100% | 5 | 1/1 | evidence_sufficient |
| unknown_root_cause | inject:api_health_checker:timeout | yes | no | 100% | 9 | 3/3 | plan_exhausted |
