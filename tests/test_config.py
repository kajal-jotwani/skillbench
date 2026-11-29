from __future__ import annotations

from pathlib import Path

import pytest

from skillbench.config import ConfigError, load_config, load_secrets


def _write_repo(root: Path, yaml_text: str) -> Path:
    (root / "skills" / "date-utils" / "control").mkdir(parents=True)
    (root / "skills" / "date-utils" / "v2").mkdir(parents=True)
    (root / "skills" / "date-utils" / "control" / "SKILL.md").write_text("control")
    (root / "skills" / "date-utils" / "v2" / "SKILL.md").write_text("v2")
    (root / "suites" / "python-basics").mkdir(parents=True)
    path = root / "skillbench.yaml"
    path.write_text(yaml_text)
    return path


def test_loads_valid_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    path = _write_repo(tmp_path, "skill: date-utils\nsuite: python-basics\nseeds: 3\n")
    cfg = load_config(path)
    assert cfg.seeds == 3
    assert cfg.skill_path("v2") == Path("skills/date-utils/v2/SKILL.md")
    assert cfg.experiment_name("20261129") == "skillbench-date-utils-20261129"
    assert cfg.model_copy(update={"experiment_suffix": "edge"}).experiment_name("20261129") == (
        "skillbench-date-utils-20261129-edge"
    )
    assert cfg.flagsmith.api_url.endswith("/")


def test_rejects_concurrency_over_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    path = _write_repo(tmp_path, "skill: date-utils\nsuite: python-basics\nconcurrency: 9\n")
    with pytest.raises(ConfigError, match="concurrency"):
        load_config(path)


def test_rejects_variant_named_control(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    path = _write_repo(tmp_path, "skill: date-utils\nsuite: python-basics\nvariant: control\n")
    with pytest.raises(ConfigError, match="reserves"):
        load_config(path)


def test_missing_skill_file_names_the_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    path = _write_repo(tmp_path, "skill: date-utils\nsuite: python-basics\nvariant: v3\n")
    with pytest.raises(ConfigError, match=r"skills/date-utils/v3/SKILL\.md"):
        load_config(path)


def test_missing_secret_names_the_variable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("FLAGSMITH_API_KEY", "FLAGSMITH_ENVIRONMENT_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FLAGSMITH_API_KEY", "x")
    with pytest.raises(ConfigError, match="FLAGSMITH_ENVIRONMENT_KEY, ANTHROPIC_API_KEY"):
        load_secrets()
