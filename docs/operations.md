# Upgrade and operations

Run shell commands from the repository root. These steps use your existing S3
bucket, Snowflake database, keypair, and Airflow metadata volume. The runtime image
build was verified locally; the warehouse steps still need to run in your account.

## Upgrade an existing deployment

1. Start Docker Desktop in Linux-container mode. In the Airflow UI, pause
   `publisher_intelligence_pipeline` and wait for any active run to finish.
   Pausing does not stop an active run. Keep it paused through the rebuild.
2. In the existing `.env`, set `SNOWFLAKE_ROLE=AIRFLOW_LOAD_ROLE`. Keep your
   account, bucket, and credentials. Copy `dbt_publisher_intel/profiles.yml.example`
   to `dbt_publisher_intel/profiles.yml` if the latter does not exist. If it already
   exists, compare it to the template and use the same service user, role, and
   keypair as the loader. Compose supplies the container key path.
3. Check the Snowflake grants below. Run only the required statements; there is
   no need to recreate your storage integration or rotate an existing key.
4. Rebuild and start the containers:

   ```bash
   docker compose up --build -d
   docker compose exec airflow-scheduler airflow dags list-import-errors
   docker compose exec airflow-scheduler dbt debug --project-dir /opt/airflow/dbt_publisher_intel --profiles-dir /opt/airflow/dbt_publisher_intel
   ```

5. Rebuild the models from the existing raw table:

   ```bash
   docker compose exec airflow-scheduler dbt build --full-refresh --project-dir /opt/airflow/dbt_publisher_intel --profiles-dir /opt/airflow/dbt_publisher_intel
   ```

   This recreates derived tables and consumes warehouse compute. It does not
   change S3 archives or delete raw rows. A refresh is required because new
   columns were added, daily-change definitions changed, and legacy snapshot
   dates now follow UTC `extracted_at` when available. Primary keys and fact-row
   counts may change as observations move to their actual dates. The fact model
   fails on schema changes to prevent silently running against the old layout.
   Legacy raw rows containing whole JSON arrays are unpacked in staging; no S3
   edits or raw-table deletions are needed.

6. Unpause the DAG and trigger one run in Airflow. Confirm all four tasks finish:
   `extract_youtube` → `stage_snowflake` → `source_freshness` → `dbt_build`.
   Check the extraction record count and loaded rows in the logs. New extractions
   populate publisher segments; old archives without segments remain
   `unclassified` until newer metadata is observed.
7. Run [analysis.sql](analysis.sql) in Snowsight. Save its results with the
   observation window and query time when reporting counts or analytical findings.

The first post-upgrade full refresh cannot recover unavailable statistics that
the old extractor already stored as zero. It also cannot create snapshots for
dates when no data was collected.

## Snowflake grants to check

As an administrator, apply these if your loader role lacks them. The external
stage uses `USAGE`; `READ` is an internal-stage privilege.

```sql
USE ROLE ACCOUNTADMIN;
GRANT ROLE AIRFLOW_LOAD_ROLE TO USER PUBLISHER_LOADER;
GRANT USAGE ON WAREHOUSE COMPUTE_WH TO ROLE AIRFLOW_LOAD_ROLE;
GRANT USAGE ON DATABASE PUBLISHER_DWH TO ROLE AIRFLOW_LOAD_ROLE;
GRANT USAGE ON SCHEMA PUBLISHER_DWH.RAW_INGEST TO ROLE AIRFLOW_LOAD_ROLE;
GRANT USAGE ON INTEGRATION S3_INTEGRATION_RAW TO ROLE AIRFLOW_LOAD_ROLE;
GRANT USAGE ON STAGE PUBLISHER_DWH.RAW_INGEST.STAGE_S3_RAW TO ROLE AIRFLOW_LOAD_ROLE;
GRANT USAGE ON FILE FORMAT PUBLISHER_DWH.RAW_INGEST.FF_JSON_GZIP TO ROLE AIRFLOW_LOAD_ROLE;
GRANT SELECT, INSERT ON TABLE PUBLISHER_DWH.RAW_INGEST.RAW_VIDEOS TO ROLE AIRFLOW_LOAD_ROLE;
```

dbt also needs ownership of the project's existing derived tables and views to
replace them. If those were originally built as `ACCOUNTADMIN`, review section 9
of [the setup SQL](../src/sql/01_snowflake_setup.sql) and transfer only the dedicated
project schemas and objects. Do not grant `ACCOUNTADMIN` to the runtime user.

Verify the existing integration before changing AWS configuration:

```sql
USE ROLE AIRFLOW_LOAD_ROLE;
LIST @PUBLISHER_DWH.RAW_INGEST.STAGE_S3_RAW;
```

**S3/IAM:** no bucket migration or archive rewrite is needed. If the existing stage
lists objects successfully and the extractor can write under `raw/`, keep those
permissions. The updated uploader uses conditional writes and no longer performs
an existence-check read. See [setup](setup.md) if access is missing.

## Retry and replay

- A task failure fails the DAG. Inspect its logs before clearing it. A failed
  `dbt_build` may leave updated models visible; wait for a successful build before
  refreshing reports.
- Retrying extraction creates another archive, since current API observations
  may have changed. Staging chooses the latest observation for each video/date.
- Retrying staging does not force previously loaded files to reload. Existing
  raw duplicates from earlier forced loads remain in the raw table; staging
  deduplicates them. No raw-table cleanup is required for correct derived grain.
- To load an existing archived partition, run the loader alone, replacing the
  example date with the date in the S3 path:

  ```bash
  docker compose exec airflow-scheduler python /opt/airflow/src/load/stage_snowflake.py --execution-date 2026-09-06
  ```

  Then run `dbt build`; use the full-refresh command above when replaying dates
  older than the fact model's two-day lookback. COPY load history expires; an
  old partition that loads no files and has no raw rows needs a separate recovery
  plan, such as loading archives into a separate recovery table. Do not turn on
  forced loading against the live raw table as a routine retry strategy.
- Passing an old `--execution-date` to the extractor only selects an S3 partition.
  The YouTube API returns current counters, so this cannot backfill historical
  statistics. Replaying S3 archives preserves the original observation times.

## Local checks

Use Python 3.11 for the pinned development dependencies:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m black --check src tests dags
python -m flake8 --config=.flake8 src tests dags
python -m sqlfluff lint dbt_publisher_intel/models dbt_publisher_intel/tests
```

When a restricted Windows environment cannot use pytest's default temporary
directory, use `python -m pytest --basetemp=.pytest_cache/local-tmp -q`.
SQL fixture tests execute the models' portable transformation logic in SQLite
with date/hash helper functions. They do not prove Snowflake VARIANT parsing,
COPY behavior, or merge execution. CI also parses the dbt project; warehouse
checks still require a real deployment.

CI also builds the Docker image and verifies its Airflow/dbt versions. Local
checks on an existing environment with different Python or dbt versions do not
replace that build or a live warehouse run.
