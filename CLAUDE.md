# CLAUDE.md — SkillBench

You are building **SkillBench** for the Toggle Wars hackathon (WeMakeDevs × Flagsmith), Track 02: AI Agents and Feature Flags.
Hard deadline: **8:00 PM IST, 29 Nov 2026** (repo, README, demo video). Feature freeze at **6:00 PM IST**.

Read this whole file before writing code. It is your full brief. Work autonomously: make reasonable decisions, log them, keep going.

---

## 1. What we are building

**Problem:** Teams change agent skills (SKILL.md files) and prompts on gut feel. Nobody can prove version B is better than version A before every agent run starts using it.

**Solution:** A Python CLI that A/B tests two versions of a skill on a fixed task suite. **Flagsmith** assigns the version per agent run, records the outcome events, and computes the winner. A human approves before the winner is rolled out to 100%.

```
skillbench init      # create flag, variants, metrics, experiment in Flagsmith (asks for approval)
skillbench run       # run task suite; each run = one Flagsmith identity; send events
skillbench results   # read Flagsmith's analysis, apply the decision rule
skillbench promote   # decision card -> human types "approve" -> roll winner to 100%, write report
skillbench rollback  # restore control to 100%
```

### Judging criteria (optimise for these)
1. **Use of Flagsmith:** Flagsmith does real work. It assigns, measures and decides. Remove it and nothing works.
2. **Impact:** any team with a `skills/` folder could use it tomorrow.
3. **Creativity:** A/B testing agent behaviour, with agent runs as real traffic.
4. **Demo video:** problem, live run, Flagsmith results, approval, rollout.
5. **Track 02:** uses the Flagsmith CLI, API or MCP; saves real time; a human approves changes; clear output.

---

## 2. Spec

### Flagsmith objects (names are fixed; do not rename)
| Object | Key | Details |
|---|---|---|
| Multivariate flag | `skill_variant` | control value `control`, one variant `v2`; value = folder under `skills/<skill>/` |
| Identity | `run-<suite>-<task_id>-<seed>` | one per agent run; traits `suite`, `task_id`, `seed`, `model` |
| Event | `skill_exposed` | when the variant is loaded into the agent |
| Event | `task_passed` | only when the checker passes |
| Event | `within_token_budget` | when total tokens < budget in `skillbench.yaml` |
| Metric (primary) | `task_pass_rate` | occurrence of `task_passed`, direction up |
| Metric (guardrail) | `token_efficiency` | occurrence of `within_token_budget`, direction up |
| Experiment | `skillbench-<skill>-<YYYYMMDD>` | flag `skill_variant`, 100% enrolled, 50/50, primary `task_pass_rate` |

### Run loop (per task × seed)
1. Build identity → get `skill_variant` from the Flagsmith Python SDK (6.3.0+).
2. Load `skills/<skill>/<variant>/SKILL.md` as the system prompt → send `skill_exposed`.
3. Call the LLM via the agent adapter in a fresh temp workspace.
4. Run the task's checker in the sandbox (subprocess, 60 s timeout).
5. Send `task_passed` / `within_token_budget` when true. Write a row to SQLite. Push it to the dashboard.
6. On error: log it, send no success events, continue. Retries reuse the same identity.

### Decision rule (fixed before the run, stored in `skillbench.yaml`)
Ship `v2` only if Flagsmith's chance to win on `task_pass_rate` ≥ 95% **and** `token_efficiency` is not worse. Otherwise the verdict is "inconclusive, keep control".

### Task spec — `suites/<suite>/tasks/<id>.yaml`
```yaml
id: parse-iso-dates
prompt: Write parse_dates(s) that returns all ISO-8601 dates in s as date objects.
files: [starter.py]
check: pytest -q tests/test_parse_dates.py
timeout_s: 60
```

### Repo layout
```
skillbench.yaml              # skill, variants, suite, model, token budget, decision rule
skillbench/
  cli.py                     # Typer commands only; no business logic
  config.py                  # load + validate skillbench.yaml (pydantic)
  flagsmith_admin.py         # Flagsmith CLI + `flagsmith api` calls: flags, metrics, experiment, rollout
  assign.py                  # SDK: identity -> variant, track events
  runner.py                  # task x seed loop, concurrency, retries
  agents/base.py             # Agent protocol: run(system, prompt, workspace) -> AgentResult
  agents/anthropic_agent.py
  sandbox.py                 # temp workspace, checker subprocess, timeout
  analysis.py                # fetch Flagsmith results, SRM cross-check, decision rule
  approval.py                # decision card + approve/reject prompt
  report.py                  # EXPERIMENT_REPORT-<skill>.md
  store.py                   # SQLite run log
  dashboard/app.py, index.html
skills/date-utils/control/SKILL.md
skills/date-utils/v2/SKILL.md
suites/python-basics/tasks/*.yaml, tests/, starters/
tests/                       # our own unit tests
DECISIONS.md                 # your decision log (see section 4)
README.md
.env.example
```

### Stack
Python 3.11 · `flagsmith` SDK ≥ 6.3.0 · Typer + Rich · pydantic · FastAPI + server-sent events + one static HTML page · SQLite (stdlib `sqlite3`) · `anthropic` SDK · pytest · `ruff` for lint and format.

---

## 3. Build order (do not skip ahead)

1. **Flagsmith spike:** create the flag, metrics and experiment; send events for one test identity; see them in the dashboard.
2. **Core loop:** `assign.py`, `agents/`, `sandbox.py`, `runner.py`, `store.py`. Five tasks passing end to end.
3. **Suite:** 20 small Python tasks with pytest checkers, plus two skill versions. `v2` is shorter and adds one worked example, so token use differs measurably.
4. **Real run:** about 100 runs per variant, concurrency 4.
5. **Results and approval:** `results`, decision rule, `promote`, `rollback`, report.
6. **Dashboard:** per-variant pass rate, tokens, live run feed, Flagsmith chance to win. If short on time, use a Rich live table instead.
7. **README** and final report numbers. Stop features at 6:00 PM IST.

After each step: run it end to end, run `ruff check`, `ruff format` and `pytest`, then commit.

---

## 4. How to work without asking me

**Default: decide and continue.** When something is ambiguous, pick the simplest option that fits this spec, write one line in `DECISIONS.md` (`- <date time> <decision> — <reason>`), and keep going.

**Stop and ask only if:**
- a required secret is missing from `.env`;
- a Flagsmith endpoint or CLI command you need is not in the official docs or the `flagsmith-cli` README after you checked both;
- an action would change a flag in a non-development environment outside the `promote` / `rollback` approval flow;
- an action would delete data, rewrite git history or spend beyond the run cap below.

**Never:**
- guess API endpoints or invent SDK methods; read the source or docs first;
- compute the experiment winner ourselves; Flagsmith's numbers are the source of truth;
- add features outside section 3 before all of section 3 is done;
- leave the repo in a broken state at a commit.

**Sources to check before writing Flagsmith code:**
- https://docs.flagsmith.com/experimentation
- https://docs.flagsmith.com/integrating-with-flagsmith/CLI
- https://github.com/Flagsmith/flagsmith-cli (README, commands)
- the Flagsmith Python SDK source for `track_event` and identity APIs

**Run cap:** at most 120 runs per variant per experiment; cheapest model that passes the tasks; concurrency ≤ 4.

---

## 5. Code rules

### Design
- Small modules with one job each. `cli.py` parses arguments and calls functions, nothing more.
- Pure functions for logic (decision rule, SRM check, identity building). Side effects (network, disk, subprocess) live at the edges.
- Pass dependencies in (Flagsmith client, agent, store). No hidden globals. This keeps things testable.
- One way to do each thing. Don't add a second LLM adapter, config format or output mode until the first one is finished.
- Prefer the standard library. Add a dependency only if it removes real code.

### Naming
- Names say what a thing is: `identity_for(task, seed)`, not `make_id()`; `pass_rate`, not `pr`.
- Booleans read as questions: `is_passed`, `has_budget_left`.
- Constants in `UPPER_SNAKE` at the top of the module that owns them.
- Event, flag and metric keys are defined once, in `assign.py`, and imported everywhere else.

### Functions
- Aim for ≤ 30 lines; hard limit 50. Split when a function needs a comment to explain its sections.
- ≤ 4 parameters; group the rest into a dataclass or pydantic model.
- Return early; avoid nesting deeper than 2 levels.
- Full type hints on every public function. `mypy`-clean is a bonus, not a blocker.

### Errors
- Fail loudly at startup on bad config or missing secrets, with one clear message naming the fix.
- Inside the run loop, catch per-run errors, record them, and continue. One bad task must not kill the experiment.
- Never use bare `except:`; catch specific exceptions. Never swallow an error silently.
- Network calls get a timeout and at most 2 retries with backoff.

### Safety
- Secrets come only from `.env` (`FLAGSMITH_API_KEY`, `FLAGSMITH_ENVIRONMENT_KEY`, `ANTHROPIC_API_KEY`). Commit `.env.example`, never `.env`. Never print a secret.
- Agent-written code runs only through `sandbox.py`: temp directory, subprocess, timeout, cleaned up afterwards.
- Every command that writes to Flagsmith supports `--dry-run`, which prints the exact change and makes none.
- Flag changes in non-development environments happen only after a typed `approve`. Record approver, timestamp and the exact change.

### Output
- Terminal output uses Rich: one clear line per step, a table for results, a boxed decision card. No walls of logs.
- Numbers from Flagsmith are labelled "Flagsmith"; local counts are labelled "local".
- Use `logging` for debug detail (off by default, `--verbose` to enable). Never use `print` for debugging.

### Tests
- Unit-test the pure logic: identity building, decision rule, SRM cross-check, config validation, report rendering.
- Mock Flagsmith and the LLM in unit tests. Keep one small, opt-in integration test (`-m integration`) that hits real Flagsmith.
- A test name says the behaviour: `test_inconclusive_when_chance_below_threshold`.

---

## 6. Comment rules

Comments explain **why**, not what. The code already says what.

**Do:**
```python
# Flagsmith buckets by identity, so retries must reuse it or the split skews.
identity = identity_for(task, seed)

# Occurrence metrics only: send a yes/no budget event instead of raw tokens.
if result.total_tokens < cfg.token_budget:
    track(identity, EVENT_WITHIN_BUDGET)
```

**Don't:**
```python
# This function builds the identity for the given task and seed and returns it
# so that it can be used later to evaluate the feature flag in Flagsmith.  <- restates the code
# Loop over tasks                                                         <- obvious
# IMPORTANT!!! Make sure to carefully handle all errors here              <- noise
```

Rules:
- One line where possible; at most 2 lines. If you need more, the code needs refactoring, or the explanation belongs in the README.
- Write a comment only for a non-obvious reason, a constraint from Flagsmith or the LLM API, a workaround, or a link to the doc that justifies a choice.
- Docstrings: one line on public functions, only if the name isn't enough. No Args/Returns blocks that repeat the type hints.
- No commented-out code. No TODOs without a reason (`# TODO: switch to value metric if Flagsmith adds it`).
- No filler words: "simply", "just", "basically", "robust", "seamless", "comprehensive", "leverage".
- Plain English, lowercase after `#` unless it starts with a name.

The same tone applies to commit messages, README text and CLI output: short, specific, no hype, no emoji.

---

## 7. Git

- Commit after each working step from section 3, plus any time a meaningful piece works.
- Message format: `<area>: <what changed>` in the imperative, ≤ 72 characters. Examples: `runner: send exposure before agent call`, `analysis: add SRM cross-check`.
- Never commit secrets, `.env`, SQLite files or temp workspaces (add them to `.gitignore` first).
- Never force-push or rewrite history.

---

## 8. README (judges read this first)

Sections, in order, short:
1. One-line pitch and the problem (3 sentences).
2. Demo video link and one screenshot.
3. 60-second quick start (clone, `.env`, `init`, `run`, `results`, `promote`).
4. **How Flagsmith is used:** a table of feature → where → what it does.
5. The experiment: hypothesis, setup, Flagsmith results, decision.
6. Use it on your own skills: point `skillbench.yaml` at your `skills/` folder and suite.
7. Architecture (one diagram or a short component list) and safety notes (approval, dry-run, sandbox).

---

## 9. Definition of done

- [ ] `init → run → results → promote` works from a clean clone with only `.env` filled.
- [ ] One real experiment: ≥ 50 runs per variant, all assigned by Flagsmith, visible in the Flagsmith dashboard.
- [ ] Sample ratio check passes, or the report flags it.
- [ ] Winner rolled out only after a typed approval; `rollback` works.
- [ ] `EXPERIMENT_REPORT-<skill>.md` committed with Flagsmith's numbers and the decision.
- [ ] `ruff check`, `ruff format --check` and `pytest` all pass.
- [ ] README complete per section 8.
- [ ] `DECISIONS.md` lists every judgement call you made.

When everything is ticked, stop and write a 5-line summary: what works, the experiment result, known gaps, and the exact commands for the demo.
