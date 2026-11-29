from __future__ import annotations

import pytest


@pytest.fixture
def snapshot_dict() -> dict:
    """A results snapshot in the shape analysis.ResultsSnapshot.to_dict() produces."""
    return {
        "experiment_id": 7,
        "experiment_name": "skillbench-date-utils-20261129",
        "status": "running",
        "as_of": "2026-11-29T10:00:00Z",
        "is_final": False,
        "fetched_at": "2026-11-29T10:01:00Z",
        "flagsmith_srm_p_value": 0.61,
        "local_srm": {
            "p_value": 0.57,
            "passed": True,
            "counts": {"control": 98, "v2": 102},
            "expected_shares": {"control": 0.5, "v2": 0.5},
            "note": None,
        },
        "exposures": {"control": 98, "v2": 102},
        "metrics": [
            {
                "key": "task_pass_rate",
                "role": "primary",
                "control": {"n": 98, "rate": 0.714},
                "variant": {"n": 102, "rate": 0.853},
                "inference": {
                    "lift": 0.194,
                    "ci_low": 0.05,
                    "ci_high": 0.34,
                    "chance_to_win": 0.991,
                },
            },
            {
                "key": "token_efficiency",
                "role": "guardrail",
                "control": {"n": 98, "rate": 0.9},
                "variant": {"n": 102, "rate": 0.97},
                "inference": None,
            },
        ],
        "verdict": {"ship": False, "status": "inconclusive", "reasons": ["guardrail collecting"]},
    }
