-- Daily changes require adjacent observation dates, not just any prior row.
select performance_pk
from {{ ref('fct_daily_video_performance') }}
where
    (
        coalesce(days_since_previous_snapshot, 0) <> 1
        and (
            daily_views is not null
            or daily_likes is not null
            or daily_comments is not null
        )
    )
    or (
        days_since_previous_snapshot = 1
        and (
            daily_views is distinct from views_change
            or daily_likes is distinct from likes_change
            or daily_comments is distinct from comments_change
        )
    )
