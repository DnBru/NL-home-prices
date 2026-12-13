with source as (
    select * from {{ source('raw', 'cbs_kerncijfers') }}
),

cleaned as (
    select
        trim(region_code) as region_code,
        trim(region_name) as region_name,
        'GM' || substring(trim(region_code) from 3 for 4) as municipality_code,
        case
            when left(trim(region_code), 2) in ('WK', 'BU')
                then 'WK' || substring(trim(region_code) from 3 for 6)
        end as wijk_code,
        trim(municipality_name) as municipality_name,
        trim(region_type) as region_type,
        cast(stat_year as integer) as stat_year,
        cast(population as integer) as population,
        round(cast(avg_woz_k_eur * 1000.0 as numeric), 2) as avg_woz_eur,
        round(cast(avg_income_recipient_k_eur * 1000.0 as numeric), 2) as avg_income_recipient_eur,
        round(cast(avg_income_resident_k_eur * 1000.0 as numeric), 2) as avg_income_resident_eur,
        source_table_id,
        ingested_at
    from source
)

select * from cleaned
