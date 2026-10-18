"""Check extraction completeness and metadata without calling cloud services."""

import json
from unittest.mock import patch

import pytest

from src.main_extract import load_channels, run_pipeline


def write_config(tmp_path, channels):
    path = tmp_path / "channels.json"
    path.write_text(json.dumps({"channels": channels}))
    return str(path)


@pytest.mark.parametrize(
    "channels",
    [
        [],
        [{"name": "missing ID"}],
        [
            {"channel_id": "one"},
            {"channel_id": "one"},
        ],
    ],
)
def test_invalid_channel_configuration_fails(tmp_path, channels):
    with pytest.raises(ValueError):
        load_channels(write_config(tmp_path, channels))


@pytest.fixture
def extraction(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "testing")
    monkeypatch.setenv("S3_BUCKET_NAME", "test-bucket")
    config = write_config(
        tmp_path,
        [
            {
                "channel_id": "one",
                "name": "Channel",
                "topic": "boutique_technical",
            }
        ],
    )
    with patch("src.main_extract.YouTubeExtractor") as extractor, patch(
        "src.main_extract.S3RawStorage"
    ) as storage:
        yield config, extractor.return_value, storage.return_value


def test_empty_channel_result_fails_before_upload(extraction):
    config, extractor, storage = extraction
    extractor.paginate_playlist_video_ids.return_value = []
    with pytest.raises(ValueError, match="No observable videos"):
        run_pipeline("2026-09-01", config)
    storage.upload_raw_payload.assert_not_called()


def test_segments_are_preserved_without_relabeling_observation_date(extraction):
    config, extractor, storage = extraction
    extractor.paginate_playlist_video_ids.return_value = ["v1"]
    extractor.fetch_video_batch_details.return_value = [
        {
            "video_id": "v1",
            "snapshot_date": "2026-10-17",
        }
    ]
    storage.upload_raw_payload.return_value = {
        "uploaded": True,
        "s3_uri": "s3://test/archive",
    }
    run_pipeline("2026-09-01", config)
    records = storage.upload_raw_payload.call_args.kwargs["records"]
    assert records[0]["publisher_segment"] == "boutique_technical"
    assert records[0]["snapshot_date"] == "2026-10-17"
    assert storage.upload_raw_payload.call_args.kwargs["execution_date"] == "2026-09-01"


def test_channel_api_failure_does_not_upload_partial_run(extraction):
    config, extractor, storage = extraction
    extractor.get_uploads_playlist_id.side_effect = RuntimeError("API unavailable")
    with pytest.raises(RuntimeError, match="API unavailable"):
        run_pipeline("2026-09-01", config)
    storage.upload_raw_payload.assert_not_called()
