-- Fails if any municipality with active sale-price history has a missing interior calendar year.
select
    region_code,
    min(stat_year) as first_year,
    max(stat_year) as last_year,
    count(distinct stat_year) as observed_years,
    (max(stat_year) - min(stat_year) + 1) as expected_years
from {{ ref('mart_affordability') }}
where region_type = 'Gemeente'
  and avg_sale_price_eur is not null
group by region_code
having count(distinct stat_year) <> (max(stat_year) - min(stat_year) + 1)
