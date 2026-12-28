with prices_harmonised as (
    select * from {{ ref('int_region_codes_harmonised') }}
),

kerncijfers as (
    select * from {{ ref('stg_cbs_kerncijfers') }}
),

mergers as (
    select
        trim(old_municipality_code) as old_municipality_code,
        trim(new_municipality_code) as new_municipality_code,
        trim(new_municipality_name) as new_municipality_name
    from {{ ref('municipality_code_history') }}
),

gm_kerncijfers_mapped as (
    select
        coalesce(m.new_municipality_code, k.region_code) as municipality_code,
        coalesce(m.new_municipality_name, k.region_name) as municipality_name,
        k.stat_year,
        k.population,
        k.avg_woz_eur,
        k.avg_income_recipient_eur,
        k.avg_income_resident_eur,
        (m.old_municipality_code is not null) as is_harmonised_merger
    from kerncijfers as k
    left join mergers as m
        on k.region_code = m.old_municipality_code
    where k.region_type = 'Gemeente'
),

gm_kerncijfers as (
    select
        municipality_code as region_code,
        max(municipality_name) as region_name,
        municipality_code,
        max(municipality_name) as municipality_name,
        stat_year,
        coalesce(
            max(case when not is_harmonised_merger then population end),
            sum(population)
        ) as population,
        round(
            coalesce(
                max(case when not is_harmonised_merger then avg_woz_eur end),
                sum(avg_woz_eur * coalesce(population, 1))
                / nullif(sum(case when avg_woz_eur is not null then coalesce(population, 1) end), 0)
            ),
            2
        ) as avg_woz_eur,
        round(
            coalesce(
                max(case when not is_harmonised_merger then avg_income_recipient_eur end),
                sum(avg_income_recipient_eur * coalesce(population, 1))
                / nullif(
                    sum(case when avg_income_recipient_eur is not null then coalesce(population, 1) end),
                    0
                )
            ),
            2
        ) as avg_income_recipient_eur,
        round(
            coalesce(
                max(case when not is_harmonised_merger then avg_income_resident_eur end),
                sum(avg_income_resident_eur * coalesce(population, 1))
                / nullif(
                    sum(case when avg_income_resident_eur is not null then coalesce(population, 1) end),
                    0
                )
            ),
            2
        ) as avg_income_resident_eur,
        bool_or(is_harmonised_merger) as has_merged_kerncijfers
    from gm_kerncijfers_mapped
    group by municipality_code, stat_year
),

sub_municipal_kerncijfers as (
    select * from kerncijfers
    where region_type in ('Wijk', 'Buurt')
),

municipality_series as (
    select
        coalesce(p.municipality_code, k.region_code) as region_code,
        coalesce(p.municipality_name, k.region_name) as region_name,
        coalesce(p.municipality_code, k.municipality_code) as municipality_code,
        cast(null as text) as wijk_code,
        coalesce(p.municipality_name, k.municipality_name) as municipality_name,
        'Gemeente' as region_type,
        coalesce(p.stat_year, k.stat_year) as stat_year,
        k.population,
        p.avg_sale_price_eur,
        k.avg_woz_eur,
        k.avg_income_recipient_eur,
        k.avg_income_resident_eur,
        (
            coalesce(p.has_merged_predecessor_data, false)
            or coalesce(k.has_merged_kerncijfers, false)
        ) as has_merged_predecessor_data
    from prices_harmonised as p
    full outer join gm_kerncijfers as k
        on p.municipality_code = k.region_code
        and p.stat_year = k.stat_year
),

wijk_buurt_series as (
    select
        k.region_code,
        k.region_name,
        k.municipality_code,
        k.wijk_code,
        k.municipality_name,
        k.region_type,
        k.stat_year,
        k.population,
        cast(null as numeric(12, 2)) as avg_sale_price_eur,
        k.avg_woz_eur,
        k.avg_income_recipient_eur,
        k.avg_income_resident_eur,
        false as has_merged_predecessor_data
    from sub_municipal_kerncijfers as k
),

ratios as (
    select
        *,
        case
            when avg_sale_price_eur > 0 and avg_income_recipient_eur > 0
                then round(avg_sale_price_eur / avg_income_recipient_eur, 2)
        end as price_to_income_ratio,
        case
            when avg_woz_eur > 0 and avg_income_recipient_eur > 0
                then round(avg_woz_eur / avg_income_recipient_eur, 2)
        end as woz_to_income_ratio
    from (
        select * from municipality_series
        union all
        select * from wijk_buurt_series
    ) as unioned
),

with_yoy as (
    select
        region_code,
        region_name,
        municipality_code,
        wijk_code,
        municipality_name,
        region_type,
        stat_year,
        population,
        avg_sale_price_eur,
        avg_woz_eur,
        avg_income_recipient_eur,
        avg_income_resident_eur,
        price_to_income_ratio,
        woz_to_income_ratio,
        round(
            100.0
            * (
                avg_sale_price_eur
                - lag(avg_sale_price_eur) over (partition by region_code order by stat_year)
            )
            / nullif(lag(avg_sale_price_eur) over (partition by region_code order by stat_year), 0),
            2
        ) as yoy_price_pct,
        round(
            coalesce(price_to_income_ratio, woz_to_income_ratio)
            - lag(coalesce(price_to_income_ratio, woz_to_income_ratio))
                over (partition by region_code order by stat_year),
            2
        ) as yoy_ratio_change,
        has_merged_predecessor_data
    from ratios
)

select * from with_yoy
