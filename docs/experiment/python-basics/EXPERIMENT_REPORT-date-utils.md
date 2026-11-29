# Experiment report: date-utils

Flagsmith experiment `skillbench-date-utils-20261129` (id 2714), status `running`, results as of 2026-11-29T12:06:05.881195Z.

## Hypothesis

The shorter v2 skill with one worked example raises the task pass rate over control without lowering the share of runs within the token budget.

## Setup

- Skill `date-utils`: `control` (control) vs `v2`
- Model `claude-haiku-5-5`, token budget 3000 tokens per run
- Assignment: Flagsmith multivariate flag `skill_variant`, 100% enrolled, 50/50 split
- Exposures (Flagsmith): {'v2': 106, 'control': 94}

## Results (Flagsmith)

| Metric (Flagsmith) | Role | control | v2 | Lift | 95% CI | Chance to win |
|---|---|---|---|---|---|---|
| task_pass_rate | primary | 100.0% (n=94) | 100.0% (n=106) | 0.0% | [+0.0%, +0.0%] | 50.0% |
| token_efficiency | guardrail | 97.9% (n=94) | 100.0% (n=106) | 2.2% | [-0.9%, +5.2%] | 91.8% |

Flagsmith sample ratio p-value: not reported
Local sample ratio check: p=0.396 (passed)
Local identity counts: {'control': 94, 'v2': 106}

## Local run log (SQLite, for cross-checking only)

| Variant (local) | Runs | Pass rate | Within budget | Errors | Mean tokens |
|---|---|---|---|---|---|
| control | 94 | 100.0% | 97.9% | 0 | 1460 |
| v2 | 106 | 100.0% | 100.0% | 0 | 888 |

## Decision

Verdict: **inconclusive**

- Flagsmith chance to win on primary: 50.0%
- below the 95.0% threshold

No rollout action has been approved yet.
