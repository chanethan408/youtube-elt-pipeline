FROM apache/airflow:2.9.3-python3.11

USER root

# Install system dependencies if required
RUN apt-get update && \
    apt-get install -y --no-install-recommends git gcc && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

USER airflow

# Copy and install python dependencies
COPY requirements.txt /requirements.txt
# Keep the image's async AWS client compatible with our boto3/botocore pins.
RUN pip install --no-cache-dir "apache-airflow==2.9.3" "aiobotocore==2.17.0" -r /requirements.txt && pip check
