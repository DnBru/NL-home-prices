from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
SEEDS_DIR = PROJECT_ROOT / "dbt" / "seeds"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    database_url: str = Field(..., alias="DATABASE_URL")
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def sqlalchemy_database_url(self) -> str:
        """Ensure SQLAlchemy uses the psycopg v3 driver even if a plain URI is passed."""
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url


class MunicipalityScopeConfig(BaseModel):
    mode: Literal["municipalities", "provinces", "all"]
    municipalities: list[str] = Field(default_factory=list)
    provinces: list[str] = Field(default_factory=list)


class CbsGebiedenSourceConfig(BaseModel):
    table_id: str
    edition_year: int
    description: str
    columns: dict[str, str]


class CbsPricesSourceConfig(BaseModel):
    table_id: str
    description: str
    columns: dict[str, str]


class CbsKerncijfersEditionConfig(BaseModel):
    year: int
    table_id: str
    columns: dict[str, str]


class CbsConfig(BaseModel):
    odata_base_url: str
    gebieden: CbsGebiedenSourceConfig | None = None
    prices: CbsPricesSourceConfig
    kerncijfers: list[CbsKerncijfersEditionConfig] = Field(default_factory=list)


class PdokLayerConfig(BaseModel):
    type_name: str
    code_col: str
    name_col: str


class PdokConfig(BaseModel):
    wfs_url: str
    edition_year: int
    source_crs: str = "EPSG:28992"
    target_crs: str = "EPSG:4326"
    layers: dict[str, PdokLayerConfig]


class SourcesConfig(BaseModel):
    cbs: CbsConfig
    pdok: PdokConfig


def get_settings() -> Settings:
    return Settings()


def load_municipality_scope(
    path: Path = CONFIG_DIR / "municipalities.yml",
) -> MunicipalityScopeConfig:
    with path.open("r", encoding="utf-8") as f:
        return MunicipalityScopeConfig.model_validate(yaml.safe_load(f))


def load_sources_config(path: Path = CONFIG_DIR / "sources.yml") -> SourcesConfig:
    with path.open("r", encoding="utf-8") as f:
        return SourcesConfig.model_validate(yaml.safe_load(f))
