import csv
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path

import pandas as pd
import requests

from housing.settings import (
    RAW_DATA_DIR,
    SEEDS_DIR,
    MunicipalityScopeConfig,
    SourcesConfig,
    load_municipality_scope,
    load_sources_config,
)

NUMERIC_KC_COLS = [
    "population",
    "avg_woz_k_eur",
    "avg_income_recipient_k_eur",
    "avg_income_resident_k_eur",
]


def fetch_odata_pages(url: str, params: dict[str, str] | None = None) -> list[dict]:
    """Fetch all records from a CBS OData v3 endpoint, following odata.nextLink pagination."""
    records: list[dict] = []
    next_url: str | None = url
    next_params = params
    with requests.Session() as session:
        session.headers.update({"Accept": "application/json"})
        while next_url:
            resp = session.get(next_url, params=next_params, timeout=60)
            resp.raise_for_status()
            payload = resp.json()
            records.extend(payload.get("value", []))
            next_url = payload.get("odata.nextLink")
            next_params = None  # nextLink already includes query parameters
    return records


def fetch_filtered_or_bulk(
    api_base_url: str,
    table_id: str,
    region_col: str,
    target_keys: list[str],
    select_cols: list[str] | None = None,
    batch_size: int = 30,
    bulk_threshold: int = 600,
) -> list[dict]:
    """Use batched ODataApi $filter for small scopes and ODataFeed pagination for large scopes."""
    base_params: dict[str, str] = {}
    if select_cols:
        base_params["$select"] = ",".join(select_cols)
    if len(target_keys) <= bulk_threshold:
        data_url = f"{api_base_url}/{table_id}/TypedDataSet"
        rows: list[dict] = []
        for key_batch in batched(target_keys, batch_size):
            clauses = " or ".join(f"{region_col} eq '{k}'" for k in key_batch)
            params = {**base_params, "$filter": clauses}
            rows.extend(fetch_odata_pages(data_url, params=params))
        return rows
    # Large regional / national scope (>10k rows possible): stream via ODataFeed
    feed_base_url = api_base_url.replace("/ODataApi/", "/ODataFeed/")
    feed_url = f"{feed_base_url}/{table_id}/TypedDataSet"
    all_rows = fetch_odata_pages(feed_url, params={**base_params, "$format": "json"})
    allowed = set(target_keys)
    return [r for r in all_rows if r.get(region_col) in allowed]


def fetch_region_metadata(base_url: str, table_id: str, dimension: str = "RegioS") -> pd.DataFrame:
    """Fetch region code-to-name lookup from CBS OData metadata."""
    url = f"{base_url}/{table_id}/{dimension}"
    rows = fetch_odata_pages(url)
    df = pd.DataFrame(rows)[["Key", "Title"]].rename(
        columns={"Key": "raw_region_key", "Title": "region_name"}
    )
    df["region_code_clean"] = df["raw_region_key"].astype(str).str.strip()
    df["region_name"] = df["region_name"].astype(str).str.strip()
    return df


def fetch_gebieden_municipalities(sources: SourcesConfig) -> pd.DataFrame:
    """Fetch active municipality-to-province mapping from CBS Gebieden in Nederland."""
    if sources.cbs.gebieden is None:
        raise ValueError("cbs.gebieden must be configured in config/sources.yml for province mode.")
    base_url = sources.cbs.odata_base_url.rstrip("/")
    geb = sources.cbs.gebieden
    cols = geb.columns
    url = f"{base_url}/{geb.table_id}/TypedDataSet"
    select_str = ",".join(cols.values())
    rows = fetch_odata_pages(url, params={"$select": select_str})
    df = pd.DataFrame(rows).rename(columns={v: k for k, v in cols.items()})
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()
    return df[df["municipality_code"].str.startswith("GM")].copy()


def resolve_active_gm_codes(
    scope: MunicipalityScopeConfig,
    sources: SourcesConfig | None = None,
) -> set[str] | None:
    """Return active clean GMxxxx codes for 'municipalities'/'provinces', or None for 'all'."""
    if scope.mode == "municipalities":
        return {c.strip() for c in scope.municipalities}
    if scope.mode == "provinces":
        sources = sources or load_sources_config()
        wanted_provs = {p.strip() for p in scope.provinces}
        geb_df = fetch_gebieden_municipalities(sources)
        matched = geb_df[geb_df["province_code"].isin(wanted_provs)]
        return set(matched["municipality_code"].tolist())
    if scope.mode == "all":
        return None
    raise ValueError(f"Unsupported scope mode: {scope.mode}")


def expand_with_merger_predecessors(
    active_gm_codes: set[str],
    seed_path: Path = SEEDS_DIR / "municipality_code_history.csv",
) -> set[str]:
    """Include dissolved predecessor GM codes whose merged successor is in active_gm_codes."""
    expanded = set(active_gm_codes)
    if not seed_path.exists():
        return expanded
    with seed_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            old_code = row["old_municipality_code"].strip()
            new_code = row["new_municipality_code"].strip()
            if new_code in active_gm_codes:
                expanded.add(old_code)
    return expanded


def resolve_target_region_codes(
    scope: MunicipalityScopeConfig,
    region_meta: pd.DataFrame,
    sources: SourcesConfig | None = None,
    active_codes: set[str] | None = None,
) -> list[str]:
    """Resolve target raw RegioS keys (GMxxxx + merger predecessors) for CBS sale prices."""
    gm_meta = region_meta[region_meta["region_code_clean"].str.startswith("GM")].copy()
    resolved = active_codes if active_codes is not None else resolve_active_gm_codes(scope, sources)
    if resolved is None:
        return gm_meta["raw_region_key"].tolist()
    wanted_with_mergers = expand_with_merger_predecessors(resolved)
    matched = gm_meta[gm_meta["region_code_clean"].isin(wanted_with_mergers)]
    return matched["raw_region_key"].tolist()


def resolve_target_kerncijfers_keys(
    scope: MunicipalityScopeConfig,
    region_meta: pd.DataFrame,
    sources: SourcesConfig | None = None,
    active_codes: set[str] | None = None,
) -> list[str]:
    """Resolve raw WijkenEnBuurten keys (GM + child WK + child BU) for active municipalities."""
    sub = region_meta[region_meta["region_code_clean"].str[:2].isin(["GM", "WK", "BU"])].copy()
    sub["parent_gm"] = "GM" + sub["region_code_clean"].str[2:6]
    resolved = active_codes if active_codes is not None else resolve_active_gm_codes(scope, sources)
    if resolved is None:
        return sub["raw_region_key"].tolist()
    return sub[sub["parent_gm"].isin(resolved)]["raw_region_key"].tolist()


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
    active_codes = resolve_active_gm_codes(scope, sources)
    region_meta = fetch_region_metadata(base_url, table_id, dimension=region_col)
    target_raw_keys = resolve_target_region_codes(
        scope, region_meta, sources=sources, active_codes=active_codes
    )
    if not target_raw_keys:
        raise ValueError(f"No matching CBS RegioS keys found for scope: {scope}")
    rows = fetch_filtered_or_bulk(
        api_base_url=base_url,
        table_id=table_id,
        region_col=region_col,
        target_keys=target_raw_keys,
        batch_size=25,
        bulk_threshold=100,
    )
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


def ingest_cbs_kerncijfers(
    scope: MunicipalityScopeConfig | None = None,
    sources: SourcesConfig | None = None,
    output_dir: Path = RAW_DATA_DIR,
) -> Path:
    """Download multi-year CBS Kerncijfers (GM, WK, BU) to data/raw/cbs_kerncijfers.parquet."""
    scope = scope or load_municipality_scope()
    sources = sources or load_sources_config()
    base_url = sources.cbs.odata_base_url.rstrip("/")
    active_codes = resolve_active_gm_codes(scope, sources)
    frames: list[pd.DataFrame] = []
    ingested_at = datetime.now(UTC)
    for edition in sources.cbs.kerncijfers:
        col_map = edition.columns
        raw_region_col = col_map["region_code"]
        region_meta = fetch_region_metadata(base_url, edition.table_id, dimension=raw_region_col)
        target_keys = resolve_target_kerncijfers_keys(
            scope, region_meta, sources=sources, active_codes=active_codes
        )
        if not target_keys:
            continue
        matched_rows = fetch_filtered_or_bulk(
            api_base_url=base_url,
            table_id=edition.table_id,
            region_col=raw_region_col,
            target_keys=target_keys,
            select_cols=list(col_map.values()),
        )
        reverse_map = {v: k for k, v in col_map.items()}
        df_year = pd.DataFrame(matched_rows).rename(columns=reverse_map)
        name_map = dict(
            zip(region_meta["raw_region_key"], region_meta["region_name"], strict=False)
        )
        df_year["region_name"] = df_year["region_code"].map(name_map)
        df_year["stat_year"] = edition.year
        df_year["source_table_id"] = edition.table_id
        df_year["ingested_at"] = ingested_at
        for num_col in NUMERIC_KC_COLS:
            df_year[num_col] = pd.to_numeric(df_year[num_col], errors="coerce")
        frames.append(df_year)
        print(f"  [{edition.year} / {edition.table_id}] fetched {len(df_year):,} rows")
    df_all = pd.concat(frames, ignore_index=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / "cbs_kerncijfers.parquet"
    df_all.to_parquet(out_path, index=False)
    print(f"Saved {len(df_all):,} total Kerncijfers rows to {out_path}")
    return out_path
