{% macro unpack_video_archives(relation) %}
    select
        record.value as raw_payload,
        archive.execution_date,
        archive.ingested_at,
        archive.source_file
    from {{ relation }} as archive,
        lateral flatten(
            input => case
                when is_array(archive.raw_payload) then archive.raw_payload
                else array_construct(archive.raw_payload)
            end
        ) as record
{% endmacro %}
