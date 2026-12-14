from datetime import UTC, datetime
from itertools import batched
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from housing.ingest.cbs import resolve_active_gm_codes
from housing.settings import (
    RAW_DATA_DIR,
    MunicipalityScopeConfig,
    SourcesConfig,
    load_municipality_scope,
    load_sources_config,
)


def build_wfs_municipality_filter(gm_codes: list[str]) -> str:
    """Build an OGC FES 2.0 XML filter matching one or more gemeentecode values."""
    clean_codes = [c.strip() for c in gm_codes]
    checks = [
        f"<PropertyIsEqualTo><ValueReference>gemeentecode</ValueReference>"
        f"<Literal>{code}</Literal></PropertyIsEqualTo>"
        for code in clean_codes
    ]
    body = checks[0] if len(checks) == 1 else f"<Or>{''.join(checks)}</Or>"
    return f'<Filter xmlns="http://www.opengis.net/fes/2.0">{body}</Filter>'


def fetch_wfs_features(
    wfs_url: str,
    type_name: str,
    xml_filter: str | None = None,
    page_size: int = 1000,
) -> list[dict]:
    """Fetch GeoJSON features from PDOK WFS 2.0 using startIndex/count pagination."""
    features: list[dict] = []
    start_index = 0
    with requests.Session() as session:
        while True:
            params: dict[str, str] = {
                "service": "WFS",
                "version": "2.0.0",
                "request": "GetFeature",
                "typeNames": type_name,
                "count": str(page_size),
                "startIndex": str(start_index),
                "outputFormat": "application/json",
            }
            if xml_filter:
                params["filter"] = xml_filter
            resp = session.get(wfs_url, params=params, timeout=60)
            resp.raise_for_status()
            batch = resp.json().get("features", [])
            features.extend(batch)
            if len(batch) < page_size:
                break
            start_index += page_size
    return features


def ensure_multipolygon(geom: BaseGeometry) -> MultiPolygon:
    """Promote Polygons and extract polygonal parts from GeometryCollections."""
    if isinstance(geom, MultiPolygon):
        return geom
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    if isinstance(geom, GeometryCollection):
        polys: list[Polygon] = []
        for part in geom.geoms:
            if isinstance(part, Polygon):
                polys.append(part)
            elif isinstance(part, MultiPolygon):
                polys.extend(part.geoms)
        return MultiPolygon(polys)
    raise TypeError(f"Unsupported geometry type for PostGIS MultiPolygon: {geom.geom_type}")


def resolve_pdok_gm_codes(
    scope: MunicipalityScopeConfig,
    sources: SourcesConfig | None = None,
) -> list[str] | None:
    """Return sorted active GM codes to filter in WFS, or None to fetch full national layer."""
    resolved = resolve_active_gm_codes(scope, sources)
    if resolved is None:
        return None
    return sorted(resolved)


def ingest_pdok_areas(
    scope: MunicipalityScopeConfig | None = None,
    sources: SourcesConfig | None = None,
    output_dir: Path = RAW_DATA_DIR,
) -> Path:
    """Fetch PDOK Gemeente/Wijk/Buurt land polygons, reproject to EPSG:4326, save GeoParquet."""
    scope = scope or load_municipality_scope()
    sources = sources or load_sources_config()
    pdok_cfg = sources.pdok
    gm_codes = resolve_pdok_gm_codes(scope, sources)
    gdfs: list[gpd.GeoDataFrame] = []
    ingested_at = datetime.now(UTC)
    for region_type, layer_cfg in pdok_cfg.layers.items():
        raw_features: list[dict] = []
        if gm_codes is not None:
            for code_batch in batched(gm_codes, 10):
                xml_flt = build_wfs_municipality_filter(list(code_batch))
                raw_features.extend(
                    fetch_wfs_features(pdok_cfg.wfs_url, layer_cfg.type_name, xml_filter=xml_flt)
                )
        else:
            raw_features = fetch_wfs_features(pdok_cfg.wfs_url, layer_cfg.type_name)
        gdf = gpd.GeoDataFrame.from_features(raw_features, crs=pdok_cfg.source_crs)
        # Keep land areas only (excludes pure water='JA' and foreign border='B')
        gdf = gdf[gdf["water"].astype(str).str.strip() == "NEE"].copy()
        gdf["region_code"] = gdf[layer_cfg.code_col].astype(str).str.strip()
        gdf = gdf.drop_duplicates(subset=["region_code"]).copy()
        gdf["region_name"] = gdf[layer_cfg.name_col].astype(str).str.strip()
        gdf["municipality_code"] = gdf["gemeentecode"].astype(str).str.strip()
        gdf["municipality_name"] = gdf["gemeentenaam"].astype(str).str.strip()
        gdf["wijk_code"] = (
            gdf["wijkcode"].astype(str).str.strip() if "wijkcode" in gdf.columns else None
        )
        gdf["region_type"] = region_type
        gdf["water"] = gdf["water"].astype(str).str.strip()
        gdf["edition_year"] = pdok_cfg.edition_year
        gdf["ingested_at"] = ingested_at
        # Make valid in RD New, reproject to WGS84 (EPSG:4326), and enforce MultiPolygon
        gdf["geometry"] = gdf["geometry"].make_valid()
        gdf = gdf.to_crs(pdok_cfg.target_crs)
        gdf["geometry"] = gdf["geometry"].apply(ensure_multipolygon)
        keep_cols = [
            "region_code",
            "region_name",
            "region_type",
            "municipality_code",
            "municipality_name",
            "wijk_code",
            "water",
            "edition_year",
            "ingested_at",
            "geometry",
        ]
        gdf = gdf[keep_cols]
        gdfs.append(gdf)
        msg = f"  [PDOK {region_type:8}] fetched {len(gdf):,} land polygons ({pdok_cfg.target_crs})"
        print(msg)
    combined = gpd.GeoDataFrame(
        pd.concat(gdfs, ignore_index=True), geometry="geometry", crs=pdok_cfg.target_crs
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / "pdok_areas.parquet"
    combined.to_parquet(out_path, index=False)
    print(f"Saved {len(combined):,} total PDOK polygons to {out_path}")
    return out_path
