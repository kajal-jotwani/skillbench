"""Read Flagsmith's experiment results, cross-check the split locally, apply the decision rule.

Flagsmith's inference is the source of truth: nothing here recomputes lift or chance to win.
"""

from __future__ import annotations

import json
import logging
import math
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from skillbench.assign import METRIC_TASK_PASS_RATE, VARIANT_CONTROL
from skillbench.config import DecisionRule
from skillbench.flagsmith_admin import (
    VARIANT_ALLOCATION,
    AdminClient,
    ExperimentInfo,
    FlagsmithAdminError,
    ResultsEnvelope,
)

ROLE_PRIMARY = "primary"
ROLE_GUARDRAIL = "guardrail"

STATUS_SHIP = "ship"
STATUS_INCONCLUSIVE = "inconclusive"
STATUS_KEEP_CONTROL = "keep_control"

# Flagsmith labels a variant losing below this chance to win
LOSING_CHANCE_TO_WIN = 0.05
SRM_THRESHOLD = 0.001
SRM_MIN_IDENTITIES = 100

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Inference:
    lift: float | None
    ci_low: float | None
    ci_high: float | None
    chance_to_win: float


@dataclass(frozen=True)
class MetricReading:
    key: str
    role: str
    control_n: int
    control_rate: float | None
    variant_n: int
    variant_rate: float | None
    inference: Inference | None


@dataclass(frozen=True)
class Verdict:
    ship: bool
    status: str
    reasons: list[str]


@dataclass(frozen=True)
class SrmResult:
    p_value: float | None
    passed: bool
    counts: dict[str, int]
    expected_shares: dict[str, float]
    note: str | None = None


@dataclass(frozen=True)
class ResultsSnapshot:
    experiment_id: int
    experiment_name: str
    status: str
    as_of: str | None
    is_final: bool
    fetched_at: str
    flagsmith_srm_p_value: float | None
    local_srm: SrmResult
    metrics: list[MetricReading]
    verdict: Verdict
    exposures: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        """The JSON shape the dashboard reads."""
        return {
            "experiment_id": self.experiment_id,
            "experiment_name": self.experiment_name,
            "status": self.status,
            "as_of": self.as_of,
            "is_final": self.is_final,
            "fetched_at": self.fetched_at,
            "flagsmith_srm_p_value": self.flagsmith_srm_p_value,
            "local_srm": asdict(self.local_srm),
            "exposures": dict(self.exposures),
            "metrics": [_reading_dict(reading) for reading in self.metrics],
            "verdict": asdict(self.verdict),
        }


def _reading_dict(reading: MetricReading) -> dict[str, Any]:
    return {
        "key": reading.key,
        "role": reading.role,
        "control": {"n": reading.control_n, "rate": reading.control_rate},
        "variant": {"n": reading.variant_n, "rate": reading.variant_rate},
        "inference": asdict(reading.inference) if reading.inference else None,
    }


# --- payload interpretation ---------------------------------------------------------------------


def _arm(variants: dict[str, Any], name: str) -> tuple[int, float | None]:
    arm = variants.get(name) or {}
    n = int(arm.get("n") or 0)
    # occurrence metrics: sum counts identities that converted, so sum / n is the rate
    return n, (float(arm.get("sum") or 0.0) / n if n else None)


def _inference_from(raw: Any) -> Inference | None:
    if not isinstance(raw, dict) or raw.get("chance_to_win") is None:
        return None
    return Inference(
        lift=raw.get("lift"),
        ci_low=raw.get("ci_low"),
        ci_high=raw.get("ci_high"),
        chance_to_win=float(raw["chance_to_win"]),
    )


def metric_readings(
    payload: dict[str, Any] | None,
    experiment: ExperimentInfo,
    variant: str,
    control: str = VARIANT_CONTROL,
) -> list[MetricReading]:
    """Flagsmith's per-metric numbers, keyed by metric name; task_pass_rate is the primary."""
    names = {metric.metric_id: metric.metric_name for metric in experiment.metrics}
    readings = []
    for raw in (payload or {}).get("metrics") or []:
        key = names.get(raw.get("metric_id")) or f"metric-{raw.get('metric_id')}"
        variants = raw.get("variants") or {}
        control_n, control_rate = _arm(variants, control)
        variant_n, variant_rate = _arm(variants, variant)
        inference = _inference_from((raw.get("inference") or {}).get(variant))
        role = ROLE_PRIMARY if key == METRIC_TASK_PASS_RATE else ROLE_GUARDRAIL
        readings.append(
            MetricReading(key, role, control_n, control_rate, variant_n, variant_rate, inference)
        )
    return readings


def _first_inference(readings: list[MetricReading], role: str) -> Inference | None:
    return next((r.inference for r in readings if r.role == role), None)


def exposures_from(payload: dict[str, Any] | None) -> dict[str, int]:
    """New identities per variant from the exposure timeseries, else the metrics' arm sizes."""
    payload = payload or {}
    points = (payload.get("exposures_timeseries") or {}).get("points") or []
    totals: dict[str, int] = {}
    for point in points:
        for variant, count in (point.get("new_identities") or {}).items():
            totals[variant] = totals.get(variant, 0) + int(count)
    if totals:
        return totals
    metrics = payload.get("metrics") or []
    variants = (metrics[0].get("variants") or {}) if metrics else {}
    return {name: int(arm.get("n") or 0) for name, arm in variants.items()}


# --- decision rule ------------------------------------------------------------------------------


def _percent(chance: float) -> str:
    return f"{chance * 100:.1f}%"


def apply_decision_rule(
    primary: Inference | None, guardrail: Inference | None, rule: DecisionRule
) -> Verdict:
    """Ship only on a confident primary win with a guardrail Flagsmith does not call losing."""
    if primary is None:
        reason = "collecting data: Flagsmith has no inference for the primary metric yet"
        return Verdict(False, STATUS_INCONCLUSIVE, [reason])
    primary_text = f"Flagsmith chance to win on primary: {_percent(primary.chance_to_win)}"
    if primary.chance_to_win <= LOSING_CHANCE_TO_WIN:
        return Verdict(False, STATUS_KEEP_CONTROL, [primary_text, "variant is losing"])
    if primary.chance_to_win < rule.min_chance_to_win:
        below = f"below the {_percent(rule.min_chance_to_win)} threshold"
        return Verdict(False, STATUS_INCONCLUSIVE, [primary_text, below])
    if guardrail is None:
        unknown = "guardrail has no Flagsmith inference yet, so 'not worse' is unknown"
        return Verdict(False, STATUS_INCONCLUSIVE, [primary_text, unknown])
    guardrail_text = f"Flagsmith chance to win on guardrail: {_percent(guardrail.chance_to_win)}"
    if guardrail.chance_to_win < rule.guardrail_min_chance_to_win:
        worse = f"guardrail is worse (below {_percent(rule.guardrail_min_chance_to_win)})"
        return Verdict(False, STATUS_KEEP_CONTROL, [primary_text, guardrail_text, worse])
    return Verdict(True, STATUS_SHIP, [primary_text, guardrail_text, "guardrail not worse"])


def guard_sample_ratio(
    verdict: Verdict, local_srm: SrmResult, flagsmith_p_value: float | None
) -> Verdict:
    """A broken split makes every other number suspect, so it blocks shipping."""
    problems = []
    if not local_srm.passed:
        problems.append(f"local sample ratio mismatch (p={local_srm.p_value:.4f})")
    if flagsmith_p_value is not None and flagsmith_p_value < SRM_THRESHOLD:
        problems.append(f"Flagsmith sample ratio mismatch (p={flagsmith_p_value:.4f})")
    if not problems:
        return verdict
    return Verdict(False, STATUS_INCONCLUSIVE, [*verdict.reasons, *problems, "do not act on this"])


# --- sample ratio mismatch ----------------------------------------------------------------------


def _upper_gamma_regularized(a: float, y: float) -> float:
    """Q(a, y) for integer or half-integer a, by Q(a+1,y) = Q(a,y) + y^a e^-y / Gamma(a+1)."""
    if y <= 0:
        return 1.0
    step = 0.5 if (2 * a) % 2 == 1 else 1.0
    q = math.erfc(math.sqrt(y)) if step == 0.5 else math.exp(-y)
    current = step
    while current < a:
        q += math.exp(current * math.log(y) - y - math.lgamma(current + 1))
        current += 1
    return min(q, 1.0)


def chi_squared_survival(statistic: float, dof: int) -> float:
    return _upper_gamma_regularized(dof / 2, statistic / 2)


def srm_check(
    counts: dict[str, int], expected_shares: dict[str, float], threshold: float = SRM_THRESHOLD
) -> SrmResult:
    """Chi-square goodness of fit of observed identities against the configured split."""
    observed = {variant: int(counts.get(variant, 0)) for variant in expected_shares}
    total = sum(observed.values())
    if total < SRM_MIN_IDENTITIES or len(expected_shares) < 2:
        note = f"{total} identities; at least {SRM_MIN_IDENTITIES} needed to judge the split"
        return SrmResult(None, True, observed, dict(expected_shares), note)
    share_total = sum(expected_shares.values())
    statistic = 0.0
    for variant, share in expected_shares.items():
        expected = total * share / share_total
        statistic += (observed[variant] - expected) ** 2 / expected
    p_value = chi_squared_survival(statistic, len(expected_shares) - 1)
    return SrmResult(p_value, p_value >= threshold, observed, dict(expected_shares))


def expected_shares_for(variant: str, control: str = VARIANT_CONTROL) -> dict[str, float]:
    variant_share = VARIANT_ALLOCATION / 100
    return {control: 1 - variant_share, variant: variant_share}


# --- fetching -----------------------------------------------------------------------------------


def _is_refresh_throttled(exc: FlagsmithAdminError) -> bool:
    return exc.status == 429 or (exc.status == 400 and "recent" in exc.detail.lower())


def request_refresh(client: AdminClient, env_key: str, experiment_id: int) -> bool:
    """Ask Flagsmith to recompute results; False when a recent refresh makes it a no-op."""
    try:
        client.refresh_results(env_key, experiment_id)
    except FlagsmithAdminError as exc:
        if not _is_refresh_throttled(exc):
            raise
        logger.info("results refresh not queued: %s", exc.detail or exc.status)
        return False
    return True


def wait_for_refresh(
    client: AdminClient,
    env_key: str,
    experiment_id: int,
    previous_as_of: str | None,
    timeout_s: float = 90,
    poll_s: float = 5,
    sleep: Callable[[float], None] = time.sleep,
) -> ResultsEnvelope:
    """Poll results until as_of moves past previous_as_of; the last envelope on timeout."""
    attempts = max(1, math.ceil(timeout_s / poll_s))
    envelope = client.get_results(env_key, experiment_id)
    for _ in range(attempts):
        if envelope.as_of is not None and envelope.as_of != previous_as_of:
            return envelope
        sleep(poll_s)
        envelope = client.get_results(env_key, experiment_id)
    return envelope


def _with_metric_names(
    client: AdminClient, env_key: str, experiment: ExperimentInfo
) -> ExperimentInfo:
    if all(metric.metric_name for metric in experiment.metrics):
        return experiment
    names = {metric.id: metric.name for metric in client.list_metrics(env_key)}
    named = [replace(m, metric_name=names.get(m.metric_id, "")) for m in experiment.metrics]
    return replace(experiment, metrics=named)


def fetch_snapshot(
    client: AdminClient,
    env_key: str,
    experiment: ExperimentInfo,
    store_counts: dict[str, int],
    rule: DecisionRule,
    variant: str,
    refresh: bool,
    fetched_at: str,
) -> ResultsSnapshot:
    """Flagsmith's results for the experiment plus the local split check and verdict."""
    envelope = client.get_results(env_key, experiment.id)
    if refresh and request_refresh(client, env_key, experiment.id):
        # the refresh is queued (202) and computed in the background; read it once as_of moves
        envelope = wait_for_refresh(client, env_key, experiment.id, envelope.as_of)
    experiment = _with_metric_names(client, env_key, experiment)
    payload = envelope.payload or {}
    readings = metric_readings(payload, experiment, variant)
    primary = _first_inference(readings, ROLE_PRIMARY)
    verdict = apply_decision_rule(primary, _first_inference(readings, ROLE_GUARDRAIL), rule)
    local_srm = srm_check(store_counts, expected_shares_for(variant))
    verdict = guard_sample_ratio(verdict, local_srm, payload.get("srm_p_value"))
    return ResultsSnapshot(
        experiment_id=experiment.id,
        experiment_name=experiment.name,
        status=experiment.status,
        as_of=envelope.as_of,
        is_final=envelope.is_final,
        fetched_at=fetched_at,
        flagsmith_srm_p_value=payload.get("srm_p_value"),
        local_srm=local_srm,
        metrics=readings,
        verdict=verdict,
        exposures=exposures_from(payload),
    )


def write_snapshot(snapshot: ResultsSnapshot, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot.to_dict(), indent=2) + "\n")


def read_snapshot_dict(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        logger.warning("ignoring unreadable results snapshot %s: %s", path, exc)
        return None
    return data if isinstance(data, dict) else None
