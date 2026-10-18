{{
    config(
        materialized='table'
    )
}}

with observations as (

    select *
    from {{ ref('stg_youtube__videos') }}

),

ranked_metadata as (

    select
        channel_id,
        channel_title,
        publisher_segment,
        row_number() over (
            partition by channel_id
            order by snapshot_date desc, extracted_at desc, video_id desc
        ) as metadata_rank
    from observations

),

latest_metadata as (
    select
        channel_id,
        channel_title,
        publisher_segment
    from ranked_metadata
    where metadata_rank = 1

),

channel_totals as (

    select
        channel_id,
        min(published_at) as first_video_published_at,
        max(published_at) as latest_video_published_at,
        count(distinct video_id) as total_tracked_videos,
        max(snapshot_date) as last_telemetry_date
    from observations
    group by channel_id

)

select
    latest_metadata.channel_id,
    latest_metadata.channel_title,
    latest_metadata.publisher_segment,
    channel_totals.first_video_published_at,
    channel_totals.latest_video_published_at,
    channel_totals.total_tracked_videos,
    channel_totals.last_telemetry_date
from latest_metadata
inner join
    channel_totals
    on latest_metadata.channel_id = channel_totals.channel_id
