-- Run after a successful build; export results with their timestamps.
use database publisher_dwh;

-- A dated baseline for counts and coverage, including gaps and unknown growth.
select
    current_timestamp() as queried_at,
    min(snapshot_date) as first_observation_date,
    max(snapshot_date) as latest_observation_date,
    count(*) as fact_rows,
    count(distinct video_id) as tracked_videos,
    count(distinct channel_id) as tracked_channels,
    count_if(days_since_previous_snapshot is null) as first_observations,
    count_if(days_since_previous_snapshot > 1) as observations_after_gap,
    count_if(daily_views is null) as rows_without_daily_view_change,
    (select count(*) from raw_ingest.raw_videos) as raw_rows
from marts.fct_daily_video_performance;

-- Rank only videos with a measured change between adjacent observation dates.
select
    f.snapshot_date,
    v.video_title,
    c.channel_title,
    c.publisher_segment,
    f.daily_views,
    f.cumulative_views,
    f.engagement_rate_pct
from marts.fct_daily_video_performance as f
inner join marts.dim_videos as v on f.video_id = v.video_id
inner join marts.dim_channels as c on f.channel_id = c.channel_id
where
    f.snapshot_date = (
        select max(snapshot_date) from marts.fct_daily_video_performance
    )
    and f.daily_views is not null
order by f.daily_views desc, f.video_id asc
limit 10;

-- Keep coverage next to channel totals. Null means unknown, not zero growth.
select
    f.snapshot_date,
    c.channel_id,
    c.channel_title,
    c.publisher_segment,
    count(*) as videos_observed,
    count(f.daily_views) as videos_with_daily_view_change,
    sum(f.daily_views) as measured_net_daily_views,
    sum(f.cumulative_views) as tracked_video_views,
    round(
        sum(case
            when
                f.cumulative_likes is not null
                and f.cumulative_comments is not null and f.cumulative_views > 0
                then f.cumulative_likes + f.cumulative_comments
        end)
        / nullif(sum(case
            when
                f.cumulative_likes is not null
                and f.cumulative_comments is not null and f.cumulative_views > 0
                then f.cumulative_views
        end), 0) * 100,
        4
    ) as weighted_engagement_rate_pct
from marts.fct_daily_video_performance as f
inner join marts.dim_channels as c on f.channel_id = c.channel_id
where
    f.snapshot_date = (
        select max(snapshot_date) from marts.fct_daily_video_performance
    )
group by f.snapshot_date, c.channel_id, c.channel_title, c.publisher_segment
order by measured_net_daily_views desc nulls last, c.channel_id asc;
