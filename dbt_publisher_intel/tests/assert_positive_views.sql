-- Cumulative counts cannot be negative. Signed deltas may reflect corrections.
select
    performance_pk,
    video_id,
    snapshot_date,
    cumulative_views,
    daily_views
from {{ ref('fct_daily_video_performance') }}
where
    cumulative_views < 0
    or cumulative_likes < 0
    or cumulative_comments < 0
