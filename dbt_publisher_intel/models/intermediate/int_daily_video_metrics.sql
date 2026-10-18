{{
    config(
        materialized='view'
    )
}}

with staging_videos as (

    select *
    from {{ ref('stg_youtube__videos') }}

),

ordered_metrics as (

    select
        video_id,
        channel_id,
        video_title,
        channel_title,
        published_at,
        snapshot_date,
        view_count,
        like_count,
        comment_count,

        lag(snapshot_date, 1) over (
            partition by video_id
            order by snapshot_date asc
        ) as prev_snapshot_date,

        -- Window calculation: Previous snapshot metrics per video
        lag(view_count, 1) over (
            partition by video_id
            order by snapshot_date asc
        ) as prev_view_count,

        lag(like_count, 1) over (
            partition by video_id
            order by snapshot_date asc
        ) as prev_like_count,

        lag(comment_count, 1) over (
            partition by video_id
            order by snapshot_date asc
        ) as prev_comment_count

    from staging_videos

),

calculated_deltas as (

    select
        video_id,
        channel_id,
        video_title,
        channel_title,
        published_at,
        snapshot_date,
        view_count,
        like_count,
        comment_count,

        -- Missing baselines and missed days stay null; corrections stay signed.
        {{ observation_changes() }},

        -- Safe division invariant: (likes + comments) / views
        round(
            (like_count + comment_count)
            * 100.0 / nullif(view_count, 0),
            4
        ) as engagement_rate_pct

    from ordered_metrics

)

select * from calculated_deltas
