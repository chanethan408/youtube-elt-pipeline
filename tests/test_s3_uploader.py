from unittest.mock import MagicMock
from botocore.exceptions import ClientError
from botocore.stub import ANY, Stubber
import boto3
import gzip
import json
import pytest
from src.extract.s3_uploader import S3RawStorage, S3UploadError


def test_generate_s3_key_format():
    key = S3RawStorage.generate_s3_key("2026-09-06", 1725638400)
    assert key == "raw/entity=videos/date=2026-09-06/payload_1725638400.json.gz"


def test_upload_raw_payload_success():
    mock_s3 = MagicMock()

    storage = S3RawStorage(bucket_name="test-bucket", client=mock_s3)
    sample_records = [{"video_id": "v1", "views": 100}]

    result = storage.upload_raw_payload(sample_records, execution_date="2026-09-06")

    assert result["uploaded"] is True
    assert result["records_count"] == 1
    assert "s3://test-bucket/raw/entity=videos/date=2026-09-06/" in result["s3_uri"]

    mock_s3.put_object.assert_called_once()
    call_args = mock_s3.put_object.call_args[1]
    assert call_args["Bucket"] == "test-bucket"
    assert call_args["ContentEncoding"] == "gzip"
    assert call_args["IfNoneMatch"] == "*"
    mock_s3.head_object.assert_not_called()

    decompressed = gzip.decompress(call_args["Body"]).decode("utf-8")
    assert json.loads(decompressed) == sample_records


def test_upload_empty_payload_skips():
    mock_s3 = MagicMock()
    storage = S3RawStorage(bucket_name="test-bucket", client=mock_s3)
    result = storage.upload_raw_payload([], execution_date="2026-09-06")

    assert result["uploaded"] is False
    assert result["records"] == 0
    mock_s3.put_object.assert_not_called()


def test_upload_existing_file_raises_immutability_error():
    mock_s3 = MagicMock()
    mock_s3.put_object.side_effect = ClientError(
        {"Error": {"Code": "PreconditionFailed"}}, "PutObject"
    )

    storage = S3RawStorage(bucket_name="test-bucket", client=mock_s3)
    sample_records = [{"video_id": "v1"}]

    with pytest.raises(S3UploadError, match="already exists. Overwrites prohibited."):
        storage.upload_raw_payload(sample_records, execution_date="2026-09-06")


def test_conditional_write_is_supported_by_real_sdk():
    client = boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
    )
    storage = S3RawStorage(bucket_name="test-bucket", client=client)
    expected = {
        "Bucket": "test-bucket",
        "Key": ANY,
        "Body": ANY,
        "IfNoneMatch": "*",
        "ContentType": "application/json",
        "ContentEncoding": "gzip",
        "Metadata": ANY,
    }
    with Stubber(client) as stubber:
        stubber.add_response("put_object", {"ETag": '"test"'}, expected)
        result = storage.upload_raw_payload([{"video_id": "v1"}], "2026-09-06")
        assert result["uploaded"]
        stubber.assert_no_pending_responses()
