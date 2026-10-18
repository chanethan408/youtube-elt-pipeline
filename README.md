# YouTube Publisher Intelligence Pipeline

[![CI](https://github.com/chanethan408/publisher-intelligence-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/chanethan408/publisher-intelligence-pipeline/actions/workflows/ci.yml)

Collects snapshots of YouTube video statistics for 15 technical channels. Python
writes compressed records to S3, Snowflake loads them, and dbt builds video,
channel, and performance tables. Airflow schedules daily runs.

The tables support comparing growth across tracked video catalogs and finding
videos gaining views. The channel configuration includes 3 enterprise channels,
6 independent media channels, and 6 specialist technical channels. Segments are
manually assigned.

## Data flow

```mermaid
flowchart LR
    A[YouTube API] --> B[Python extractor]
    B --> C[(S3 archives)]
    C -->|COPY INTO| D[(Snowflake raw table)]
    D --> E[dbt staging: parse and deduplicate]
    E --> F[dbt intermediate: observation changes]
    E --> G[Channel dimension]
    F --> H[Video dimension]
    F --> I[Performance fact]
```

Airflow runs `extract_youtube` → `stage_snowflake` → `source_freshness` →
`dbt_build`. GitHub Actions runs Python tests, formatting and lint checks, SQL
linting, and dbt parsing.
CI also builds the pinned Python 3.11 runtime image and checks its dependencies.

## What the metrics mean

The fact table has one row per `(video_id, snapshot_date)`. Snapshot dates follow
UTC observation time; the S3 partition records the logical run date separately.

Historical snapshots were collected on selected dates rather than continuously.

- `views_change` is the signed change since the previous observation.
- `daily_views` is that change only on consecutive observation dates; otherwise
  it is null. Likes and comments follow the same rule.
- Negative changes preserve counter corrections. Missing counters remain null.
- `engagement_rate_pct` is cumulative likes plus comments divided by cumulative
  views, multiplied by 100.

See [data definitions and design choices](docs/data-model.md) for examples,
metadata history, replay behavior, and compute tradeoffs.

## Design choices

| Choice | Purpose |
| --- | --- |
| Compressed S3 archives | Keep extraction records for replay; conditional writes prevent overwrites. |
| Full upload-history traversal | Observe growth on older videos as well as new uploads. |
| Deduplication by observation time | Keep the latest observation per video and date. |
| Incremental fact merge | Update recent observations with a two-day lookback. |
| Latest-state dimensions | Keep one row per video or channel, including renamed channels and publisher segments. Historical joins use the latest metadata. |

Snowflake reads S3 through a storage integration. Python and dbt authenticate with
one service user's RSA keypair and the dedicated `AIRFLOW_LOAD_ROLE`.

## Run it

Prerequisites: Docker Desktop with Linux containers, Docker Compose, a YouTube
API key, an AWS S3 bucket with IAM access, and a Snowflake account.

1. Follow [setup](docs/setup.md) to configure credentials, IAM trust, Snowflake
   objects, and the dbt profile.
2. Start the stack with `docker compose up --build -d`.
3. Open <http://localhost:8080> (`admin` / `admin`), unpause and trigger
   `publisher_intelligence_pipeline`.
4. After a successful run, execute [analysis.sql](docs/analysis.sql) in Snowsight
   for counts, observation coverage, video growth rankings, and channel comparisons.

For existing deployments, follow the [upgrade checklist](docs/operations.md).

![Successful Airflow run with all four tasks completed](docs/airflow_dag_success.png)

Successful run for logical date October 17, 2026.

## Power BI report

![Publisher performance report with September 15, 2026 selected](docs/powerbi_report.png)

The report imports the Snowflake marts and filters by observation date, channel,
and publisher segment. It shows observed video counts, cumulative views, measured
daily view changes, and the top 10 tracked videos by cumulative views.

The example compares September 15, 2026 with September 14.

[Download the Power BI report](docs/publisher_performance.pbix) to explore it in
Power BI Desktop. The file includes imported data; refreshing requires a
Snowflake connection.

See [Power BI measures](docs/powerbi-measures.md) for the DAX formulas and definitions.

## Development and verification

The container and CI target Python 3.11, Airflow 2.9.3, and dbt 1.7. For host
Python development, create a Python 3.11 virtual environment and run:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m black --check src tests dags
python -m flake8 --config=.flake8 src tests dags
python -m sqlfluff lint dbt_publisher_intel/models dbt_publisher_intel/tests
```

Python tests cover API parsing, S3 conditional uploads, loader results, extraction
failures, and SQL fixtures for gaps, corrections, channel renames, replay ordering,
and empty incremental targets. SQL fixtures run in SQLite; CI parses dbt with a
dummy profile. Live pipeline runs exercise the Snowflake models and loading.

The Compose stack is for local development. See [operations](docs/operations.md)
for retry and recovery steps.
