import json
from pathlib import Path

from skillbench.analysis import (
    Inference,
    ResultsSnapshot,
    SrmResult,
    Verdict,
    apply_decision_rule,
    chi_squared_survival,
    exposures_from,
    metric_readings,
    read_snapshot_dict,
    srm_check,
    write_snapshot,
)
from skillbench.config import DecisionRule
from skillbench.flagsmith_admin import ExperimentInfo, ExperimentMetricInfo

RULE = DecisionRule(min_chance_to_win=0.95, guardrail_min_chance_to_win=0.05)
HALF = {"control": 0.5, "v2": 0.5}


def chance(value: float) -> Inference:
    return Inference(lift=0.1, ci_low=-0.1, ci_high=0.3, chance_to_win=value)


def experiment() -> ExperimentInfo:
    metrics = [
        ExperimentMetricInfo(11, "task_pass_rate", "increase"),
        ExperimentMetricInfo(12, "token_efficiency", "not_decrease"),
    ]
    return ExperimentInfo(
        7, "skillbench-date-utils-20261129", "running", 3, metrics, None, None, None, None
    )


PAYLOAD = {
    "srm_p_value": 0.42,
    "metrics": [
        {
            "metric_id": 11,
            "variants": {"control": {"n": 100, "sum": 71.0}, "v2": {"n": 98, "sum": 84.0}},
            "inference": {
                "v2": {"lift": 0.207, "ci_low": 0.05, "ci_high": 0.36, "chance_to_win": 0.994}
            },
        },
        {
            "metric_id": 12,
            "variants": {"control": {"n": 100, "sum": 60.0}, "v2": {"n": 98, "sum": 70.0}},
            "inference": {"v2": None},
        },
    ],
}


def test_ship_when_primary_wins_and_guardrail_not_losing():
    verdict = apply_decision_rule(chance(0.97), chance(0.4), RULE)
    assert verdict.ship and verdict.status == "ship"


def test_inconclusive_when_chance_below_threshold():
    verdict = apply_decision_rule(chance(0.9), chance(0.6), RULE)
    assert not verdict.ship and verdict.status == "inconclusive"


def test_keep_control_when_primary_losing():
    verdict = apply_decision_rule(chance(0.03), chance(0.6), RULE)
    assert not verdict.ship and verdict.status == "keep_control"


def test_ship_requires_guardrail_not_losing():
    verdict = apply_decision_rule(chance(0.99), chance(0.01), RULE)
    assert not verdict.ship and verdict.status == "keep_control"


def test_inconclusive_when_guardrail_has_no_inference():
    verdict = apply_decision_rule(chance(0.99), None, RULE)
    assert not verdict.ship and verdict.status == "inconclusive"


def test_inconclusive_while_collecting_data():
    verdict = apply_decision_rule(None, None, RULE)
    assert verdict.status == "inconclusive"
    assert "collecting data" in verdict.reasons[0]


def test_srm_passes_for_even_split():
    result = srm_check({"control": 103, "v2": 97}, HALF)
    assert result.passed and result.p_value is not None and result.p_value > 0.5


def test_srm_fails_for_90_10_split():
    result = srm_check({"control": 180, "v2": 20}, HALF)
    assert not result.passed and result.p_value is not None and result.p_value < 1e-6


def test_srm_returns_note_when_under_100():
    result = srm_check({"control": 40, "v2": 10}, HALF)
    assert result.passed and result.p_value is None and result.note


def test_chi_squared_survival_matches_known_values():
    assert abs(chi_squared_survival(3.841, 1) - 0.05) < 1e-3
    assert abs(chi_squared_survival(5.991, 2) - 0.05) < 1e-3
    assert abs(chi_squared_survival(7.815, 3) - 0.05) < 1e-3


def test_metric_readings_maps_ids_to_roles_and_rates():
    primary, guardrail = metric_readings(PAYLOAD, experiment(), "v2")
    assert (primary.key, primary.role) == ("task_pass_rate", "primary")
    assert (guardrail.key, guardrail.role) == ("token_efficiency", "guardrail")
    assert primary.control_n == 100 and primary.control_rate == 0.71
    assert primary.variant_n == 98 and abs(primary.variant_rate - 84 / 98) < 1e-9
    assert primary.inference is not None and primary.inference.chance_to_win == 0.994
    assert guardrail.inference is None


def test_exposures_fall_back_to_metric_arm_sizes():
    assert exposures_from(PAYLOAD) == {"control": 100, "v2": 98}
    timeseries = {
        "points": [
            {"new_identities": {"control": 3, "v2": 2}},
            {"new_identities": {"control": 1, "v2": 4}},
        ]
    }
    assert exposures_from({"exposures_timeseries": timeseries}) == {"control": 4, "v2": 6}


def snapshot() -> ResultsSnapshot:
    readings = metric_readings(PAYLOAD, experiment(), "v2")
    return ResultsSnapshot(
        experiment_id=7,
        experiment_name="skillbench-date-utils-20261129",
        status="running",
        as_of="2026-11-29T10:00:00Z",
        is_final=False,
        fetched_at="2026-11-29T10:01:00Z",
        flagsmith_srm_p_value=0.42,
        local_srm=SrmResult(0.6, True, {"control": 100, "v2": 98}, HALF),
        metrics=readings,
        verdict=Verdict(False, "inconclusive", ["guardrail unknown"]),
        exposures={"control": 100, "v2": 98},
    )


def test_to_dict_shape_round_trips_through_json(tmp_path: Path):
    data = snapshot().to_dict()
    assert set(data) == {
        "experiment_id",
        "experiment_name",
        "status",
        "as_of",
        "is_final",
        "fetched_at",
        "flagsmith_srm_p_value",
        "local_srm",
        "exposures",
        "metrics",
        "verdict",
    }
    assert set(data["local_srm"]) == {"p_value", "passed", "counts", "expected_shares", "note"}
    metric = data["metrics"][0]
    assert set(metric) == {"key", "role", "control", "variant", "inference"}
    assert metric["control"] == {"n": 100, "rate": 0.71}
    assert set(metric["inference"]) == {"lift", "ci_low", "ci_high", "chance_to_win"}
    assert data["metrics"][1]["inference"] is None
    assert data["verdict"] == {
        "ship": False,
        "status": "inconclusive",
        "reasons": ["guardrail unknown"],
    }
    assert json.loads(json.dumps(data)) == data
    path = tmp_path / "results.json"
    write_snapshot(snapshot(), path)
    assert read_snapshot_dict(path) == data


def test_read_snapshot_dict_returns_none_when_missing_or_corrupt(tmp_path: Path):
    assert read_snapshot_dict(tmp_path / "absent.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert read_snapshot_dict(bad) is None


def test_sample_ratio_mismatch_blocks_shipping() -> None:
    from skillbench.analysis import SrmResult, Verdict, guard_sample_ratio

    ship = Verdict(True, "ship", ["primary wins"])
    bad_local = SrmResult(0.0001, False, {"control": 180, "v2": 20}, {"control": 0.5, "v2": 0.5})
    guarded = guard_sample_ratio(ship, bad_local, None)
    assert guarded.ship is False
    assert guarded.status == "inconclusive"
    assert any("local sample ratio mismatch" in reason for reason in guarded.reasons)


def test_flagsmith_srm_below_threshold_blocks_shipping() -> None:
    from skillbench.analysis import SrmResult, Verdict, guard_sample_ratio

    ship = Verdict(True, "ship", ["primary wins"])
    ok_local = SrmResult(0.6, True, {"control": 100, "v2": 100}, {"control": 0.5, "v2": 0.5})
    assert guard_sample_ratio(ship, ok_local, 0.5) is ship
    assert guard_sample_ratio(ship, ok_local, 0.0005).ship is False
