# Demo script (about 3 minutes)

1. Problem (20 s): show `skills/date-utils/control/SKILL.md` and `skills/date-utils/v2/SKILL.md`. "Which one is better? Today teams guess."
2. Setup (30 s): `cat skillbench.yaml` (decision rule fixed up front), then `skillbench init --dry-run` and the Flagsmith UI: flag `skill_variant`, metrics, experiment `skillbench-date-utils-<date>` running at 50/50.
3. Live run (60 s): `skillbench dashboard` in one pane, `skillbench run --seeds 1` in another. Point at Flagsmith's reason `SPLIT; weight=50.0` with `flagsmith evaluate skill_variant --identity run-python-basics-parse-iso-dates-0`.
4. Results (40 s): Flagsmith experiment page (exposures, chance to win, credible interval), then `skillbench results` showing the same numbers labelled "Flagsmith" and the verdict.
5. Approval and rollout (30 s): `skillbench promote` -> decision card -> type `approve` -> Flagsmith flag now serves the winner at 100 %. Show `EXPERIMENT_REPORT-date-utils.md`. Mention `skillbench rollback`.
