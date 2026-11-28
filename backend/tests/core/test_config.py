"""Settings validation: driver normalization and production safety checks."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

STRONG_SECRET = "x" * 40


@pytest.mark.parametrize(
    "url",
    [
        "postgres://u:p@db.example:5432/app",
        "postgresql://u:p@db.example:5432/app",
        "postgresql+asyncpg://u:p@db.example:5432/app",
    ],
)
def test_database_url_uses_asyncpg(url: str) -> None:
    settings = Settings(database_url=url)
    assert settings.database_url == "postgresql+asyncpg://u:p@db.example:5432/app"


def test_production_requires_real_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(environment="production")
    assert Settings(environment="production", jwt_secret=STRONG_SECRET).jwt_secret


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(environment="production", jwt_secret=STRONG_SECRET, cors_origins=["*"])
