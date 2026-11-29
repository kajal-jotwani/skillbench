import json

import httpx
import pytest
import respx

from skillbench.analysis import fetch_snapshot, wait_for_refresh
from skillbench.config import DecisionRule, SkillBenchConfig
from skillbench.flagsmith_admin import (
    AdminClient,
    ExperimentInfo,
    ExperimentMetricInfo,
    FeatureInfo,
    FlagsmithAdminError,
    VariantOption,
    apply_init,
    describe,
    plan_init,
    promote,
    rollback,
)

API = "https://api.flagsmith.com/api/v1/"
FUTURE = "https://api.flagsmith.com/api/__future__/"
ENV = "env-key-123"
ENV_URL = f"{API}environments/{ENV}/"
KEY = "secret-org-key"

ENVIRONMENT = {"id": 5, "name": "Development", "api_key": ENV, "project": 9}
OPTION = {"id": 456, "key": "v2", "type": "unicode", "string_value": "v2"}
FEATURE = {"id": 123, "name": "skill_variant", "multivariate_options": [OPTION]}
METRICS = [
    {
        "id": 11,
        "name": "task_pass_rate",
        "aggregation": "occurrence",
        "direction": "up",
        "definition": {"version": 1, "event": "task_passed"},
    },
    {
        "id": 12,
        "name": "token_efficiency",
        "aggregation": "occurrence",
        "direction": "up",
        "definition": {"version": 1, "event": "within_token_budget"},
    },
]
EXPERIMENT = {
    "id": 77,
    "name": "skillbench-date-utils-20261129",
    "status": "running",
    "feature": {"id": 123, "multivariate_options": [OPTION]},
    "metrics": [
        {"metric": {"id": 11, "name": "task_pass_rate"}, "expected_direction": "increase"},
        {"metric": {"id": 12, "name": "token_efficiency"}, "expected_direction": "not_decrease"},
    ],
}


@pytest.fixture
def cfg() -> SkillBenchConfig:
    return SkillBenchConfig(skill="date-utils", suite="python-basics")


@pytest.fixture
def client():
    with httpx.Client() as http:
        yield AdminClient(KEY, API, http=http, sleep=lambda _: None)


@pytest.fixture
def mock():
    with respx.mock(assert_all_called=False) as router:
        yield router


def body_of(route: respx.Route, index: int = -1) -> dict:
    return json.loads(route.calls[index].request.content)


def mock_existing_state(mock, experiments: list[dict], warehouses: list[dict]) -> None:
    mock.get(ENV_URL).respond(json=ENVIRONMENT)
    mock.get(f"{ENV_URL}warehouse-connections/").respond(json=warehouses)
    mock.get(f"{API}projects/9/features/").respond(
        json={"count": 1, "next": None, "results": [FEATURE]}
    )
    mock.get(f"{ENV_URL}experiment-metrics/").respond(json={"results": METRICS, "next": None})
    mock.get(f"{ENV_URL}experiments/").respond(json={"results": experiments, "next": None})


def test_environment_lookup_sends_api_key_header(mock, client):
    route = mock.get(ENV_URL).respond(json=ENVIRONMENT)
    environment = client.get_environment(ENV)
    assert (environment.id, environment.project_id, environment.name) == (5, 9, "Development")
    assert route.calls[0].request.headers["Authorization"] == f"Api-Key {KEY}"


def test_create_feature_and_patch_variant_key_bodies(mock, client):
    create = mock.post(f"{API}projects/9/features/").respond(201, json=FEATURE)
    patch = mock.patch(f"{API}projects/9/features/123/mv-options/456/").respond(json=OPTION)
    feature = client.create_multivariate_feature(9, "skill_variant", "control", "v2")
    client.set_variant_key(9, feature.id, 456, "v2", "v2")
    assert body_of(create) == {
        "name": "skill_variant",
        "type": "MULTIVARIATE",
        "initial_value": "control",
        "default_enabled": True,
        "multivariate_options": [
            {"type": "unicode", "string_value": "v2", "default_percentage_allocation": 0}
        ],
    }
    assert body_of(patch) == {
        "feature": 123,
        "key": "v2",
        "type": "unicode",
        "string_value": "v2",
        "default_percentage_allocation": 0,
    }
    assert feature.options == [VariantOption(456, "v2", "v2")]


def test_create_metric_body(mock, client):
    route = mock.post(f"{ENV_URL}experiment-metrics/").respond(201, json=METRICS[0])
    metric = client.create_metric(ENV, "task_pass_rate", "Share passed", "task_passed")
    assert body_of(route) == {
        "name": "task_pass_rate",
        "description": "Share passed",
        "aggregation": "occurrence",
        "direction": "up",
        "definition": {"version": 1, "event": "task_passed"},
    }
    assert metric.event == "task_passed"


def test_init_on_empty_project_creates_everything_with_exact_bodies(mock, client, cfg):
    mock.get(ENV_URL).respond(json=ENVIRONMENT)
    mock.get(f"{ENV_URL}warehouse-connections/").respond(json=[])
    mock.get(f"{API}projects/9/features/").respond(json={"results": [], "next": None})
    mock.get(f"{ENV_URL}experiment-metrics/").respond(json={"results": []})
    mock.post(f"{ENV_URL}warehouse-connections/").respond(201, json={"id": 1})
    feature_option = {**OPTION, "key": None}
    mock.post(f"{API}projects/9/features/").respond(
        201, json={**FEATURE, "multivariate_options": [feature_option]}
    )
    mock.patch(f"{API}projects/9/features/123/mv-options/456/").respond(json=OPTION)
    metrics = mock.post(f"{ENV_URL}experiment-metrics/")
    metrics.side_effect = [httpx.Response(201, json=m) for m in METRICS]
    created = {**EXPERIMENT, "status": "created"}
    experiments = mock.post(f"{ENV_URL}experiments/").respond(201, json=created)
    start = mock.post(f"{ENV_URL}experiments/77/start/").respond(json=EXPERIMENT)

    plan = plan_init(cfg, ENV, client, "20261129")
    kinds = [step.kind for step in plan.steps]
    assert kinds == [
        "warehouse",
        "feature",
        "variant_key",
        "metric",
        "metric",
        "experiment",
        "start",
    ]
    result = apply_init(plan, client)

    assert body_of(experiments) == {
        "feature": 123,
        "name": "skillbench-date-utils-20261129",
        "hypothesis": plan.steps[5].body["hypothesis"],
        "metrics": [
            {"metric": 11, "expected_direction": "increase"},
            {"metric": 12, "expected_direction": "not_decrease"},
        ],
        "experiment_rollout": {
            "enabled": True,
            "rollout_percentage": 100,
            "feature_state_value": {"type": "string", "value": "control"},
            "multivariate_feature_state_values": [
                {"multivariate_feature_option": 456, "percentage_allocation": 50}
            ],
        },
    }
    assert start.called and result.experiment.status == "running"
    assert result.feature.options[0].key == "v2"
    assert set(result.metrics) == {"task_pass_rate", "token_efficiency"}
    assert result.warnings == []


def test_plan_init_when_everything_exists_has_no_create_steps(mock, client, cfg):
    mock_existing_state(mock, [EXPERIMENT], [{"id": 1, "warehouse_type": "flagsmith"}])
    plan = plan_init(cfg, ENV, client, "20261129")
    assert plan.steps == []
    assert plan.experiment is not None and plan.experiment.id == 77
    assert "nothing to change; Flagsmith is already set up" in describe(plan)


def test_plan_init_reuses_created_experiment_and_only_starts_it(mock, client, cfg):
    mock_existing_state(mock, [{**EXPERIMENT, "status": "created"}], [{"id": 1}])
    plan = plan_init(cfg, ENV, client, "20261129")
    assert [step.kind for step in plan.steps] == ["start"]


def test_warehouse_not_available_on_plan_is_a_warning(mock, client, cfg):
    mock_existing_state(mock, [EXPERIMENT], [])
    mock.post(f"{ENV_URL}warehouse-connections/").respond(
        400, json={"detail": "Warehouse connections are not available on your plan."}
    )
    plan = plan_init(cfg, ENV, client, "20261129")
    assert [step.kind for step in plan.steps] == ["warehouse"]
    result = apply_init(plan, client)
    assert result.created == []
    assert "not available on your plan" in result.warnings[0]
    assert result.experiment.id == 77


def test_complete_experiment_body_for_promote(mock, client):
    route = mock.post(f"{ENV_URL}experiments/77/complete/").respond(
        json={
            **EXPERIMENT,
            "status": "completed",
            "rollout_decision": "variant",
            "rollout_variant": 456,
        }
    )
    mock.get(f"{ENV_URL}experiments/77/").respond(json=EXPERIMENT)
    info = client.get_experiment(ENV, 77)
    result = promote(client, ENV, info, "v2")
    assert body_of(route) == {"rollout_decision": "variant", "rollout_variant": 456}
    assert result.experiment.status == "completed" and result.variant_option_id == 456


def test_set_environment_default_patches_future_api(mock, client):
    route = mock.patch(f"{FUTURE}environments/{ENV}/features/123/").respond(json={"ok": True})
    mock.get(f"{ENV_URL}experiments/").respond(json={"results": [], "next": None})
    feature = FeatureInfo(123, "skill_variant", [VariantOption(456, "v2", "v2")])
    rollback(client, ENV, feature, "control")
    assert body_of(route) == {
        "environment_default": {
            "enabled": True,
            "value": {"type": "string", "value": "control"},
            "variants": [{"id": 456, "weight": 0}],
        }
    }


def test_rollback_refuses_while_experiment_running(mock, client):
    mock.get(f"{ENV_URL}experiments/").respond(json=[EXPERIMENT])
    feature = FeatureInfo(123, "skill_variant", [VariantOption(456, "v2", "v2")])
    with pytest.raises(FlagsmithAdminError, match="still running"):
        rollback(client, ENV, feature, "control")


def test_retries_on_503_then_succeeds(mock, client):
    route = mock.get(ENV_URL)
    route.side_effect = [httpx.Response(503), httpx.Response(200, json=ENVIRONMENT)]
    assert client.get_environment(ENV).id == 5
    assert route.call_count == 2


def test_post_is_not_retried_on_4xx(mock, client):
    route = mock.post(f"{ENV_URL}experiments/").respond(409, json={"detail": "active exists"})
    with pytest.raises(FlagsmithAdminError):
        client.create_experiment(ENV, {"name": "x"})
    assert route.call_count == 1


def test_error_on_400_carries_detail_and_hides_secrets(mock, client):
    mock.get(ENV_URL).respond(400, json={"detail": "Invalid environment"})
    with pytest.raises(FlagsmithAdminError) as caught:
        client.get_environment(ENV)
    error = caught.value
    assert error.status == 400 and error.detail == "Invalid environment"
    assert "400" in str(error) and "Invalid environment" in str(error)
    assert KEY not in str(error) and ENV not in str(error)


def test_fetch_snapshot_tolerates_throttled_refresh(mock, client):
    mock.post(f"{ENV_URL}experiments/77/results/refresh/").respond(
        429, json={"detail": "Request was throttled."}
    )
    payload = {
        "srm_p_value": None,
        "metrics": [
            {
                "metric_id": 11,
                "variants": {"control": {"n": 10, "sum": 5.0}, "v2": {"n": 12, "sum": 9.0}},
                "inference": {"v2": None},
            },
        ],
    }
    mock.get(f"{ENV_URL}experiments/77/results/").respond(
        json={
            "results": {
                "as_of": "t1",
                "is_final": False,
                "payload": payload,
                "last_error_at": None,
                "refresh_requested_at": "t0",
            }
        }
    )
    unnamed = [ExperimentMetricInfo(11, "", "increase"), ExperimentMetricInfo(12, "", None)]
    info = ExperimentInfo(77, "exp", "running", 123, unnamed, None, None, None, None)
    mock.get(f"{ENV_URL}experiment-metrics/").respond(json=METRICS)
    snapshot = fetch_snapshot(
        client, ENV, info, {"control": 10, "v2": 12}, DecisionRule(), "v2", True, "now"
    )
    assert snapshot.as_of == "t1"
    assert [(m.key, m.role) for m in snapshot.metrics] == [("task_pass_rate", "primary")]
    assert snapshot.verdict.status == "inconclusive"
    assert snapshot.local_srm.note is not None
    assert snapshot.exposures == {"control": 10, "v2": 12}


def test_wait_for_refresh_polls_until_as_of_changes(mock, client):
    route = mock.get(f"{ENV_URL}experiments/77/results/")
    route.side_effect = [
        httpx.Response(200, json={"results": {"as_of": "old"}}),
        httpx.Response(200, json={"results": {"as_of": "old"}}),
        httpx.Response(200, json={"results": {"as_of": "new", "is_final": False}}),
    ]
    sleeps: list[float] = []
    envelope = wait_for_refresh(client, ENV, 77, "old", timeout_s=30, poll_s=5, sleep=sleeps.append)
    assert envelope.as_of == "new" and sleeps == [5, 5]
