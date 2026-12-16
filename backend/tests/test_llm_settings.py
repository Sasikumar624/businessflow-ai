"""Server-controlled inference-mode settings validation."""

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings


def test_live_mode_requires_explicit_enablement_and_server_key() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            llm_mode="live",
            llm_live_enabled=False,
            groq_api_key=SecretStr("synthetic"),
        )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_mode="live", llm_live_enabled=True)


def test_live_mode_is_only_selected_by_server_settings() -> None:
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        llm_live_enabled=True,
        groq_api_key=SecretStr("synthetic-test-key"),
    )

    assert settings.llm_mode == "live"
    assert settings.llm_live_enabled is True
