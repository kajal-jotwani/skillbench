# Decision log

One line per judgement call: `- <date time> <decision> — <reason>`.

- 2026-11-29 12:55 IST Target Python >= 3.11 but develop on 3.11 in `.venv` — the brief says 3.11; the container ships 3.13, so uv created a 3.11 venv.
- 2026-11-29 13:05 IST Read Flagsmith's experimentation API from the server source on GitHub (`api/experimentation/*`, `api/features/future/*`) and the installed SDK, recorded in `docs/flagsmith-api.md` — docs.flagsmith.com is not reachable from the build container; the source is the most exact reference anyway.
- 2026-11-29 13:20 IST `flagsmith_admin.py` calls the Admin REST API directly with httpx (`Authorization: Api-Key`) instead of shelling out to the `flagsmith` CLI — testable with a fake transport, no extra binary for a clean clone; the README shows the equivalent CLI commands for inspection.
- 2026-11-29 13:20 IST Exposure is recorded by the SDK's `get_experiment_flag` (`$flag_exposure`, what Flagsmith joins results on) and we also send the spec's `skill_exposed` custom event — both: one drives the stats, the other is the human-readable trail.
- 2026-11-29 13:20 IST `within_token_budget` counts input + output tokens of the single agent call — the spec says "total tokens"; thinking tokens are billed as output so they are included.
- 2026-11-29 13:20 IST Guardrail "not worse" means Flagsmith's chance to win for `token_efficiency` is at least 5 % (not "losing" in Flagsmith's glossary); configurable as `decision.guardrail_min_chance_to_win` — a stricter rule (>= 50 %) would veto v2 on noise.
- 2026-11-29 13:20 IST A metric still "collecting data" (Flagsmith returns no inference under 50 identities or 5 conversions per arm) makes the verdict inconclusive — we never compute the winner ourselves.
- 2026-11-29 13:25 IST Suite layout: `files` are module names copied from `suites/<suite>/starters/`, tests live in `suites/<suite>/tests/` and the whole directory is copied into each workspace — one directory per suite, the checker command picks the one file it needs.
- 2026-11-29 13:25 IST Identities are deterministic (`run-<suite>-<task>-<seed>`), so `skillbench run` skips identities already recorded without error — reruns reuse the bucket, which keeps Flagsmith's split and exposures stable.
- 2026-11-29 13:25 IST The dashboard polls SQLite and streams new rows over SSE instead of the runner pushing to it — the run and the dashboard stay decoupled; the runner never needs the server up.
- 2026-11-29 13:25 IST `results` writes `.skillbench/results.json`; the dashboard, `promote` and the report all read that one snapshot — one source for Flagsmith's numbers in every output.
- 2026-11-29 13:30 IST Model for the agent runs: `claude-haiku-5-5` — the cheapest current model; tasks are small functions.
- 2026-11-29 13:30 IST Added `skillbench/state.py`, `context.py` and `commands.py` beyond the listed layout — `cli.py` stays "Typer commands only" and the wiring has one home.
- 2026-11-29 13:30 IST The multivariate option gets `key = v2` via the mv-options endpoint right after creation — the engine reports `variant = option.key`, and the SDK sends no exposure when the key is missing.
- 2026-11-29 13:30 IST `init` tries to connect the managed Flagsmith warehouse and continues with a warning if the plan does not allow it — results are computed from the managed store when no connection exists.
- 2026-11-29 13:30 IST Local SRM check is a chi-square test on distinct enrolled identities per variant against 50/50 — Flagsmith skips its own SRM check when the environment default has no keyed allocation (which is the case during an experiment), so the cross-check is ours.
- 2026-11-29 13:40 IST (runner) checker runs with HOME set to the workspace, stdin closed, and only PATH/PYTHONPATH in the environment — agent code cannot read dotfiles, hang on input or see API keys.
- 2026-11-29 13:40 IST (runner) seeds count from 0; a failed `assign()` records variant `unassigned`; a missing skill file is an error row with no events; `skill_exposed` is sent before the agent call, so an agent failure still leaves the exposure.
- 2026-11-29 13:40 IST (runner) `within_token_budget` is sent whenever total tokens are under budget, even on a failed check — the spec defines it that way; error rows record zero tokens and never count as within budget.
- 2026-11-29 13:40 IST (agent) a `refusal` or `max_tokens` stop writes no file — a cut-off file would be graded as a real attempt.
- 2026-11-29 13:40 IST (suite) task ids are kebab-case, modules snake_case; `word_frequency` returns sorted pairs so ordering is testable; 14 of 20 tasks are date/time themed, 7 are edge-case heavy.
- 2026-11-29 13:40 IST (dashboard) `/api/summary` returns empty data before the first run; SSE opens the database only once the file exists; all content is built with textContent, never innerHTML.
- 2026-11-29 14:45 IST Flagsmith admin key is stored as a network secret of the cloud environment and the proxy injects it; `.env` holds the placeholder `proxy-injected` in this container — the code still reads the key from `.env` as the spec requires; on a laptop the real key goes there.
- 2026-11-29 14:50 IST Environment key read from the Admin API (`GET environments/?project=`) instead of asking for it — it is the client-side key, designed to be public.
- 2026-11-29 15:05 IST `ANTHROPIC_API_KEY` comes from an environment variable of the cloud environment — Anthropic hosts cannot take a network secret; the user chose this over running locally.
- 2026-11-29 15:10 IST `init` was approved by the user through the session's question dialog and the word `approve` passed to the prompt on their behalf; the approver recorded is their GitHub handle — the gate stays a typed word for every other use.
- 2026-11-29 15:15 IST The managed warehouse connection already existed (Flagsmith auto-connects it, status `pending_connection`), so `init` planned no warehouse step — nothing to create.
- 2026-11-29 15:20 IST `results` exits 0 when the verdict is ship and 3 when inconclusive/keep control — scripts can branch on it without parsing output.
- 2026-11-29 15:40 IST Reverted `max_buffer_items=1` to the SDK default of 1000 — the SDK drops the oldest event once the buffer is over its max, so a buffer of one lost almost every event under 4 threads (found by the pre-run review); `run` flushes and closes the client at the end instead.
- 2026-11-29 15:40 IST The per-run boundary in `runner.run_one` catches `Exception` (logged with the traceback and recorded as an error row) — an unlisted exception type must not abort a paid 200-run loop; nothing is swallowed.
- 2026-11-29 15:40 IST SQLite queries take an `experiment_id` — identities repeat across experiments, so an old smoke run would otherwise make `run` skip identities and skew the local SRM check.
- 2026-11-29 15:40 IST `results` waits for Flagsmith's queued refresh (`as_of` moves) before reading — the refresh endpoint returns 202 and computes in the background.
- 2026-11-29 15:40 IST A sample ratio mismatch (local check or Flagsmith's p-value under 0.001) forces the verdict to inconclusive — a broken split makes every other number suspect.
- 2026-11-29 15:40 IST `run` and `results` warn about identities that errored without a later success — an exposed identity with no outcome counts as a failure in Flagsmith, so retry them before deciding.
