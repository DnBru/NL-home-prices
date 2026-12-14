with source as (
    select * from {{ source('raw', 'pdok_areas') }}
),

simplified as (
    select
        trim(region_code) as region_code,
        trim(region_name) as region_name,
        trim(region_type) as region_type,
        trim(municipality_code) as municipality_code,
        trim(municipality_name) as municipality_name,
        nullif(trim(wijk_code), 'None') as wijk_code,
        cast(edition_year as integer) as boundary_year,
        round(cast(ST_X(ST_PointOnSurface(geometry)) as numeric), 5) as centroid_lon,
        round(cast(ST_Y(ST_PointOnSurface(geometry)) as numeric), 5) as centroid_lat,
        ST_Multi(
            ST_CollectionExtract(
                ST_MakeValid(ST_SimplifyPreserveTopology(geometry, 0.00012)),
                3
            )
        )::geometry(MultiPolygon, 4326) as geometry
    from source
    where trim(water) = 'NEE'
)

select * from simplified
