"""Flagsmith Admin REST API: feature, metrics, experiment, rollout (docs/flagsmith-api.md)."""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import urljoin

import httpx

from skillbench.assign import (
    EVENT_TASK_PASSED,
    EVENT_WITHIN_TOKEN_BUDGET,
    FLAG_SKILL_VARIANT,
    METRIC_TASK_PASS_RATE,
    METRIC_TOKEN_EFFICIENCY,
)
from skillbench.config import SkillBenchConfig

TIMEOUT_S = 20.0
MAX_RETRIES = 2
BACKOFF_BASE_S = 0.5
MAX_PAGES = 50
# a POST that reached the app may have been applied, so only retry gateway-level failures
POST_RETRY_STATUSES = frozenset({502, 503, 504})

STATUS_CREATED = "created"
STATUS_RUNNING = "running"
STATUS_PAUSED = "paused"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_CREATED, STATUS_RUNNING, STATUS_PAUSED)

DECISION_VARIANT = "variant"
DECISION_CONTROL = "control"

ROLLOUT_PERCENTAGE = 100
VARIANT_ALLOCATION = 50

# placeholders for ids that only exist once an earlier init step has run
FEATURE_ID = "$feature_id"
OPTION_ID = "$option_id"
EXPERIMENT_ID = "$experiment_id"

METRIC_SPECS = (
    (METRIC_TASK_PASS_RATE, EVENT_TASK_PASSED, "Share of runs whose checker passed"),
    (METRIC_TOKEN_EFFICIENCY, EVENT_WITHIN_TOKEN_BUDGET, "Share of runs under the token budget"),
)
EXPECTED_DIRECTIONS = {METRIC_TASK_PASS_RATE: "increase", METRIC_TOKEN_EFFICIENCY: "not_decrease"}

logger = logging.getLogger(__name__)


class FlagsmithAdminError(Exception):
    def __init__(self, message: str, status: int | None = None, detail: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class EnvironmentInfo:
    id: int
    name: str
    api_key: str
    project_id: int


@dataclass(frozen=True)
class VariantOption:
    id: int
    key: str | None
    value: str | None


@dataclass(frozen=True)
class FeatureInfo:
    id: int
    name: str
    options: list[VariantOption]


@dataclass(frozen=True)
class MetricInfo:
    id: int
    name: str
    event: str | None
    aggregation: str
    direction: str


@dataclass(frozen=True)
class ExperimentMetricInfo:
    metric_id: int
    metric_name: str
    expected_direction: str | None


@dataclass(frozen=True)
class ExperimentInfo:
    id: int
    name: str
    status: str
    feature_id: int | None
    metrics: list[ExperimentMetricInfo]
    started_at: str | None
    ended_at: str | None
    rollout_decision: str | None
    rollout_variant: int | None
    options: list[VariantOption] = field(default_factory=list)


@dataclass(frozen=True)
class ResultsEnvelope:
    as_of: str | None
    is_final: bool
    payload: dict[str, Any] | None
    last_error_at: str | None
    refresh_requested_at: str | None


# --- parsing ------------------------------------------------------------------------------------


def _id_of(value: Any) -> int | None:
    if isinstance(value, dict):
        return int(value["id"]) if value.get("id") is not None else None
    return int(value) if value is not None else None


def _items(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        return list(data.get("results") or [])
    return list(data) if isinstance(data, list) else []


def _option_from(raw: dict[str, Any]) -> VariantOption:
    value = raw.get("string_value")
    if value is None:
        value = raw.get("integer_value", raw.get("boolean_value"))
    return VariantOption(
        id=int(raw["id"]), key=raw.get("key"), value=None if value is None else str(value)
    )


def _feature_from(raw: dict[str, Any]) -> FeatureInfo:
    options = [_option_from(option) for option in raw.get("multivariate_options") or []]
    return FeatureInfo(id=int(raw["id"]), name=str(raw["name"]), options=options)


def _environment_from(raw: dict[str, Any]) -> EnvironmentInfo:
    return EnvironmentInfo(
        id=int(raw["id"]),
        name=str(raw.get("name", "")),
        api_key=str(raw.get("api_key", "")),
        project_id=int(_id_of(raw["project"]) or 0),
    )


def _metric_from(raw: dict[str, Any]) -> MetricInfo:
    definition = raw.get("definition") or {}
    return MetricInfo(
        id=int(raw["id"]),
        name=str(raw["name"]),
        event=definition.get("event"),
        aggregation=str(raw.get("aggregation", "")),
        direction=str(raw.get("direction", "")),
    )


def _experiment_metric_from(raw: dict[str, Any]) -> ExperimentMetricInfo:
    metric = raw.get("metric", raw.get("metric_id"))
    name = metric.get("name") if isinstance(metric, dict) else raw.get("metric_name")
    return ExperimentMetricInfo(
        metric_id=int(_id_of(metric) or 0),
        metric_name=str(name or ""),
        expected_direction=raw.get("expected_direction"),
    )


def _experiment_from(raw: dict[str, Any]) -> ExperimentInfo:
    feature = raw.get("feature")
    options = (feature.get("multivariate_options") or []) if isinstance(feature, dict) else []
    return ExperimentInfo(
        id=int(raw["id"]),
        name=str(raw.get("name", "")),
        status=str(raw.get("status", "")),
        feature_id=_id_of(feature),
        metrics=[_experiment_metric_from(metric) for metric in raw.get("metrics") or []],
        started_at=raw.get("started_at"),
        ended_at=raw.get("ended_at"),
        rollout_decision=raw.get("rollout_decision"),
        rollout_variant=_id_of(raw.get("rollout_variant")),
        options=[_option_from(option) for option in options],
    )


def _envelope_from(raw: dict[str, Any] | None) -> ResultsEnvelope:
    results = (raw or {}).get("results") or {}
    return ResultsEnvelope(
        as_of=results.get("as_of"),
        is_final=bool(results.get("is_final", False)),
        payload=results.get("payload"),
        last_error_at=results.get("last_error_at"),
        refresh_requested_at=results.get("refresh_requested_at"),
    )


# --- request bodies (shared by the client and the dry-run plan) ---------------------------------


def feature_body(name: str, control_value: str, variant_value: str) -> dict[str, Any]:
    option = {"type": "unicode", "string_value": variant_value, "default_percentage_allocation": 0}
    return {
        "name": name,
        "type": "MULTIVARIATE",
        "initial_value": control_value,
        "default_enabled": True,
        "multivariate_options": [option],
    }


def variant_key_body(feature_id: int | str, key: str, value: str) -> dict[str, Any]:
    return {
        "feature": feature_id,
        "key": key,
        "type": "unicode",
        "string_value": value,
        "default_percentage_allocation": 0,
    }


def metric_body(
    name: str, description: str, event: str, aggregation: str = "occurrence", direction: str = "up"
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "aggregation": aggregation,
        "direction": direction,
        "definition": {"version": 1, "event": event},
    }


def completion_body(decision: str, variant_option_id: int | None) -> dict[str, Any]:
    body: dict[str, Any] = {"rollout_decision": decision}
    if decision == DECISION_VARIANT:
        body["rollout_variant"] = variant_option_id
    return body


def environment_default_body(
    enabled: bool, value: str, variants: list[tuple[int, float]]
) -> dict[str, Any]:
    return {
        "environment_default": {
            "enabled": enabled,
            "value": {"type": "string", "value": value},
            "variants": [{"id": option_id, "weight": weight} for option_id, weight in variants],
        }
    }


# --- HTTP ---------------------------------------------------------------------------------------


def _redact(url: str) -> str:
    # environment keys sit in admin paths; keep them out of errors and logs
    return re.sub(r"environments/[^/?]+", "environments/<env>", url)


def _detail(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(data, dict) and "detail" in data:
        return str(data["detail"])
    return json.dumps(data)[:300]


def _is_retryable(method: str, status: int | None, exc: Exception | None) -> bool:
    if exc is not None:
        return method != "POST" or isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout)
    if status is None or status < 500:
        return False
    return method != "POST" or status in POST_RETRY_STATUSES


def _decode(method: str, url: str, response: httpx.Response) -> Any:
    if response.status_code >= 400:
        detail = _detail(response)
        message = f"Flagsmith {method} {_redact(url)} failed: {response.status_code} {detail}"
        raise FlagsmithAdminError(message, status=response.status_code, detail=detail)
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        logger.debug("non-JSON %s response from %s", response.status_code, _redact(url))
        return None


class AdminClient:
    """Flagsmith Admin API with an organisation API key."""

    def __init__(
        self,
        api_key: str,
        api_url: str,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._headers = {"Authorization": f"Api-Key {api_key}", "Accept": "application/json"}
        self._api_url = api_url if api_url.endswith("/") else api_url + "/"
        self._future_url = urljoin(self._api_url, "../__future__/")
        self._http = http or httpx.Client(timeout=TIMEOUT_S)
        self._sleep = sleep

    def _url(self, path: str) -> str:
        return self._api_url + path

    def _request(
        self, method: str, url: str, body: dict[str, Any] | None = None, params: Any = None
    ) -> Any:
        attempt = 0
        while True:
            logger.debug("%s %s (attempt %d)", method, _redact(url), attempt + 1)
            try:
                response = self._http.request(
                    method, url, json=body, params=params, headers=self._headers, timeout=TIMEOUT_S
                )
            except httpx.TransportError as exc:
                if attempt >= MAX_RETRIES or not _is_retryable(method, None, exc):
                    message = f"Flagsmith {method} {_redact(url)} failed: {type(exc).__name__}"
                    raise FlagsmithAdminError(message) from exc
            else:
                if attempt >= MAX_RETRIES or not _is_retryable(method, response.status_code, None):
                    return _decode(method, url, response)
            self._sleep(BACKOFF_BASE_S * 2**attempt)
            attempt += 1

    def _list(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        url: str | None = self._url(path)
        for _ in range(MAX_PAGES):
            if url is None:
                break
            data = self._request("GET", url, params=params)
            items.extend(_items(data))
            url = data.get("next") if isinstance(data, dict) else None
            params = None
        return items

    def _experiment_path(self, env_key: str, experiment_id: int, action: str = "") -> str:
        return f"environments/{env_key}/experiments/{experiment_id}/{action}"

    def _experiment_or_fetch(self, data: Any, env_key: str, experiment_id: int) -> ExperimentInfo:
        if isinstance(data, dict) and "id" in data:
            return _experiment_from(data)
        return self.get_experiment(env_key, experiment_id)

    def get_environment(self, env_key: str) -> EnvironmentInfo:
        return _environment_from(self._request("GET", self._url(f"environments/{env_key}/")))

    def find_feature(self, project_id: int, name: str) -> FeatureInfo | None:
        rows = self._list(f"projects/{project_id}/features/", {"search": name})
        matches = [_feature_from(row) for row in rows if row.get("name") == name]
        return matches[0] if matches else None

    def create_multivariate_feature(
        self, project_id: int, name: str, control_value: str, variant_value: str
    ) -> FeatureInfo:
        body = feature_body(name, control_value, variant_value)
        data = self._request("POST", self._url(f"projects/{project_id}/features/"), body)
        return _feature_from(data)

    def set_variant_key(
        self, project_id: int, feature_id: int, option_id: int, key: str, value: str
    ) -> VariantOption:
        path = f"projects/{project_id}/features/{feature_id}/mv-options/{option_id}/"
        data = self._request("PATCH", self._url(path), variant_key_body(feature_id, key, value))
        return _option_from(data)

    def list_warehouse_connections(self, env_key: str) -> list[dict[str, Any]]:
        return self._list(f"environments/{env_key}/warehouse-connections/")

    def create_flagsmith_warehouse(self, env_key: str) -> dict[str, Any]:
        url = self._url(f"environments/{env_key}/warehouse-connections/")
        return self._request("POST", url, {"warehouse_type": "flagsmith"}) or {}

    def list_metrics(self, env_key: str) -> list[MetricInfo]:
        return [
            _metric_from(row) for row in self._list(f"environments/{env_key}/experiment-metrics/")
        ]

    def create_metric(
        self,
        env_key: str,
        name: str,
        description: str,
        event: str,
        aggregation: str = "occurrence",
        direction: str = "up",
    ) -> MetricInfo:
        body = metric_body(name, description, event, aggregation, direction)
        url = self._url(f"environments/{env_key}/experiment-metrics/")
        return _metric_from(self._request("POST", url, body))

    def list_experiments(
        self, env_key: str, statuses: Iterable[str] | None = None
    ) -> list[ExperimentInfo]:
        # filtered here: the list endpoint's query filters are not in the documented surface
        wanted = set(statuses) if statuses is not None else None
        rows = self._list(f"environments/{env_key}/experiments/")
        experiments = [_experiment_from(row) for row in rows]
        return [e for e in experiments if wanted is None or e.status in wanted]

    def get_experiment(self, env_key: str, experiment_id: int) -> ExperimentInfo:
        data = self._request("GET", self._url(self._experiment_path(env_key, experiment_id)))
        return _experiment_from(data)

    def create_experiment(self, env_key: str, body: dict[str, Any]) -> ExperimentInfo:
        url = self._url(f"environments/{env_key}/experiments/")
        return _experiment_from(self._request("POST", url, body))

    def start_experiment(self, env_key: str, experiment_id: int) -> ExperimentInfo:
        url = self._url(self._experiment_path(env_key, experiment_id, "start/"))
        return self._experiment_or_fetch(self._request("POST", url), env_key, experiment_id)

    def pause_experiment(self, env_key: str, experiment_id: int) -> ExperimentInfo:
        url = self._url(self._experiment_path(env_key, experiment_id, "pause/"))
        return self._experiment_or_fetch(self._request("POST", url), env_key, experiment_id)

    def complete_experiment(
        self, env_key: str, experiment_id: int, decision: str, variant_option_id: int | None
    ) -> ExperimentInfo:
        url = self._url(self._experiment_path(env_key, experiment_id, "complete/"))
        data = self._request("POST", url, completion_body(decision, variant_option_id))
        return self._experiment_or_fetch(data, env_key, experiment_id)

    def refresh_results(self, env_key: str, experiment_id: int) -> None:
        url = self._url(self._experiment_path(env_key, experiment_id, "results/refresh/"))
        self._request("POST", url)

    def get_results(self, env_key: str, experiment_id: int) -> ResultsEnvelope:
        url = self._url(self._experiment_path(env_key, experiment_id, "results/"))
        return _envelope_from(self._request("GET", url))

    def refresh_exposures(self, env_key: str, experiment_id: int) -> None:
        url = self._url(self._experiment_path(env_key, experiment_id, "exposures/refresh/"))
        self._request("POST", url)

    def get_exposures(self, env_key: str, experiment_id: int) -> dict[str, Any] | None:
        url = self._url(self._experiment_path(env_key, experiment_id, "exposures/"))
        data = self._request("GET", url)
        return data.get("exposures") if isinstance(data, dict) else None

    def get_flag(self, env_key: str, feature_id: int) -> dict[str, Any]:
        url = f"{self._future_url}environments/{env_key}/features/{feature_id}/"
        return self._request("GET", url) or {}

    def set_environment_default(
        self,
        env_key: str,
        feature_id: int,
        enabled: bool,
        value: str,
        variants: list[tuple[int, float]],
    ) -> dict[str, Any]:
        url = f"{self._future_url}environments/{env_key}/features/{feature_id}/"
        body = environment_default_body(enabled, value, variants)
        return self._request("PATCH", url, body) or {}


# --- init planning ------------------------------------------------------------------------------


@dataclass(frozen=True)
class PlannedStep:
    kind: str
    description: str
    body: dict[str, Any]


@dataclass(frozen=True)
class InitPlan:
    env_key: str
    environment: EnvironmentInfo
    experiment_name: str
    control: str
    variant: str
    feature: FeatureInfo | None
    option_id: int | None
    metrics: dict[str, MetricInfo]
    experiment: ExperimentInfo | None
    steps: list[PlannedStep]
    notes: list[str]


@dataclass(frozen=True)
class InitResult:
    experiment: ExperimentInfo
    feature: FeatureInfo
    environment: EnvironmentInfo
    metrics: dict[str, MetricInfo]
    created: list[str]
    warnings: list[str] = field(default_factory=list)


def _metric_ref(name: str) -> str:
    return f"$metric:{name}"


def _resolve(value: Any, ids: dict[str, int]) -> Any:
    if isinstance(value, str):
        return ids.get(value, value)
    if isinstance(value, dict):
        return {key: _resolve(item, ids) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, ids) for item in value]
    return value


def _variant_option(feature: FeatureInfo, variant: str) -> VariantOption:
    for option in feature.options:
        if variant in (option.key, option.value):
            return option
    raise FlagsmithAdminError(
        f"feature {feature.name} has no option with value '{variant}'; add it in Flagsmith"
    )


def _active_for(client: AdminClient, env_key: str, feature_id: int) -> ExperimentInfo | None:
    experiments = client.list_experiments(env_key, ACTIVE_STATUSES)
    mine = sorted((e for e in experiments if e.feature_id == feature_id), key=lambda e: -e.id)
    return mine[0] if mine else None


def _warehouse_steps(client: AdminClient, env_key: str, notes: list[str]) -> list[PlannedStep]:
    try:
        connections = client.list_warehouse_connections(env_key)
    except FlagsmithAdminError as exc:
        notes.append(f"skipping warehouse connection: listing failed ({exc.status} {exc.detail})")
        return []
    if connections:
        return []
    body = {"warehouse_type": "flagsmith"}
    return [PlannedStep("warehouse", "create Flagsmith-managed warehouse connection", body)]


def _feature_steps(
    cfg: SkillBenchConfig, feature: FeatureInfo | None, option: VariantOption | None
) -> list[PlannedStep]:
    if feature is None:
        create = feature_body(FLAG_SKILL_VARIANT, cfg.control, cfg.variant)
        summary = (
            f"create multivariate feature {FLAG_SKILL_VARIANT} ({cfg.control} / {cfg.variant})"
        )
        key = variant_key_body(FEATURE_ID, cfg.variant, cfg.variant)
        return [
            PlannedStep("feature", summary, create),
            PlannedStep("variant_key", f"set variant key '{cfg.variant}' on its option", key),
        ]
    if option is None or option.key == cfg.variant:
        return []
    body = variant_key_body(feature.id, cfg.variant, option.value or cfg.variant)
    return [
        PlannedStep("variant_key", f"set variant key '{cfg.variant}' on option {option.id}", body)
    ]


def _metric_steps(existing: dict[str, MetricInfo], notes: list[str]) -> list[PlannedStep]:
    steps = []
    for name, event, description in METRIC_SPECS:
        metric = existing.get(name)
        if metric is None:
            summary = f"create metric {name} (occurrence of {event}, up)"
            steps.append(PlannedStep("metric", summary, metric_body(name, description, event)))
        elif metric.event != event:
            notes.append(f"metric {name} counts event '{metric.event}', expected '{event}'")
    return steps


def experiment_body(cfg: SkillBenchConfig, name: str) -> dict[str, Any]:
    metrics = [
        {"metric": _metric_ref(key), "expected_direction": direction}
        for key, direction in EXPECTED_DIRECTIONS.items()
    ]
    rollout = {
        "enabled": True,
        "rollout_percentage": ROLLOUT_PERCENTAGE,
        "feature_state_value": {"type": "string", "value": cfg.control},
        "multivariate_feature_state_values": [
            {"multivariate_feature_option": OPTION_ID, "percentage_allocation": VARIANT_ALLOCATION}
        ],
    }
    return {
        "feature": FEATURE_ID,
        "name": name,
        "hypothesis": cfg.hypothesis_text(),
        "metrics": metrics,
        "experiment_rollout": rollout,
    }


def _experiment_steps(
    cfg: SkillBenchConfig, name: str, experiment: ExperimentInfo | None
) -> list[PlannedStep]:
    if experiment is None:
        summary = f"create experiment {name}: 100% enrolled, {cfg.variant} at {VARIANT_ALLOCATION}%"
        return [
            PlannedStep("experiment", summary, experiment_body(cfg, name)),
            PlannedStep("start", f"start experiment {name}", {}),
        ]
    if experiment.status == STATUS_RUNNING:
        return []
    summary = f"start existing experiment {experiment.name} (now {experiment.status})"
    return [PlannedStep("start", summary, {})]


def _known_ids(
    feature: FeatureInfo | None,
    option_id: int | None,
    metrics: dict[str, MetricInfo],
    experiment: ExperimentInfo | None,
) -> dict[str, int]:
    ids = {_metric_ref(name): metric.id for name, metric in metrics.items()}
    if feature is not None:
        ids[FEATURE_ID] = feature.id
    if option_id is not None:
        ids[OPTION_ID] = option_id
    if experiment is not None:
        ids[EXPERIMENT_ID] = experiment.id
    return ids


def plan_init(cfg: SkillBenchConfig, env_key: str, client: AdminClient, today: str) -> InitPlan:
    """Read Flagsmith state and list only the changes init still has to make."""
    environment = client.get_environment(env_key)
    notes: list[str] = []
    steps = _warehouse_steps(client, env_key, notes)
    feature = client.find_feature(environment.project_id, FLAG_SKILL_VARIANT)
    option = _variant_option(feature, cfg.variant) if feature else None
    steps += _feature_steps(cfg, feature, option)
    wanted = {name for name, _, _ in METRIC_SPECS}
    metrics = {m.name: m for m in client.list_metrics(env_key) if m.name in wanted}
    steps += _metric_steps(metrics, notes)
    experiment = _active_for(client, env_key, feature.id) if feature else None
    name = experiment.name if experiment else cfg.experiment_name(today)
    steps += _experiment_steps(cfg, name, experiment)
    option_id = option.id if option else None
    ids = _known_ids(feature, option_id, metrics, experiment)
    resolved = [replace(step, body=_resolve(step.body, ids)) for step in steps]
    return InitPlan(
        env_key,
        environment,
        name,
        cfg.control,
        cfg.variant,
        feature,
        option_id,
        metrics,
        experiment,
        resolved,
        notes,
    )


def describe(plan: InitPlan) -> list[str]:
    """Human lines for dry-run output: what is reused, what will be created, with exact bodies."""
    lines = [f"environment {plan.environment.name} (project {plan.environment.project_id})"]
    if plan.feature:
        lines.append(f"reuse feature {plan.feature.name} (id {plan.feature.id})")
    lines += [f"reuse metric {name} (id {m.id})" for name, m in sorted(plan.metrics.items())]
    if plan.experiment:
        exp = plan.experiment
        lines.append(f"reuse experiment {exp.name} (id {exp.id}, {exp.status})")
    if not plan.steps:
        lines.append("nothing to change; Flagsmith is already set up")
    for step in plan.steps:
        lines.append(f"{step.kind}: {step.description}")
        if step.body:
            lines.append(f"  body: {json.dumps(step.body, sort_keys=True)}")
    lines += [f"note: {note}" for note in plan.notes]
    return lines


# --- init execution -----------------------------------------------------------------------------


@dataclass
class _ApplyState:
    ids: dict[str, int]
    feature: FeatureInfo | None
    metrics: dict[str, MetricInfo]
    experiment: ExperimentInfo | None
    created: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _apply_warehouse(
    client: AdminClient, plan: InitPlan, step: PlannedStep, state: _ApplyState
) -> None:
    try:
        client.create_flagsmith_warehouse(plan.env_key)
    except FlagsmithAdminError as exc:
        if exc.status == 409:
            return
        if exc.status != 400:
            raise
        # e.g. "not available on your plan": results still compute from the managed store
        state.warnings.append(f"warehouse connection not created: {exc.detail}")
        return
    state.created.append("warehouse connection")


def _apply_feature(
    client: AdminClient, plan: InitPlan, step: PlannedStep, state: _ApplyState
) -> None:
    project_id = plan.environment.project_id
    feature = client.create_multivariate_feature(
        project_id, FLAG_SKILL_VARIANT, plan.control, plan.variant
    )
    state.feature = feature
    state.ids[FEATURE_ID] = feature.id
    state.ids[OPTION_ID] = _variant_option(feature, plan.variant).id
    state.created.append(f"feature {feature.name}")


def _apply_variant_key(
    client: AdminClient, plan: InitPlan, step: PlannedStep, state: _ApplyState
) -> None:
    project_id = plan.environment.project_id
    option = client.set_variant_key(
        project_id,
        state.ids[FEATURE_ID],
        state.ids[OPTION_ID],
        step.body["key"],
        step.body["string_value"],
    )
    if state.feature is not None:
        others = [o for o in state.feature.options if o.id != option.id]
        state.feature = replace(state.feature, options=[*others, option])
    state.created.append(f"variant key {option.key}")


def _apply_metric(
    client: AdminClient, plan: InitPlan, step: PlannedStep, state: _ApplyState
) -> None:
    body = step.body
    metric = client.create_metric(
        plan.env_key,
        body["name"],
        body["description"],
        body["definition"]["event"],
        body["aggregation"],
        body["direction"],
    )
    state.metrics[metric.name] = metric
    state.ids[_metric_ref(metric.name)] = metric.id
    state.created.append(f"metric {metric.name}")


def _apply_experiment(
    client: AdminClient, plan: InitPlan, step: PlannedStep, state: _ApplyState
) -> None:
    experiment = client.create_experiment(plan.env_key, _resolve(step.body, state.ids))
    state.experiment = experiment
    state.ids[EXPERIMENT_ID] = experiment.id
    state.created.append(f"experiment {experiment.name}")


def _apply_start(
    client: AdminClient, plan: InitPlan, step: PlannedStep, state: _ApplyState
) -> None:
    state.experiment = client.start_experiment(plan.env_key, state.ids[EXPERIMENT_ID])
    state.created.append(f"started experiment {state.experiment.name}")


STEP_HANDLERS: dict[str, Callable[[AdminClient, InitPlan, PlannedStep, _ApplyState], None]] = {
    "warehouse": _apply_warehouse,
    "feature": _apply_feature,
    "variant_key": _apply_variant_key,
    "metric": _apply_metric,
    "experiment": _apply_experiment,
    "start": _apply_start,
}


def apply_init(plan: InitPlan, client: AdminClient) -> InitResult:
    """Run the planned steps in order; the plan is the exact change shown in dry-run."""
    ids = _known_ids(plan.feature, plan.option_id, plan.metrics, plan.experiment)
    state = _ApplyState(ids, plan.feature, dict(plan.metrics), plan.experiment)
    for step in plan.steps:
        STEP_HANDLERS[step.kind](client, plan, step, state)
    if state.feature is None or state.experiment is None:
        raise FlagsmithAdminError("init finished without a feature and experiment")
    return InitResult(
        experiment=state.experiment,
        feature=state.feature,
        environment=plan.environment,
        metrics=state.metrics,
        created=state.created,
        warnings=state.warnings,
    )


# --- promote / rollback -------------------------------------------------------------------------


@dataclass(frozen=True)
class PromotionResult:
    experiment: ExperimentInfo
    decision: str
    variant_option_id: int | None
    body: dict[str, Any]


def find_active_experiment(
    cfg: SkillBenchConfig, env_key: str, client: AdminClient
) -> ExperimentInfo | None:
    """Newest created/running/paused experiment on skill_variant, preferring this skill's name."""
    environment = client.get_environment(env_key)
    feature = client.find_feature(environment.project_id, FLAG_SKILL_VARIANT)
    if feature is None:
        return None
    prefix = f"skillbench-{cfg.skill}-"
    experiments = client.list_experiments(env_key, ACTIVE_STATUSES)
    mine = [e for e in experiments if e.feature_id == feature.id]
    mine.sort(key=lambda e: (e.name.startswith(prefix), e.id), reverse=True)
    return mine[0] if mine else None


def option_for_key(feature: FeatureInfo, key: str) -> VariantOption:
    for option in feature.options:
        if option.key == key:
            return option
    raise FlagsmithAdminError(f"feature {feature.name} has no option keyed '{key}'; run init")


def find_skill_feature(cfg: SkillBenchConfig, env_key: str, client: AdminClient) -> FeatureInfo:
    """The skill_variant feature in the environment's project; fails if init has not run."""
    environment = client.get_environment(env_key)
    feature = client.find_feature(environment.project_id, FLAG_SKILL_VARIANT)
    if feature is None:
        raise FlagsmithAdminError(
            f"feature {FLAG_SKILL_VARIANT} not found in {environment.name}; run skillbench init"
        )
    return feature


def variant_option_for(
    client: AdminClient, env_key: str, experiment: ExperimentInfo, variant_key: str
) -> VariantOption:
    options = experiment.options or client.get_experiment(env_key, experiment.id).options
    for option in options:
        if option.key == variant_key:
            return option
    raise FlagsmithAdminError(f"experiment {experiment.name} has no option keyed '{variant_key}'")


def _complete(
    client: AdminClient, env_key: str, experiment: ExperimentInfo, option_id: int | None
) -> PromotionResult:
    if experiment.status == STATUS_COMPLETED:
        raise FlagsmithAdminError(f"experiment {experiment.name} is already completed")
    decision = DECISION_CONTROL if option_id is None else DECISION_VARIANT
    updated = client.complete_experiment(env_key, experiment.id, decision, option_id)
    return PromotionResult(updated, decision, option_id, completion_body(decision, option_id))


def promote(
    client: AdminClient, env_key: str, experiment: ExperimentInfo, variant_key: str
) -> PromotionResult:
    """Complete the experiment with the variant as winner; Flagsmith sets it to weight 100."""
    option = variant_option_for(client, env_key, experiment, variant_key)
    return _complete(client, env_key, experiment, option.id)


def keep_control(client: AdminClient, env_key: str, experiment: ExperimentInfo) -> PromotionResult:
    return _complete(client, env_key, experiment, None)


def rollback_variants(feature: FeatureInfo) -> list[tuple[int, float]]:
    return [(option.id, 0.0) for option in feature.options]


def rollback(
    client: AdminClient, env_key: str, feature: FeatureInfo, control_value: str
) -> dict[str, Any]:
    """Serve control to everyone by zeroing every variant weight on the environment default."""
    running = [
        e for e in client.list_experiments(env_key, (STATUS_RUNNING,)) if e.feature_id == feature.id
    ]
    if running:
        raise FlagsmithAdminError(
            f"experiment {running[0].name} is still running; complete it (promote or keep "
            "control) before rollback, since its rollout overrides the environment default"
        )
    variants = rollback_variants(feature)
    if not variants:
        raise FlagsmithAdminError(f"feature {feature.name} lists no variants; nothing to reset")
    return client.set_environment_default(env_key, feature.id, True, control_value, variants)
