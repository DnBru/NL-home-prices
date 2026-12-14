from pathlib import Path

import pandas as pd
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Polygon

from housing.ingest import cbs
from housing.ingest.pdok import build_wfs_municipality_filter, ensure_multipolygon
from housing.settings import MunicipalityScopeConfig


def test_expand_with_merger_predecessors(tmp_path: Path) -> None:
    seed = tmp_path / "mergers.csv"
    seed.write_text(
        "old_municipality_code,old_municipality_name,new_municipality_code,"
        "new_municipality_name,merger_year\n"
        "GM0501,Brielle,GM1992,Voorne aan Zee,2023\n"
        "GM0530,Hellevoetsluis,GM1992,Voorne aan Zee,2023\n"
        "GM0600,Rozenburg,GM0599,Rotterdam,2010\n",
        encoding="utf-8",
    )
    expanded = cbs.expand_with_merger_predecessors({"GM1992"}, seed_path=seed)
    assert expanded == {"GM1992", "GM0501", "GM0530"}


def test_resolve_active_gm_codes_provinces(monkeypatch) -> None:
    fake_gebieden = pd.DataFrame(
        {
            "municipality_code": ["GM0344", "GM0599", "GM0363"],
            "municipality_name": ["Utrecht", "Rotterdam", "Amsterdam"],
            "province_code": ["PV26", "PV28", "PV27"],
            "province_name": ["Utrecht", "Zuid-Holland", "Noord-Holland"],
        }
    )
    monkeypatch.setattr(cbs, "fetch_gebieden_municipalities", lambda _sources: fake_gebieden)
    scope = MunicipalityScopeConfig(mode="provinces", provinces=["PV26", "PV28"])
    resolved = cbs.resolve_active_gm_codes(scope, sources=None)
    assert resolved == {"GM0344", "GM0599"}


def test_build_wfs_municipality_filter_single_and_multi() -> None:
    single = build_wfs_municipality_filter(["GM0599"])
    assert "<Or>" not in single
    assert "<Literal>GM0599</Literal>" in single

    multi = build_wfs_municipality_filter(["GM0599", "GM0344"])
    assert "<Or>" in multi
    assert "<Literal>GM0344</Literal>" in multi


def test_ensure_multipolygon_handles_geometry_collection() -> None:
    poly = Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
    stray_line = LineString([(2, 2), (3, 3)])
    gc = GeometryCollection([poly, stray_line])
    result = ensure_multipolygon(gc)
    assert isinstance(result, MultiPolygon)
    assert len(result.geoms) == 1
