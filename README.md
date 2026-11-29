# SkillBench

A/B test agent skills the way you A/B test features: Flagsmith assigns a skill version to every agent run, collects the outcomes, and tells you which version wins before anyone rolls it out.

Teams change agent skills (`SKILL.md` system prompts) on gut feel. Nobody can prove that version B is better than version A before every run starts using it. SkillBench runs two versions of a skill against a fixed task suite, treats each agent run as one Flagsmith identity, and lets a Flagsmith experiment measure pass rate and token efficiency. A human types `approve` before the winner goes to 100 %.

## Demo

- Video: _link to follow_
- Dashboard after the real run (local counts on top, Flagsmith's numbers in the middle, live feed below):

![SkillBench dashboard](docs/dashboard.png)

## 60-second quick start

```bash
git clone <this repo> && cd skillbench
python -m venv .venv && . .venv/bin/activate && pip install -e .
cp .env.example .env            # FLAGSMITH_API_KEY, FLAGSMITH_ENVIRONMENT_KEY, ANTHROPIC_API_KEY
skillbench init                 # plan -> type "approve" -> flag, variant, metrics, experiment created and started
skillbench run                  # 20 tasks x 10 seeds; each run asks Flagsmith which skill to load
skillbench results              # Flagsmith's lift, credible interval and chance to win, plus the decision rule
skillbench promote              # decision card -> type "approve" -> winner rolled out to 100 %, report written
skillbench rollback             # control back to 100 % (also behind a typed approve)
skillbench dashboard            # live run feed + Flagsmith panel at http://127.0.0.1:8765
```

Every command that writes to Flagsmith takes `--dry-run`, which prints the exact change and makes none.

`FLAGSMITH_API_KEY` is an organisation API key (Organisation settings -> API keys). `FLAGSMITH_ENVIRONMENT_KEY` is the client-side key of the environment you want to experiment in. Experimentation is a Flagsmith beta; it needs an environment with experimentation enabled.

## How Flagsmith is used

| Flagsmith feature | Where in SkillBench | What it does |
|---|---|---|
| Multivariate flag `skill_variant` (`control` / `v2`) | `flagsmith_admin.py` creates it; `assign.py` reads it | The value is the folder under `skills/date-utils/` loaded as the agent's system prompt |
| Identities `run-<suite>-<task>-<seed>` with traits | `assign.py`, `runner.py` | One identity per agent run; deterministic, so retries reuse the bucket |
| Experiment `skillbench-date-utils-<date>` (100 % enrolled, 50/50) | `flagsmith_admin.py` | Flagsmith buckets each identity into control or v2 and locks the flag while running |
| SDK `get_experiment_flag` (`$flag_exposure`) | `assign.py` | Records the exposure Flagsmith joins conversions on |
| Events `skill_exposed`, `task_passed`, `within_token_budget` | `runner.py` via SDK `track_event` | Conversions; the SDK batches them to the events API |
| Metrics `task_pass_rate` (primary) and `token_efficiency` (guardrail) | `flagsmith_admin.py` | Occurrence metrics over the two events, direction up |
| Experiment results (lift, 95 % credible interval, chance to win, SRM) | `analysis.py`, `results` command | Flagsmith's Bayesian engine decides; we only apply the fixed decision rule |
| Experiment `complete` with a rollout decision | `promote` command | Rolls the winner (or control) out to 100 % after a typed approve |
| Flag write API (environment default) | `rollback` command | Restores `control` at 100 % |

Remove Flagsmith and nothing assigns, measures or decides.

Useful CLI checks while a run is going (`npm i -g @flagsmith/cli`):

```bash
flagsmith flag get skill_variant
flagsmith evaluate skill_variant --identity run-python-basics-parse-iso-dates-0
```

## The experiment

- Hypothesis: the shorter `v2` skill with one worked example raises the task pass rate over `control` without lowering the share of runs within the token budget.
- Setup: skill `date-utils`, suite `python-basics` (20 tasks, pytest checkers), model `claude-haiku-5-5`, token budget 3000, 10 seeds, concurrency 4, about 100 runs per variant.
- Decision rule (fixed in `skillbench.yaml`): ship `v2` only if Flagsmith's chance to win on `task_pass_rate` is at least 95 % and `token_efficiency` is not losing. Otherwise: inconclusive, keep control.
- Run: 200 runs on 29 Nov 2026, 0 errors; Flagsmith enrolled 94 identities in control and 106 in v2 (sample ratio check passed, p = 0.40).

| Metric (Flagsmith) | Role | control | v2 | Lift | 95 % credible interval | Chance to win |
|---|---|---|---|---|---|---|
| task_pass_rate | primary | 100.0 % (n=94) | 100.0 % (n=106) | 0.0 % | [+0.0 %, +0.0 %] | 50.0 % |
| token_efficiency | guardrail | 97.9 % (n=94) | 100.0 % (n=106) | +2.2 % | [-0.9 %, +5.2 %] | 91.8 % |

- Decision: **inconclusive, keep control**. Both skills pass every task with Haiku, so the primary metric is a tie and the gate refused to ship. `promote` ended the experiment serving control only after a typed approve.
- What we learned anyway: v2 used 888 tokens per run on average against 1460 for control (local log, 39 % less) and never left the budget. The suite is too easy to separate the skills on correctness; the next experiment should use harder tasks or make cost the primary metric.
- Full numbers: `EXPERIMENT_REPORT-date-utils.md`; raw run log and Flagsmith snapshot in `docs/experiment/`.

## Use it on your own skills

1. Put two versions of a skill at `skills/<skill>/control/SKILL.md` and `skills/<skill>/<variant>/SKILL.md`.
2. Write a suite: `suites/<suite>/tasks/<id>.yaml` (prompt, files, check, timeout), starters in `starters/`, pytest files in `tests/`.
3. Point `skillbench.yaml` at them (`skill`, `variant`, `suite`, `model`, `token_budget`, `decision`).
4. `skillbench init`, `run`, `results`, `promote`.

Only Python tasks checked with a shell command are supported today; the `Agent` protocol in `skillbench/agents/base.py` is the place to add another model provider.

## Architecture

```
skillbench.yaml ──> config.py ──┐
                                 ▼
init ──> flagsmith_admin.py ──> Flagsmith Admin API (flag, variant, metrics, experiment)
run  ──> runner.py ──> assign.py (SDK: identity -> variant, events)
                  ──> agents/anthropic_agent.py (one Claude call per run)
                  ──> sandbox.py (temp workspace, pytest checker, timeout)
                  ──> store.py (SQLite) ──> dashboard/ (FastAPI + SSE page)
results ──> analysis.py (Flagsmith results -> decision rule, local SRM cross-check)
promote / rollback ──> approval.py (decision card, typed approve) ──> flagsmith_admin.py
                   ──> report.py (EXPERIMENT_REPORT-<skill>.md)
```

Safety:

- Agent-written code runs only through `sandbox.py`: temp directory, subprocess with a stripped environment, timeout, cleaned up afterwards.
- `init`, `promote` and `rollback` print the exact change, support `--dry-run`, and change Flagsmith only after a typed `approve`. Approver, timestamp and change are appended to `.skillbench/approvals.jsonl` and to the report.
- Secrets come only from `.env`; nothing prints them.
- Flagsmith's numbers are labelled "Flagsmith"; SQLite counts are labelled "local". The winner is never computed locally.

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest
pytest -m integration   # one opt-in test against real Flagsmith (needs .env)
```

Decisions made along the way are in `DECISIONS.md`. The Flagsmith endpoints used are documented in `docs/flagsmith-api.md`.
