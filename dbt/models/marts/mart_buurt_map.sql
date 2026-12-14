{{
    config(
        materialized='table',
        post_hook=[
            "CREATE INDEX IF NOT EXISTS idx_mart_buurt_map_geom ON {{ this }} USING GIST (geometry);",
            "CREATE INDEX IF NOT EXISTS idx_mart_buurt_map_lookup ON {{ this }} (municipality_code, region_type, stat_year);"
        ]
    )
}}

with boundaries as (
    select * from {{ ref('stg_pdok_areas') }}
),

affordability as (
    select * from {{ ref('mart_affordability') }}
    where stat_year >= 2019
)

select
    b.region_code,
    coalesce(a.region_name, b.region_name) as region_name,
    b.region_type,
    b.municipality_code,
    coalesce(a.municipality_name, b.municipality_name) as municipality_name,
    coalesce(a.wijk_code, b.wijk_code) as wijk_code,
    a.stat_year,
    a.population,
    a.avg_sale_price_eur,
    a.avg_woz_eur,
    a.avg_income_recipient_eur,
    a.price_to_income_ratio,
    a.woz_to_income_ratio,
    a.yoy_price_pct,
    a.yoy_ratio_change,
    (
        coalesce(a.price_to_income_ratio, a.woz_to_income_ratio) is null
    ) as is_data_suppressed,
    b.boundary_year,
    b.centroid_lon,
    b.centroid_lat,
    b.geometry
from boundaries as b
inner join affordability as a
    on b.region_code = a.region_code
