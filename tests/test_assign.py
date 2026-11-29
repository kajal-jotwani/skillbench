from __future__ import annotations

from flagsmith.models import DefaultFlag, ExperimentMetadata, Flag

from skillbench.assign import Assigner, identity_for, traits_for, variant_from_flag


def _flag(variant: str | None, value: str = "control", enabled: bool = True) -> Flag:
    return Flag(
        enabled=enabled, value=value, feature_id=1, feature_name="skill_variant", variant=variant
    )


def test_identity_is_deterministic_per_task_and_seed() -> None:
    identity = identity_for("python-basics", "parse-iso-dates", 3)
    assert identity == "run-python-basics-parse-iso-dates-3"
    assert identity_for("s", "t", 1) == identity_for("s", "t", 1)


def test_traits_carry_suite_task_seed_and_model() -> None:
    assert traits_for("s", "t", 2, "m") == {"suite": "s", "task_id": "t", "seed": 2, "model": "m"}


def test_variant_prefers_the_variant_key() -> None:
    assert variant_from_flag(_flag("v2", value="v2")) == "v2"
    assert variant_from_flag(_flag("control")) == "control"


def test_variant_falls_back_to_value_then_control() -> None:
    assert variant_from_flag(_flag(None, value="v2")) == "v2"
    assert variant_from_flag(_flag(None, value="")) == "control"
    assert variant_from_flag(_flag("v2", enabled=False)) == "control"
    assert variant_from_flag(DefaultFlag(enabled=True, value="v2")) == "control"


class _FakeClient:
    def __init__(self, flag: Flag) -> None:
        self.flag = flag
        self.events: list[tuple[str, str | None]] = []
        self.flushed = False

    def get_experiment_flag(self, feature_name: str, identifier: str, traits: dict) -> Flag:
        return self.flag

    def track_event(self, event: str, identifier: str | None = None, **_: object) -> None:
        self.events.append((event, identifier))

    def flush_events(self) -> None:
        self.flushed = True

    def close(self) -> None:
        pass


def test_assigner_reports_experiment_membership_and_tracks_events() -> None:
    flag = _flag("v2", value="v2")
    flag.experiment = ExperimentMetadata(id=9, name="exp", in_experiment=True)
    client = _FakeClient(flag)
    assigner = Assigner(client)  # type: ignore[arg-type]
    assignment = assigner.assign("run-s-t-1", {"suite": "s"})
    assert assignment.variant == "v2"
    assert assignment.in_experiment is True
    assert assignment.experiment_id == 9
    assigner.track("run-s-t-1", "task_passed")
    assigner.flush()
    assert client.events == [("task_passed", "run-s-t-1")]
    assert client.flushed
