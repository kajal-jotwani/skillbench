# Experiment report: date-utils

Flagsmith experiment `skillbench-date-utils-20261129-edge` (id 3000), status `running`, results as of 2026-11-29T12:43:03.250975Z.

## Hypothesis

The shorter v2 skill with one worked example raises the task pass rate over control without lowering the share of runs within the token budget.

## Setup

- Skill `date-utils`: `control` (control) vs `v2`
- Model `claude-haiku-5-5`, token budget 1200 tokens per run
- Assignment: Flagsmith multivariate flag `skill_variant`, 100% enrolled, 50/50 split
- Exposures (Flagsmith): {'v2': 106, 'control': 86}

## Results (Flagsmith)

| Metric (Flagsmith) | Role | control | v2 | Lift | 95% CI | Chance to win |
|---|---|---|---|---|---|---|
| task_pass_rate | primary | 98.8% (n=86) | 99.1% (n=106) | 0.2% | [-2.8%, +3.2%] | 55.8% |
| token_efficiency | guardrail | 0.0% (n=86) | 0.0% (n=106) | collecting data | - | - |

Flagsmith sample ratio p-value: not reported
Local sample ratio check: p=0.149 (passed)
Local identity counts: {'control': 86, 'v2': 106}

## Local run log (SQLite, for cross-checking only)

| Variant (local) | Runs | Pass rate | Within budget | Errors | Mean tokens |
|---|---|---|---|---|---|
| control | 86 | 98.8% | 0.0% | 0 | 3633 |
| v2 | 106 | 99.1% | 0.0% | 0 | 2748 |

## Decision

Verdict: **inconclusive**

- Flagsmith chance to win on primary: 55.8%
- below the 95.0% threshold

Action `complete experiment skillbench-date-utils-20261129-edge serving control` approved by kajaljotwani at 2026-11-29T12:44:06+00:00.
Change: `{'experiment_id': 3000, 'rollout_decision': 'control'}`
