import pytest

from app.config import Settings


def test_source_and_results_must_be_different_databases() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://reader:one@localhost:5432/kmplot",
        onkobank_kmplot_db_url="postgresql+asyncpg://writer:two@localhost:5432/kmplot",
    )

    with pytest.raises(ValueError, match="different databases"):
        settings.validate_database_separation()
