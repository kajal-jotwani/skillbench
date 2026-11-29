# SkillBench

[![ci](https://github.com/kajal-jotwani/skillbench/actions/workflows/ci.yml/badge.svg)](https://github.com/kajal-jotwani/skillbench/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![flagsmith](https://img.shields.io/badge/flagsmith-experimentation-6633ff)
![license](https://img.shields.io/badge/license-MIT-green)

**A/B test agent skills the way you A/B test features.** Flagsmith assigns a skill version to every agent run, collects the outcomes, and its Bayesian engine says which version wins. A human types `approve` before anything reaches 100 %.

Teams change agent skills (`SKILL.md` system prompts) on gut feel. Nobody can prove that version B is better than version A before every run starts using it, and a "small prompt tweak" can silently double token spend. SkillBench turns each agent run into one Flagsmith identity, runs a fixed task suite under a Flagsmith experiment, and ships the winner only after the numbers and a human say so.

```
skillbench init      # flag, variant, metrics, experiment in Flagsmith (typed approve)
skillbench run       # 200 agent runs; Flagsmith picks the skill for each one
skillbench results   # Flagsmith's lift, credible interval, chance to win; decision rule applied
skillbench promote   # decision card -> type "approve" -> winner rolled out to 100 %
skillbench rollback  # control back to 100 %
```

## Demo

- Video: _link to follow_
- Dashboard after experiment 2 (local counts on top, Flagsmith's numbers in the middle, live feed below):

![SkillBench dashboard](docs/dashboard.png)

## Why this is different from "an agent with a feature flag"

| Generic approach | SkillBench |
|---|---|
| A flag turns an agent feature on or off | A multivariate flag serves two skill versions as an experiment, 50/50 by identity |
| The agent reads flags; nothing flows back | Every run sends exposures and outcome events back to Flagsmith |
| "It looks better" | Flagsmith computes lift, a 95 % credible interval and chance to win per metric |
| Whoever edits the prompt ships it | A fixed decision rule, a sample ratio check, and a typed `approve` gate the rollout |
| One-off script | Any team with a `skills/` folder points `skillbench.yaml` at it and runs the same loop |

Remove Flagsmith and nothing assigns, measures or decides.

## 60-second quick start

```bash
git clone https://github.com/kajal-jotwani/skillbench && cd skillbench
python3.11 -m venv .venv && . .venv/bin/activate && pip install -e .
cp .env.example .env            # FLAGSMITH_API_KEY, FLAGSMITH_ENVIRONMENT_KEY, ANTHROPIC_API_KEY
skillbench init                 # prints the plan, waits for "approve", creates and starts the experiment
skillbench run                  # tasks x seeds; one line per run with the variant Flagsmith chose
skillbench results              # decision card with Flagsmith's numbers and the verdict
skillbench promote              # ship the winner (or --keep-control), typed approve, report written
skillbench dashboard            # http://127.0.0.1:8765
```

Every command that writes to Flagsmith takes `--dry-run`, which prints the exact change and makes none. `FLAGSMITH_API_KEY` is an organisation API key (Organisation settings, API keys); `FLAGSMITH_ENVIRONMENT_KEY` is the client-side key of the environment to experiment in. Experimentation is a Flagsmith beta and must be enabled for the environment.

## How Flagsmith is used

| Flagsmith feature | Where in SkillBench | What it does |
|---|---|---|
| Multivariate flag `skill_variant` (`control` / `v2`) | `flagsmith_admin.py` creates it; `assign.py` reads it | The value names the folder under `skills/<skill>/` loaded as the agent's system prompt |
| Identities `run-<suite>-<task>-<seed>` with traits | `assign.py`, `runner.py` | One identity per agent run; deterministic, so a retry lands in the same bucket |
| Experiment `skillbench-<skill>-<date>` (100 % enrolled, 50/50) | `flagsmith_admin.py` | Flagsmith buckets each identity and locks the flag while the experiment runs |
| SDK `get_experiment_flag` (`$flag_exposure`) | `assign.py` | Records the exposure that conversions are joined on |
| Events `skill_exposed`, `task_passed`, `within_token_budget` | `runner.py` via SDK `track_event` | Conversions, batched by the SDK to the events API |
| Metrics `task_pass_rate` (primary) and `token_efficiency` (guardrail) | `flagsmith_admin.py` | Occurrence metrics over the two events, direction up |
| Experiment results (lift, credible interval, chance to win, SRM) | `analysis.py`, `results` | Flagsmith's Bayesian engine decides; SkillBench only applies the fixed rule |
| Experiment `complete` with a rollout decision | `promote` | Winner (or control) to 100 % after a typed approve |
| Flag write API (environment default) | `rollback` | Restores `control` at 100 % |

Handy checks while a run is going (`npm i -g @flagsmith/cli`):

```bash
flagsmith flag get skill_variant
flagsmith evaluate skill_variant --identity run-python-basics-parse-iso-dates-0
```

Endpoints and payload shapes, verified against Flagsmith's source: `docs/flagsmith-api.md`.

## The experiments

Decision rule, fixed in `skillbench.yaml` before any run: ship `v2` only if Flagsmith's chance to win on `task_pass_rate` is at least 95 % and `token_efficiency` is not losing (chance to win at least 5 %). A sample ratio mismatch blocks shipping. Otherwise: inconclusive, keep control.

Skill under test: `date-utils`. `control` is a 420-word, generic, wordy prompt; `v2` is 168 words, specific, with one worked example. Model: `claude-haiku-5-5`, concurrency 4.

### Experiment 1: `python-basics` (20 tasks x 10 seeds)

200 runs, 0 errors. Flagsmith enrolled 94 identities in control and 106 in v2 (sample ratio p = 0.40).

| Metric (Flagsmith) | Role | control | v2 | Lift | 95 % CI | Chance to win |
|---|---|---|---|---|---|---|
| task_pass_rate | primary | 100.0 % (n=94) | 100.0 % (n=106) | 0.0 % | [+0.0 %, +0.0 %] | 50.0 % |
| token_efficiency | guardrail | 97.9 % (n=94) | 100.0 % (n=106) | +2.2 % | [-0.9 %, +5.2 %] | 91.8 % |

**Decision: inconclusive, keep control.** Both skills passed every task, so the gate refused to ship on a tie. The local log shows what the metrics could not: v2 used 888 tokens per run against 1460 for control, 39 % less. The suite was too easy to separate the skills on correctness. Report: `docs/experiment/python-basics/EXPERIMENT_REPORT-date-utils.md`.

### Experiment 2: `python-edge-cases` (12 tasks x 10 seeds)

Harder contracts: strict ValueError rules, DST transitions, ISO week-year boundaries, month-end clamping, exact output formats. 192 runs, 0 errors. Flagsmith enrolled 86 identities in control and 106 in v2 (sample ratio p = 0.15).

| Metric (Flagsmith) | Role | control | v2 | Lift | 95 % CI | Chance to win |
|---|---|---|---|---|---|---|
| task_pass_rate | primary | 98.8 % (n=86) | 99.1 % (n=106) | +0.2 % | [-2.8 %, +3.2 %] | 55.8 % |
| token_efficiency | guardrail | 0.0 % (n=86) | 0.0 % (n=106) | collecting data | - | - |

**Decision: inconclusive, keep control.** The chance to win is 55.8 %, far from the 95 % bar, so `promote --keep-control` ended the experiment serving control after a typed approve. The guardrail produced no data: the budget of 1200 tokens was set from experiment 1 and this suite's longer prompts put every run over it (2748 tokens for v2, 3633 for control). That is on us, it is logged in `DECISIONS.md`, and it is exactly the kind of thing a fixed-before-the-run rule exposes instead of hiding. Report: `EXPERIMENT_REPORT-date-utils.md`.

### What the two experiments show

- Twice, the gate stopped a "v2 looks better" rollout that the data did not support. Without SkillBench, v2 would have shipped on the strength of being shorter.
- Twice, the local log measured what nobody had asked: v2 costs 24 to 39 % fewer tokens per run with no loss of correctness. At 10,000 agent runs a day that is 6 to 9 million tokens a day.
- The next experiment writes itself: make cost the primary metric and pass rate the guardrail, run the same loop, and ship v2 only if Flagsmith says it is cheaper without being worse.

## Use it on your own skills

1. Put two versions at `skills/<skill>/control/SKILL.md` and `skills/<skill>/<variant>/SKILL.md`.
2. Write a suite: `suites/<suite>/tasks/<id>.yaml` (prompt, files, check, timeout), starters in `starters/`, pytest files in `tests/`.
3. Point `skillbench.yaml` at them: `skill`, `variant`, `suite`, `model`, `token_budget`, `seeds`, `decision`.
4. `skillbench init`, `run`, `results`, `promote`.

Tasks are checked by any shell command run inside the sandbox; pytest is the convention. The `Agent` protocol in `skillbench/agents/base.py` is the one place to add another model provider.

## Architecture

```
skillbench.yaml ──> config.py ──┐
                                 ▼
init ──> flagsmith_admin.py ──> Flagsmith Admin API (flag, variant, metrics, experiment)
run  ──> runner.py ──> assign.py (SDK: identity -> variant, exposure, events)
                  ──> agents/anthropic_agent.py (one Claude call per run)
                  ──> sandbox.py (temp workspace, pytest checker, timeout)
                  ──> store.py (SQLite) ──> dashboard/ (FastAPI + SSE page)
results ──> analysis.py (Flagsmith results -> decision rule, local SRM cross-check)
promote / rollback ──> approval.py (decision card, typed approve) ──> flagsmith_admin.py
                   ──> report.py (EXPERIMENT_REPORT-<skill>.md)
```

Safety:

- Agent-written code runs only through `sandbox.py`: temp directory, subprocess with a stripped environment (no keys, no home), timeout, cleaned up afterwards.
- `init`, `promote` and `rollback` print the exact change, support `--dry-run`, and change Flagsmith only after a typed `approve`. Approver, timestamp and change go to `.skillbench/approvals.jsonl` and the report.
- Secrets come only from `.env`; nothing prints them, and HTTP client logging stays off because Flagsmith admin URLs carry the environment key.
- Flagsmith's numbers are labelled "Flagsmith"; SQLite counts are labelled "local". The winner is never computed locally.
- Retries reuse the identity, so Flagsmith's bucketing and exposure counts stay honest.

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest       # 93 unit tests, Flagsmith and Claude mocked
pytest -m integration                                  # opt-in, hits real Flagsmith with .env
```

Judgement calls are logged in `DECISIONS.md`. The demo script is in `docs/demo.md`.
