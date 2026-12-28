with source as (
    select * from {{ source('raw', 'cbs_prices') }}
),

cleaned as (
    select
        trim("RegioS") as region_code,
        regexp_replace(trim(region_name), '\s*\(gemeente\)$', '') as region_name,
        cast(left(trim("Perioden"), 4) as integer) as stat_year,
        cast("GemiddeldeVerkoopprijs_1" as numeric(12, 2)) as avg_sale_price_eur,
        source_table_id,
        ingested_at
    from source
    where trim("Perioden") like '%JJ00'
)

select * from cleaned
