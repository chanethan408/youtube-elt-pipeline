{{
    config(
        materialized='view'
    )
}}

with raw_archives as (

    select
        raw_payload,
        execution_date,
        ingested_at,
        source_file
    from {{ source('raw_ingest', 'raw_videos') }}

),

raw_source as (

    {{ unpack_video_archives('raw_archives') }}

),

extracted_fields as (

    select
        -- Identifiers
        raw_payload:video_id::string as video_id,
        raw_payload:channel_id::string as channel_id,

        -- Descriptive Attributes
        raw_payload:title::string as video_title,
        raw_payload:channel_title::string as channel_title,
        coalesce(raw_payload:publisher_segment::string, 'unclassified')
            as publisher_segment,
        raw_payload:description::string as video_description,
        raw_payload:published_at::timestamp_ntz as published_at,

        -- Telemetry Metrics
        raw_payload:view_count::integer as view_count,
        raw_payload:like_count::integer as like_count,
        raw_payload:comment_count::integer as comment_count,

        -- Semi-structured Topic Categories
        raw_payload:topic_categories as topic_categories,

        -- Partition & Snapshot Metadata
        coalesce(
            convert_timezone(
                'UTC', raw_payload:extracted_at::timestamp_tz
            )::date,
            raw_payload:snapshot_date::date
        ) as snapshot_date,
        raw_payload:extracted_at::timestamp_tz as extracted_at,
        execution_date,
        ingested_at,
        source_file,
        md5(to_json(raw_payload)) as payload_hash
    from raw_source

),

deduplicated as (

    select *
    from extracted_fields
    -- Replaying an old file must not replace a newer observation.
    qualify {{ latest_observation_rank() }} = 1

)

select * from deduplicated
