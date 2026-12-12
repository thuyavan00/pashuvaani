import pytest

from app import config


@pytest.fixture(autouse=True)
def _no_backup_keys(monkeypatch):
    """Backup keys in the developer's .env must not change what the tests see."""
    monkeypatch.setattr(config, "_ENV_GEMINI_BACKUPS", [])
    monkeypatch.setattr(config, "_ENV_SARVAM_BACKUPS", [])
