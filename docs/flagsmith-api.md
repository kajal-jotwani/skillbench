# Flagsmith API surface used by SkillBench

Verified against the Flagsmith server source (`api/experimentation/*`, `api/features/future/*`)
and the Python SDK 6.7.0 on 2026-11-29. Experimentation is in beta.

## Auth and hosts

- Admin API: `https://api.flagsmith.com/api/v1/` (and `/api/__future__/` for the flag write API).
  Header: `Authorization: Api-Key <FLAGSMITH_API_KEY>` (organisation API key).
- SDK (identity evaluation): `https://edge.api.flagsmith.com/api/v1/`, header `X-Environment-Key`.
- Events ingestion: `https://events.api.flagsmith.com/v1/events` (the SDK handles this).
- `environment_api_key` in admin paths is the client-side environment key.

## Admin endpoints

| Purpose | Method and path | Body / notes |
|---|---|---|
| Environment info | `GET environments/{env_key}/` | `{id, name, api_key, project}` (project is the id) |
| Find feature | `GET projects/{project_id}/features/?search={name}` | paginated `{results: [...]}` |
| Create MV feature | `POST projects/{project_id}/features/` | `{"name","type":"MULTIVARIATE","initial_value":"control","default_enabled":true,"multivariate_options":[{"type":"unicode","string_value":"v2","default_percentage_allocation":0}]}` -> feature with `multivariate_options[].id` |
| Set variant key | `PATCH projects/{project_id}/features/{feature_id}/mv-options/{option_id}/` | `{"feature": feature_id, "key": "v2", "type": "unicode", "string_value": "v2", "default_percentage_allocation": 0}`. `key` is required for exposures: the engine reports `variant = option.key`, `control` for the unallocated remainder. `control` is reserved. |
| Warehouse connections | `GET/POST environments/{env_key}/warehouse-connections/` | POST `{"warehouse_type":"flagsmith"}` (no config). 409 if one exists; 400 "not available on your plan" possible. Results still compute from the managed store when no connection exists. |
| Metrics | `GET/POST environments/{env_key}/experiment-metrics/` | `{"name","description","aggregation":"occurrence","direction":"up","definition":{"version":1,"event":"task_passed"}}`. aggregation: count/sum/mean/occurrence; direction: up/down/informational |
| Experiments | `GET/POST environments/{env_key}/experiments/` | see below |
| Experiment detail | `GET environments/{env_key}/experiments/{id}/` | includes `feature.multivariate_options`, `metrics[]`, `experiment_rollout` |
| Start / pause | `POST .../experiments/{id}/start/`, `.../pause/` | no body |
| Rollout | `PATCH .../experiments/{id}/rollout/` | same shape as `experiment_rollout` |
| Complete | `POST .../experiments/{id}/complete/` | `{"rollout_decision":"control"}` or `{"rollout_decision":"variant","rollout_variant":<option_id>}` or `{"rollout_decision":"disable"}`. Sets the environment default (winner at weight 100) and removes the rollout override. |
| Results | `POST .../experiments/{id}/results/refresh/` (202, throttled 5 min) then `GET .../experiments/{id}/results/` | `{"results": {"as_of","last_error_at","refresh_requested_at","payload","is_final"} | null}` |
| Exposures | `POST .../exposures/refresh/`, `GET .../exposures/` | `{"exposures": {..., "payload"}}` |
| Flag read/write (future API) | `GET/PATCH https://api.flagsmith.com/api/__future__/environments/{env_key}/features/{feature_id}/` | PATCH `{"environment_default": {"enabled": true, "value": {"type":"string","value":"control"}, "variants": [{"id": option_id, "weight": 0}]}}`. Used by `rollback`. |

Status values: `created`, `running`, `paused`, `completed`. Experiments only accept MULTIVARIATE features;
one active experiment per feature (409 otherwise).

### Create experiment body

```json
{
  "feature": 123,
  "name": "skillbench-date-utils-20261129",
  "hypothesis": "...",
  "metrics": [
    {"metric": 11, "expected_direction": "increase"},
    {"metric": 12, "expected_direction": "not_decrease"}
  ],
  "experiment_rollout": {
    "enabled": true,
    "rollout_percentage": 100,
    "feature_state_value": {"type": "string", "value": "control"},
    "multivariate_feature_state_values": [
      {"multivariate_feature_option": 456, "percentage_allocation": 50}
    ]
  }
}
```

Create returns `status: "created"`; `start` moves it to `running` and serves traffic.
`expected_direction`: increase / decrease / not_increase / not_decrease.

### Results payload (`asdict(ResultsSummary)`)

```json
{
  "srm_p_value": 0.42,
  "metrics": [
    {
      "metric_id": 11,
      "variants": {"control": {"n": 100, "sum": 71.0, "sum_squares": 71.0},
                   "v2": {"n": 98, "sum": 84.0, "sum_squares": 84.0}},
      "inference": {"v2": {"lift": 0.207, "ci_low": 0.05, "ci_high": 0.36, "chance_to_win": 0.994}},
      "conversions_timeseries": {"granularity": "hour", "points": [...]}
    }
  ],
  "exposures_timeseries": {"granularity": "hour", "points": [{"bucket": "...", "new_identities": {"control": 10, "v2": 9}}]}
}
```

`inference[variant]` is `null` while "collecting data": fewer than 50 identities in an arm or, for occurrence
metrics, fewer than 5 conversions. `srm_p_value` is `null` when Flagsmith skips the check (fewer than 100
identities, or the environment default has no keyed allocation). Winning = chance_to_win > 0.95, losing < 0.05.

## Python SDK (flagsmith >= 6.3.0)

```python
from flagsmith import EventProcessorConfig, Flagsmith
client = Flagsmith(environment_key=KEY, enable_events=True,
                   event_processor_config=EventProcessorConfig(max_buffer_items=1))
flag = client.get_experiment_flag("skill_variant", identifier, traits)  # sends $flag_exposure
flag.variant            # "control" | "v2" | None;  flag.experiment.in_experiment, flag.experiment.id
client.track_event("task_passed", identifier=identifier)
client.flush_events(); client.close()
```

`get_experiment_flag` only sends the exposure when the flag exists, is enabled, the identity is enrolled
(`flag.experiment.in_experiment`) and the flag has a variant key.
