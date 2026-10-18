# Data definitions and design choices

The pipeline compares public video statistics for the technical channels in
`config/channels.json`. It supports finding videos gaining views and comparing
the tracked catalogs of enterprise, independent, and specialist publishers.
These segments are manually assigned in the configuration, not inferred from
YouTube topic categories.

## Dates and changes

| Field | Meaning |
| --- | --- |
| `execution_date` | Logical run date used for the S3 partition. Airflow passes `ds`, which can precede the actual run date. |
| `extracted_at` | UTC timestamp when a batch response was observed. |
| `snapshot_date` | UTC date of `extracted_at`; older archives without that timestamp fall back to their stored snapshot date. |
| `views_change`, `likes_change`, `comments_change` | Signed difference from the previous observed snapshot for the video. Null when a baseline or counter is unavailable. |
| `days_since_previous_snapshot` | Calendar days between observation dates. Null on the first observation. |
| `daily_views`, `daily_likes`, `daily_comments` | The signed difference only when observation dates are adjacent. Otherwise null. |
| `engagement_rate_pct` | `(cumulative_likes + cumulative_comments) / cumulative_views * 100`. Null for zero views or unavailable inputs. |

For observations of 100 views on Monday and 160 on Thursday, `views_change` is
60, the interval is three days, and `daily_views` is null. A Friday observation
of 155 produces -5 for both change fields. A negative change is a counter
correction, not necessarily negative audience activity.

Even adjacent dates do not imply exactly 24 hours between requests. These are
snapshot differences, not event-level measurements of views within a UTC day.
The future-date check compares against UTC today using Snowflake `SYSDATE`,
so a valid UTC snapshot is not rejected while the session's local date lags.
Do not replace null daily values with zero in rankings or channel comparisons.
Historical archives that already replaced unavailable counters with zero cannot
recover that missing information through a rebuild.

## Models and keys

- Staging accepts individual video objects and legacy whole-array raw rows,
  unpacking arrays before parsing. Raw archives and warehouse rows remain intact.
  It selects the latest observation per `(video_id, snapshot_date)` using
  extraction time, ingestion time, source file, then payload hash. Replaying an
  older file cannot make it the latest observation solely by loading it later.
- `dim_videos` keeps the latest observed metadata per video ID.
- `dim_channels` keeps one row per channel ID, including its latest name and
  `publisher_segment`. Renames do not create another dimension row. Archives
  without a segment use `unclassified` until a new extraction supplies one.
- The fact table merges on `(video_id, snapshot_date)`. Schema changes fail
  explicitly rather than silently ignoring new columns.

Dimensions describe the latest known metadata. Joining historical facts to
them uses current names and segments, not a history of metadata changes.

## Cost and replay

Every run traverses each configured channel's available uploads and fetches
details in batches of 50. This deliberately revisits old videos to observe their
growth. Approximate request count per channel is one channel lookup, one request
per playlist page, and one request per 50 video IDs. Quota use and runtime grow
with catalog size; neither is currently measured in a benchmark.

S3 stores selected, normalized extraction records as gzip-compressed JSON arrays.
UUID object names avoid ordinary collisions; conditional writes refuse replacing
an existing object. This application behavior does not prevent an administrator
from deleting objects or bypassing the uploader.

Snowflake COPY uses file-load history for ordinary retries. That history has a
limited retention window, so it is not a permanent ingestion ledger. Staging
also deduplicates observations. Replays use existing S3 archives and preserve
their observation times; fetching the API now cannot reconstruct old statistics.
See [Snowflake COPY behavior](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table).

The fact model updates a two-day lookback from the latest loaded snapshot.
Upstream views still calculate over history, and dimensions rebuild each time;
the lookback does not guarantee bounded total warehouse scans. Older corrections
need a full refresh, including corrections that affect a subsequent day's delta.

## Failures and publication

An empty configuration, duplicate channel ID, failed channel request, or channel
with no observable videos fails extraction before any archive is uploaded.
Unavailable/deleted video IDs may be omitted by the API, so a successful run does
not guarantee every playlist ID was observable. Unknown counters remain null.
A staging retry with no newly loaded files succeeds only if that partition
already has raw rows; a missing partition fails.

Airflow runs extraction, COPY, raw-source freshness, then `dbt build`. Freshness
checks warehouse ingestion time, not whether every channel has current metrics.
dbt builds and tests models in dependency order. It does not publish all marts
atomically or roll back a completed merge after a later test fails. Consumers
should use a successful DAG run as the signal to refresh reports. A deployment
requiring uninterrupted access to a last-good dataset would need separate build
schemas and a publication step.
