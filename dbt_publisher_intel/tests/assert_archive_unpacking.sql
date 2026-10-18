-- Exercise the production normalizer with both historical raw record shapes.
with fixtures as (
    select
        parse_json(column1) as raw_payload,
        to_date('2026-09-01') as execution_date,
        to_timestamp_ntz('2026-09-01 00:00:00') as ingested_at,
        'fixture.json.gz' as source_file
    from
        values
        ('{"video_id":"v1"}'),
        ('[{"video_id":"v2"},{"video_id":"v3"}]'),
        ('[]')
),

unpacked as (
    {{ unpack_video_archives('fixtures') }}
)

select count(*) as actual_records
from unpacked
having
    count(*) <> 3
    or count(distinct raw_payload:video_id::string) <> 3
    or count_if(typeof(raw_payload) <> 'OBJECT') > 0
