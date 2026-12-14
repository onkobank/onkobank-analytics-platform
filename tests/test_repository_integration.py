import os

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.repositories import ProbeQualityRepository

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="TEST_DATABASE_URL must point to a disposable PostgreSQL database"
)


async def test_find_exact_reads_legacy_tables() -> None:
    engine = create_async_engine(TEST_DATABASE_URL)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            connection = await session.connection()
            await connection.exec_driver_sql("""
                CREATE TEMP TABLE genevsaffy (
                    affyid text, genesymbol text, platform text
                ) ON COMMIT PRESERVE ROWS;
                CREATE TEMP TABLE jetset_score2 (
                    affyid text, nprobes integer, specificity double precision,
                    coverage double precision, robust boolean, overall double precision,
                    best boolean
                ) ON COMMIT PRESERVE ROWS;
                INSERT INTO genevsaffy VALUES
                    ('204584_at', 'L1CAM', 'gpl570'), ('204584_at', 'L1CAM2', 'gpl570');
                INSERT INTO jetset_score2 VALUES
                    ('204584_at', 11, 0.923, 0.8, true, 0.731, true);
            """)
            rows = await ProbeQualityRepository(session).find_exact("l1cam")
        assert len(rows) == 2
        assert {row.gene_symbol for row in rows} == {"L1CAM", "L1CAM2"}
    finally:
        await engine.dispose()
