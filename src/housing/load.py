from pathlib import Path

import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from housing.db import get_engine, init_db
from housing.settings import RAW_DATA_DIR


def load_dataframe_to_raw(df: pd.DataFrame, table_name: str, engine: Engine | None = None) -> int:
    """Idempotently load a DataFrame into raw.<table_name> without dropping dependent dbt views."""
    engine = engine or get_engine()
    init_db()

    table_exists = inspect(engine).has_table(table_name, schema="raw")
    with engine.begin() as conn:
        if table_exists:
            conn.execute(text(f"TRUNCATE TABLE raw.{table_name};"))
            df.to_sql(table_name, con=conn, schema="raw", if_exists="append", index=False)
        else:
            df.to_sql(table_name, con=conn, schema="raw", if_exists="replace", index=False)

    print(f"Loaded {len(df):,} rows into raw.{table_name}")
    return len(df)


def load_cbs_prices(
    parquet_path: Path = RAW_DATA_DIR / "cbs_prices.parquet",
    engine: Engine | None = None,
) -> int:
    """Read cached cbs_prices.parquet and load into Postgres raw.cbs_prices."""
    if not parquet_path.exists():
        raise FileNotFoundError(
            f"Cached file not found at {parquet_path}. Run 'python -m housing.cli ingest' first."
        )
    df = pd.read_parquet(parquet_path)
    return load_dataframe_to_raw(df, table_name="cbs_prices", engine=engine)


def load_cbs_kerncijfers(
    parquet_path: Path = RAW_DATA_DIR / "cbs_kerncijfers.parquet",
    engine: Engine | None = None,
) -> int:
    """Read cached cbs_kerncijfers.parquet and load into Postgres raw.cbs_kerncijfers."""
    if not parquet_path.exists():
        raise FileNotFoundError(
            f"Cached file not found at {parquet_path}. Run 'python -m housing.cli ingest' first."
        )
    df = pd.read_parquet(parquet_path)
    return load_dataframe_to_raw(df, table_name="cbs_kerncijfers", engine=engine)
