# Setup

Use Docker Desktop with Linux containers and Docker Compose. The image supplies
Python 3.11, Airflow 2.9.3, and dbt 1.7; host Python is optional. Local development
uses Python 3.11 (`python -m pip install -r requirements-dev.txt`).

## 1. Local configuration

```bash
git clone https://github.com/chanethan408/publisher-intelligence-pipeline.git
cd publisher-intelligence-pipeline
cp .env.example .env
cp dbt_publisher_intel/profiles.yml.example dbt_publisher_intel/profiles.yml
```

In PowerShell, use `Copy-Item` in place of `cp` if needed. Fill in `.env` with a
YouTube API key, AWS credentials, the S3 bucket, and Snowflake account identifier.
Use `SNOWFLAKE_ROLE=AIRFLOW_LOAD_ROLE`. Temporary AWS credentials also need
`AWS_SESSION_TOKEN` in `.env`.

Generate a keypair if you do not already have one:

```bash
openssl genrsa -out snowflake_key.pem 2048
openssl pkcs8 -topk8 -inform PEM -in snowflake_key.pem -out snowflake_key.p8 -nocrypt
openssl rsa -in snowflake_key.p8 -pubout -out snowflake_key.pub
```

The container mounts `snowflake_key.p8` read-only. The Python loader and dbt use
that same key. Keep the existing key when upgrading an existing installation.

## 2. S3 and IAM

Create the bucket in `AWS_REGION`. The Python extractor's AWS identity needs
`s3:PutObject` for `arn:aws:s3:::<bucket>/raw/*`. The uploader sends a conditional
write to refuse overwriting an existing object. It does not require `s3:GetObject`
for a pre-upload existence check.

Create an IAM role named `snowflake_s3_ingest_role` with this permissions policy,
replacing `<bucket>`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": "arn:aws:s3:::<bucket>",
      "Condition": {"StringLike": {"s3:prefix": ["raw/*"]}}
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetBucketLocation"],
      "Resource": "arn:aws:s3:::<bucket>"
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:GetObjectVersion"],
      "Resource": "arn:aws:s3:::<bucket>/raw/*"
    }
  ]
}
```

Use an initial trust policy that allows your AWS account to assume the role while
creating it. Replace that trust with the Snowflake principal and external ID in
the next step. If the bucket uses a customer-managed KMS key, also grant the
writer encrypt permissions and the reader decrypt permissions on that key.

## 3. Snowflake

Open [01_snowflake_setup.sql](../src/sql/01_snowflake_setup.sql) in Snowsight as an
administrator. Replace the AWS account ID, bucket name, and RSA public-key body
(without the PEM header, footer, or line breaks). The script provisions
`PUBLISHER_DWH`, `COMPUTE_WH`, the schemas, integration, stage, and loader role.
Changing the database name requires updating the DDL and `SNOWFLAKE_DATABASE`.

After creating the storage integration, run:

```sql
DESC INTEGRATION S3_INTEGRATION_RAW;
```

Use `STORAGE_AWS_IAM_USER_ARN` and `STORAGE_AWS_EXTERNAL_ID` from that result to
replace the IAM role's trust policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"AWS": "<STORAGE_AWS_IAM_USER_ARN>"},
    "Action": "sts:AssumeRole",
    "Condition": {"StringEquals": {"sts:ExternalId": "<STORAGE_AWS_EXTERNAL_ID>"}}
  }]
}
```

Finish the remaining DDL and verify access:

```sql
USE ROLE AIRFLOW_LOAD_ROLE;
LIST @PUBLISHER_DWH.RAW_INGEST.STAGE_S3_RAW;
```

An empty listing is valid for a new bucket. An authorization error needs fixing
before starting extraction. `CREATE ... IF NOT EXISTS` does not update an
existing user's key or type; use `ALTER USER` if intentionally changing either.
The schema ownership grants are intended for this project's dedicated schemas.

See Snowflake's [storage integration instructions](https://docs.snowflake.com/en/user-guide/data-load-s3-config-storage-integration)
for IAM configuration details.

## 4. Start and verify

```bash
docker compose up --build -d
docker compose exec airflow-scheduler dbt debug --project-dir /opt/airflow/dbt_publisher_intel --profiles-dir /opt/airflow/dbt_publisher_intel
docker compose exec airflow-scheduler airflow dags list-import-errors
```

Open <http://localhost:8080> with `admin` / `admin`. Unpause and trigger
`publisher_intelligence_pipeline`. This Compose stack uses local development
credentials and binds the UI to localhost.

For an existing deployment, follow [the upgrade steps](operations.md) before
resuming scheduled runs.
