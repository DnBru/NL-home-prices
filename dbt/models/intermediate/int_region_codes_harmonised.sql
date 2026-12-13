with prices as (
    select * from {{ ref('stg_cbs_prices') }}
),

mergers as (
    select
        trim(old_municipality_code) as old_municipality_code,
        trim(new_municipality_code) as new_municipality_code,
        trim(new_municipality_name) as new_municipality_name,
        cast(merger_year as integer) as merger_year
    from {{ ref('municipality_code_history') }}
),

mapped as (
    select
        coalesce(m.new_municipality_code, p.region_code) as municipality_code,
        coalesce(m.new_municipality_name, p.region_name) as municipality_name,
        p.region_code as raw_region_code,
        p.stat_year,
        p.avg_sale_price_eur,
        (m.old_municipality_code is not null) as is_harmonised_merger
    from prices as p
    left join mergers as m
        on p.region_code = m.old_municipality_code
),

aggregated as (
    select
        municipality_code,
        max(municipality_name) as municipality_name,
        stat_year,
        round(
            coalesce(
                max(case when not is_harmonised_merger then avg_sale_price_eur end),
                avg(avg_sale_price_eur)
            ),
            2
        ) as avg_sale_price_eur,
        bool_or(is_harmonised_merger and avg_sale_price_eur is not null) as has_merged_predecessor_data
    from mapped
    group by municipality_code, stat_year
)

select * from aggregated
