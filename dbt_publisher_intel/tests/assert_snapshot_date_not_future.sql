-- Snapshots use UTC dates; SYSDATE is UTC regardless of session timezone.
select
    performance_pk,
    video_id,
    snapshot_date
from {{ ref('fct_daily_video_performance') }}
where snapshot_date > to_date(sysdate())
