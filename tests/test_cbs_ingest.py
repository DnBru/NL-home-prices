from unittest.mock import MagicMock, patch

import pandas as pd

from housing.ingest.cbs import fetch_odata_pages, resolve_target_region_codes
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
    assert sources.cbs.prices.columns["avg_sale_price_eur"] == "GemiddeldeVerkoopprijs_1"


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


def test_fetch_odata_pages_follows_next_link() -> None:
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
