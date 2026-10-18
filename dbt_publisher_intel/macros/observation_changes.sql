{% macro observation_changes() %}
    datediff('day', prev_snapshot_date, snapshot_date) as days_since_previous_snapshot,
    view_count - prev_view_count as views_change,
    like_count - prev_like_count as likes_change,
    comment_count - prev_comment_count as comments_change,
    case when datediff('day', prev_snapshot_date, snapshot_date) = 1
        then view_count - prev_view_count end as daily_views,
    case when datediff('day', prev_snapshot_date, snapshot_date) = 1
        then like_count - prev_like_count end as daily_likes,
    case when datediff('day', prev_snapshot_date, snapshot_date) = 1
        then comment_count - prev_comment_count end as daily_comments
{% endmacro %}
