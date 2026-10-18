{% macro latest_observation_rank() %}
    row_number() over (
        partition by video_id, snapshot_date
        order by
            extracted_at desc nulls last,
            ingested_at desc nulls last,
            source_file desc,
            payload_hash desc
    )
{% endmacro %}
