from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from housing.settings import get_settings


def get_engine() -> Engine:
    """Create a SQLAlchemy 2.0 engine configured for cloud Postgres poolers."""
    settings = get_settings()
    return create_engine(
        settings.sqlalchemy_database_url,
        pool_pre_ping=True,
    )


def init_db() -> None:
    """Ensure required extensions and base schemas exist."""
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS raw;"))
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS analytics;"))


def check_connection() -> str:
    """Verify cloud Postgres + PostGIS connectivity and print version info."""
    engine = get_engine()
    with engine.connect() as conn:
        pg_version = conn.execute(text("SELECT version();")).scalar_one()
        postgis_version = conn.execute(text("SELECT PostGIS_Version();")).scalar_one()
        schemas = (
            conn.execute(
                text(
                    "SELECT schema_name FROM information_schema.schemata "
                    "WHERE schema_name IN ('raw', 'analytics') ORDER BY schema_name;"
                )
            )
            .scalars()
            .all()
        )

    print(f"PostgreSQL : {pg_version.split(',')[0]}")
    print(f"PostGIS    : {postgis_version}")
    print(f"Schemas OK : {list(schemas)}")
    return postgis_version
