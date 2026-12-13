from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import requests

from housing.settings import (
    RAW_DATA_DIR,
    MunicipalityScopeConfig,
    SourcesConfig,
    load_municipality_scope,
    load_sources_config,
)


def fetch_odata_pages(url: str, params: dict[str, str] | None = None) -> list[dict]:
    """Fetch all records from a CBS OData v3 endpoint, following odata.nextLink pagination."""
    records: list[dict] = []
    next_url: str | None = url
    next_params = params

    with requests.Session() as session:
        while next_url:
            resp = session.get(next_url, params=next_params, timeout=60)
            resp.raise_for_status()
            payload = resp.json()
            records.extend(payload.get("value", []))
            next_url = payload.get("odata.nextLink")
            next_params = None  # nextLink already includes query parameters

    return records


def fetch_region_metadata(base_url: str, table_id: str) -> pd.DataFrame:
    """Fetch RegioS code-to-name lookup from CBS OData metadata."""
    url = f"{base_url}/{table_id}/RegioS"
    rows = fetch_odata_pages(url)
    df = pd.DataFrame(rows)[["Key", "Title"]].rename(
        columns={"Key": "raw_region_key", "Title": "region_name"}
    )
    df["region_code_clean"] = df["raw_region_key"].astype(str).str.strip()
    df["region_name"] = df["region_name"].astype(str).str.strip()
    return df


def resolve_target_region_codes(
    scope: MunicipalityScopeConfig, region_meta: pd.DataFrame
) -> list[str]:
    """Resolve target raw RegioS keys from config scope ('municipalities' or 'all')."""
    gm_meta = region_meta[region_meta["region_code_clean"].str.startswith("GM")].copy()

    if scope.mode == "municipalities":
        wanted = {c.strip() for c in scope.municipalities}
        matched = gm_meta[gm_meta["region_code_clean"].isin(wanted)]
        return matched["raw_region_key"].tolist()

    if scope.mode == "all":
        return gm_meta["raw_region_key"].tolist()

    raise NotImplementedError(
        f"Scope mode '{scope.mode}' will be enabled with CBS Gebieden in Nederland in Phase 4."
    )


def ingest_cbs_prices(
    scope: MunicipalityScopeConfig | None = None,
    sources: SourcesConfig | None = None,
    output_dir: Path = RAW_DATA_DIR,
) -> Path:
    """Download CBS 83625NED sale prices for configured regions to data/raw/cbs_prices.parquet."""
    scope = scope or load_municipality_scope()
    sources = sources or load_sources_config()

    base_url = sources.cbs.odata_base_url.rstrip("/")
    table_id = sources.cbs.prices.table_id
    region_col = sources.cbs.prices.columns["region_code"]

    region_meta = fetch_region_metadata(base_url, table_id)
    target_raw_keys = resolve_target_region_codes(scope, region_meta)
    if not target_raw_keys:
        raise ValueError(f"No matching CBS RegioS keys found for scope: {scope}")

    data_url = f"{base_url}/{table_id}/TypedDataSet"
    if len(target_raw_keys) <= 25:
        clauses = " or ".join(f"{region_col} eq '{k}'" for k in target_raw_keys)
        rows = fetch_odata_pages(data_url, params={"$filter": clauses})
    else:
        all_rows = fetch_odata_pages(data_url)
        allowed = set(target_raw_keys)
        rows = [r for r in all_rows if r.get(region_col) in allowed]

    df = pd.DataFrame(rows)
    name_map = dict(zip(region_meta["raw_region_key"], region_meta["region_name"], strict=False))
    df["region_name"] = df[region_col].map(name_map)
    df["source_table_id"] = table_id
    df["ingested_at"] = datetime.now(UTC)

    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / "cbs_prices.parquet"
    df.to_parquet(out_path, index=False)
    print(f"Saved {len(df):,} rows to {out_path}")
    return out_path
