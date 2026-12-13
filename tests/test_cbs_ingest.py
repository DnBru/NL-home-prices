from unittest.mock import patch

import pandas as pd

from housing.ingest.cbs import (
    fetch_filtered_or_bulk,
    fetch_odata_pages,
    resolve_target_kerncijfers_keys,
    resolve_target_region_codes,
)
from housing.settings import (
    MunicipalityScopeConfig,
    Settings,
    load_municipality_scope,
    load_sources_config,
)


def test_config_files_load_cleanly() -> None:
    scope = load_municipality_scope()
    sources = load_sources_config()

    assert scope.mode in {"municipalities", "provinces", "all"}
    assert "GM0599" in scope.municipalities
    assert sources.cbs.prices.table_id == "83625NED"
    assert len(sources.cbs.kerncijfers) >= 7
    years = [e.year for e in sources.cbs.kerncijfers]
    assert {2019, 2024, 2025}.issubset(years)


def test_sqlalchemy_url_enforces_psycopg_v3_driver() -> None:
    s = Settings(DATABASE_URL="postgresql://user:pass@host:5432/postgres")
    assert s.sqlalchemy_database_url == "postgresql+psycopg://user:pass@host:5432/postgres"


def test_resolve_target_region_codes_preserves_raw_padded_cbs_keys() -> None:
    region_meta = pd.DataFrame(
        {
            "raw_region_key": ["NL01  ", "PV28  ", "GM0599  ", "GM0363  "],
            "region_name": ["Nederland", "Zuid-Holland", "Rotterdam", "Amsterdam"],
            "region_code_clean": ["NL01", "PV28", "GM0599", "GM0363"],
        }
    )

    rotterdam_scope = MunicipalityScopeConfig(mode="municipalities", municipalities=["GM0599"])
    assert resolve_target_region_codes(rotterdam_scope, region_meta) == ["GM0599  "]

    all_scope = MunicipalityScopeConfig(mode="all")
    assert resolve_target_region_codes(all_scope, region_meta) == ["GM0599  ", "GM0363  "]


def test_resolve_target_kerncijfers_keys_includes_gm_wk_bu_children() -> None:
    region_meta = pd.DataFrame(
        {
            "raw_region_key": [
                "NL00      ",
                "GM0599    ",
                "WK059901  ",
                "BU05990111",
                "BU03630001",
            ],
            "region_name": ["Nederland", "Rotterdam", "Wijk 1", "Stadsdriehoek", "Burgwallen"],
            "region_code_clean": ["NL00", "GM0599", "WK059901", "BU05990111", "BU03630001"],
        }
    )

    rotterdam_scope = MunicipalityScopeConfig(mode="municipalities", municipalities=["GM0599"])
    matched = resolve_target_kerncijfers_keys(rotterdam_scope, region_meta)
    assert matched == ["GM0599    ", "WK059901  ", "BU05990111"]


def test_fetch_filtered_or_bulk_switches_to_odata_feed_above_threshold() -> None:
    with patch("housing.ingest.cbs.fetch_odata_pages") as mock_fetch:
        mock_fetch.return_value = [
            {"WijkenEnBuurten": "GM0599    ", "AantalInwoners_5": 670610},
            {"WijkenEnBuurten": "GM0363    ", "AantalInwoners_5": 931298},
        ]

        rows = fetch_filtered_or_bulk(
            api_base_url="https://opendata.cbs.nl/ODataApi/odata",
            table_id="85984NED",
            region_col="WijkenEnBuurten",
            target_keys=["GM0599    "],
            bulk_threshold=0,  # force bulk ODataFeed path
        )

    assert len(rows) == 1
    assert rows[0]["WijkenEnBuurten"] == "GM0599    "
    called_url = mock_fetch.call_args.args[0]
    assert "/ODataFeed/odata/85984NED/TypedDataSet" in called_url


def test_fetch_odata_pages_follows_next_link() -> None:
    from unittest.mock import MagicMock

    page_1 = MagicMock()
    page_1.json.return_value = {
        "value": [{"ID": 1, "RegioS": "GM0599"}],
        "odata.nextLink": "https://opendata.cbs.nl/ODataApi/odata/83625NED/TypedDataSet?$skip=1",
    }
    page_2 = MagicMock()
    page_2.json.return_value = {
        "value": [{"ID": 2, "RegioS": "GM0599"}],
    }

    mock_session = MagicMock()
    mock_session.__enter__.return_value.get.side_effect = [page_1, page_2]

    with patch("housing.ingest.cbs.requests.Session", return_value=mock_session):
        rows = fetch_odata_pages("https://opendata.cbs.nl/ODataApi/odata/83625NED/TypedDataSet")

    assert len(rows) == 2
    assert [r["ID"] for r in rows] == [1, 2]
