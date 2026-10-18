"""Unit tests for YouTube extractor using mocked Google API responses."""

from unittest.mock import MagicMock, patch
from datetime import datetime, timezone
import traceback

from googleapiclient.errors import HttpError
from httplib2 import Response
import pytest
from tenacity import wait_none

from src.extract.youtube_client import YouTubeExtractor, YouTubeExtractionError


@pytest.fixture
def mock_extractor():
    with patch("src.extract.youtube_client.build"):
        extractor = YouTubeExtractor(api_key="test_key")
        yield extractor, extractor.service


def test_get_uploads_playlist_id_success(mock_extractor):
    extractor, mock_service = mock_extractor
    mock_request = MagicMock()
    mock_request.execute.return_value = {
        "items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU_12345"}}}]
    }
    mock_service.channels().list.return_value = mock_request

    playlist_id = extractor.get_uploads_playlist_id("UC_test")
    assert playlist_id == "UU_12345"


def test_get_uploads_playlist_id_not_found(mock_extractor):
    extractor, mock_service = mock_extractor
    mock_request = MagicMock()
    mock_request.execute.return_value = {"items": []}
    mock_service.channels().list.return_value = mock_request

    with pytest.raises(YouTubeExtractionError):
        extractor.get_uploads_playlist_id("UC_nonexistent")


def test_paginate_playlist_video_ids(mock_extractor):
    extractor, mock_service = mock_extractor
    req1 = MagicMock()
    req1.execute.return_value = {
        "items": [{"contentDetails": {"videoId": "v1"}}],
        "nextPageToken": "token2",
    }
    req2 = MagicMock()
    req2.execute.return_value = {
        "items": [{"contentDetails": {"videoId": "v2"}}],
    }
    mock_service.playlistItems().list.side_effect = [req1, req2]

    ids = list(extractor.paginate_playlist_video_ids("UU_12345"))
    assert ids == ["v1", "v2"]


def test_fetch_video_batch_details(mock_extractor):
    extractor, mock_service = mock_extractor
    mock_request = MagicMock()
    mock_request.execute.return_value = {
        "items": [
            {
                "id": "vid_1",
                "snippet": {
                    "channelId": "ch_1",
                    "channelTitle": "Tech Channel",
                    "title": "Pipeline Architecture",
                    "description": "Building ELT",
                    "publishedAt": "2026-09-01T12:00:00Z",
                },
                "statistics": {
                    "viewCount": "100",
                    "likeCount": "10",
                    "commentCount": "2",
                },
                "topicDetails": {"topicCategories": []},
            }
        ]
    }
    mock_service.videos().list.return_value = mock_request

    before = datetime.now(timezone.utc)
    records = extractor.fetch_video_batch_details(["vid_1"])
    after = datetime.now(timezone.utc)
    assert len(records) == 1
    assert records[0]["video_id"] == "vid_1"
    assert records[0]["view_count"] == 100
    assert "extracted_at" in records[0]
    observed_at = datetime.fromisoformat(records[0]["extracted_at"])
    assert before <= observed_at <= after
    assert records[0]["snapshot_date"] == observed_at.date().isoformat()


def test_unavailable_statistics_remain_unknown(mock_extractor):
    extractor, service = mock_extractor
    service.videos().list.return_value.execute.return_value = {
        "items": [{"id": "v1", "snippet": {}, "statistics": {}}]
    }
    record = extractor.fetch_video_batch_details(["v1"])[0]
    assert record["view_count"] is None
    assert record["like_count"] is None
    assert record["comment_count"] is None


@pytest.mark.parametrize(
    "method,args,resource",
    [
        ("get_uploads_playlist_id", ("channel",), "channels"),
        ("_fetch_playlist_page", ("playlist",), "playlistItems"),
        ("fetch_video_batch_details", (["v1"],), "videos"),
    ],
)
def test_api_failure_redacts_key_after_retries(
    mock_extractor, monkeypatch, caplog, method, args, resource
):
    extractor, service = mock_extractor
    secret = "audit-dummy-api-key"
    error = HttpError(
        Response({"status": "403", "reason": "Forbidden"}),
        ('{"error":{"message":"' + secret + '"}}').encode(),
        uri=f"https://youtube.googleapis.com/youtube/v3/{resource}?key={secret}",
    )
    request = getattr(service, resource)().list.return_value
    request.execute.side_effect = error
    # The safe boundary must remain outside retries so failures still retry.
    retrying = getattr(YouTubeExtractor, method).__wrapped__.retry
    monkeypatch.setattr(retrying, "wait", wait_none())
    with pytest.raises(YouTubeExtractionError, match="HTTP 403") as caught:
        getattr(extractor, method)(*args)
    assert request.execute.call_count == 5
    rendered = "".join(traceback.format_exception(caught.value))
    assert secret not in rendered + caplog.text + str(caught.value)
    assert "youtube.googleapis.com" not in rendered + caplog.text


def test_discovery_failure_does_not_expose_key():
    secret = "audit-secret"
    error = HttpError(
        Response({"status": "400", "reason": "Bad Request"}),
        b'{"error":{"message":"audit-secret"}}',
        uri="https://example.test/discovery?key=audit-secret",
    )
    with patch("src.extract.youtube_client.build", side_effect=error):
        with pytest.raises(YouTubeExtractionError, match="HTTP 400") as caught:
            YouTubeExtractor(api_key=secret)
    assert "audit-secret" not in "".join(traceback.format_exception(caught.value))
