"""Flagsmith SDK side: identity -> variant, and event tracking.

Flag, event and metric keys live here and nowhere else.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from flagsmith import EventProcessorConfig, Flagsmith
from flagsmith.models import Flag

FLAG_SKILL_VARIANT = "skill_variant"
VARIANT_CONTROL = "control"

EVENT_SKILL_EXPOSED = "skill_exposed"
EVENT_TASK_PASSED = "task_passed"
EVENT_WITHIN_TOKEN_BUDGET = "within_token_budget"

METRIC_TASK_PASS_RATE = "task_pass_rate"
METRIC_TOKEN_EFFICIENCY = "token_efficiency"

TRAIT_SUITE = "suite"
TRAIT_TASK_ID = "task_id"
TRAIT_SEED = "seed"
TRAIT_MODEL = "model"

logger = logging.getLogger(__name__)


def identity_for(suite: str, task_id: str, seed: int) -> str:
    return f"run-{suite}-{task_id}-{seed}"


def traits_for(suite: str, task_id: str, seed: int, model: str) -> dict[str, str | int]:
    return {TRAIT_SUITE: suite, TRAIT_TASK_ID: task_id, TRAIT_SEED: seed, TRAIT_MODEL: model}


@dataclass(frozen=True)
class Assignment:
    identity: str
    variant: str
    in_experiment: bool
    experiment_id: int | None
    reason: str


def variant_from_flag(flag: object, control: str = VARIANT_CONTROL) -> str:
    """The variant key Flagsmith served; the flag value is the fallback for unkeyed options."""
    if not isinstance(flag, Flag) or not flag.enabled:
        return control
    if flag.variant:
        return flag.variant
    return str(flag.value) if flag.value else control


def build_client(
    environment_key: str,
    api_url: str | None = None,
    events_api_url: str | None = None,
) -> Flagsmith:
    # Keep the SDK's default buffer: it drops the oldest event once the buffer is over its max,
    # so a tiny buffer loses events under concurrency. The runner flushes and closes at the end.
    events = EventProcessorConfig(events_api_url=events_api_url) if events_api_url else None
    return Flagsmith(
        environment_key=environment_key,
        api_url=api_url,
        enable_events=True,
        event_processor_config=events,
        request_timeout_seconds=15,
    )


class Assigner:
    """Resolves the skill variant for a run identity and records events against it."""

    def __init__(self, client: Flagsmith, flag_name: str = FLAG_SKILL_VARIANT) -> None:
        self._client = client
        self._flag_name = flag_name
        # the SDK shares one requests.Session; identity calls are serialised to stay safe
        self._lock = threading.Lock()

    def assign(self, identity: str, traits: dict[str, str | int]) -> Assignment:
        # get_experiment_flag sends Flagsmith's own $flag_exposure, which results are joined on.
        with self._lock:
            flag = self._client.get_experiment_flag(self._flag_name, identity, traits)
        experiment = getattr(flag, "experiment", None)
        return Assignment(
            identity=identity,
            variant=variant_from_flag(flag),
            in_experiment=bool(experiment and experiment.in_experiment),
            experiment_id=experiment.id if experiment else None,
            reason=str(getattr(flag, "reason", None) or "default"),
        )

    def track(self, identity: str, event: str, traits: dict[str, str | int] | None = None) -> None:
        self._client.track_event(event, identifier=identity, traits=traits)

    def flush(self) -> None:
        self._client.flush_events()

    def close(self) -> None:
        self._client.close()
