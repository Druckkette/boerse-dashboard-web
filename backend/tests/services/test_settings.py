from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.schemas import AppSettings, AssessmentScoreWeights
from app.services import settings as settings_service


def test_database_target_migration_uses_selected_url(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []

    def fake_run(command, **kwargs):
        calls.append({"command": command, **kwargs})
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(settings_service.subprocess, "run", fake_run)

    settings_service._migrate_database_target("postgresql+psycopg://user:secret@neon.example/db")

    assert calls[0]["command"] == ["alembic", "upgrade", "head"]
    assert calls[0]["env"]["DATABASE_URL"] == "postgresql+psycopg://user:secret@neon.example/db"
    assert calls[0]["timeout"] == 300
    assert calls[0]["check"] is False


def test_database_target_migration_does_not_expose_url_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    database_url = "postgresql+psycopg://user:top-secret@neon.example/db"
    monkeypatch.setattr(
        settings_service.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1,
            stdout="",
            stderr=f"connection failed for {database_url}",
        ),
    )

    with pytest.raises(ValueError) as exc_info:
        settings_service._migrate_database_target(database_url)

    assert "top-secret" not in str(exc_info.value)
    assert "<database-url>" in str(exc_info.value)


def test_default_assessment_weights_are_percentage_groups() -> None:
    groups = settings_service.DEFAULT_SETTINGS.assessment_score_weights.model_dump()
    assert all(sum(weights.values()) == pytest.approx(100) for weights in groups.values())


def test_assessment_weights_reject_missing_keys_and_empty_group() -> None:
    values = settings_service.DEFAULT_SETTINGS.assessment_score_weights.model_dump()
    values["overall"].pop("technical")
    with pytest.raises(ValidationError):
        AssessmentScoreWeights.model_validate(values)

    values = settings_service.DEFAULT_SETTINGS.assessment_score_weights.model_dump()
    values["chart"] = {key: 0 for key in values["chart"]}
    with pytest.raises(ValidationError):
        AssessmentScoreWeights.model_validate(values)


def test_market_ampel_logic_defaults_to_ibd_and_accepts_current() -> None:
    assert settings_service.DEFAULT_SETTINGS.market_ampel_logic == "ibd"

    current = settings_service.DEFAULT_SETTINGS.model_copy(update={"market_ampel_logic": "current"})
    ibd = settings_service.DEFAULT_SETTINGS.model_copy(update={"market_ampel_logic": "ibd"})

    assert current.market_ampel_logic == "current"
    assert ibd.market_ampel_logic == "ibd"


def test_market_ampel_logic_rejects_unknown_value() -> None:
    payload = settings_service.DEFAULT_SETTINGS.model_dump()
    payload["market_ampel_logic"] = "unknown"

    with pytest.raises(ValidationError):
        AppSettings.model_validate(payload)


def test_market_ampel_logic_defaults_to_ibd_and_respects_book_selection(monkeypatch) -> None:
    assert settings_service.DEFAULT_SETTINGS.market_ampel_logic == "ibd"
    stored = {}
    monkeypatch.setattr(settings_service.settings_repository, "read_settings", lambda: stored)
    assert settings_service.get_app_settings().market_ampel_logic == "ibd"
    stored["market_ampel_logic"] = "current"
    assert settings_service.get_app_settings().market_ampel_logic == "current"
