# Previously reported counts

The earlier README reported these warehouse row counts:

| Object | Reported rows |
| --- | ---: |
| `RAW_INGEST.RAW_VIDEOS` | 47,304 |
| `MARTS.DIM_CHANNELS` | 16 |
| `MARTS.DIM_VIDEOS` | 40,365 |
| `MARTS.FCT_DAILY_VIDEO_PERFORMANCE` | 47,295 |

The report did not record its query time, observation window, or SQL output.
These counts were not reverified during this review and should not be presented
as current production metrics. The current configuration has 15 channels;
historical channel coverage or the old rename behavior may explain the difference,
but the repository alone does not establish its cause.

The dbt graph below is retained from an earlier version and may not reflect
the current dependencies and tests. The README includes the updated successful
Airflow run and Power BI report.

![Earlier dbt graph](dbt_lineage_graph.png)

Use [analysis.sql](analysis.sql) after upgrading to capture dated counts, metric
coverage, and video/channel comparisons before publishing new findings.
