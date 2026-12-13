import pytest

from app import config

# Tests never touch the real database: the developer's .env (loaded by app.config) may point DATABASE_URL at
# the real Postgres. From here on it is the test database (TEST_DATABASE_URL), or a temporary SQLite file.
config.DATABASE_URL = config.TEST_DATABASE_URL


@pytest.fixture(autouse=True)
def _no_backup_keys(monkeypatch):
    """Backup keys in the developer's .env must not change what the tests see."""
    monkeypatch.setattr(config, "_ENV_GEMINI_BACKUPS", [])
    monkeypatch.setattr(config, "_ENV_SARVAM_BACKUPS", [])
    monkeypatch.setattr(config, "DATABASE_URL", config.TEST_DATABASE_URL)
