"""Unit tests for Snowflake staging loader using mocked Snowflake connector."""

from unittest.mock import MagicMock, patch
import pytest
from src.load.stage_snowflake import SnowflakeStageLoader


@patch("src.load.stage_snowflake.snowflake.connector.connect")
def test_load_partition_success(mock_connect):
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [
        ("raw/entity=videos/date=2026-09-06/payload.json.gz", "LOADED", 6931, 6931)
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    mock_connect.return_value.__enter__.return_value = mock_conn

    fake_creds = {
        "account": "test_acc",
        "user": "test_user",
        "password": "test_password",
        "role": "ACCOUNTADMIN",
        "warehouse": "COMPUTE_WH",
        "database": "PUBLISHER_DWH",
        "schema": "RAW_INGEST",
    }

    loader = SnowflakeStageLoader(connection_params=fake_creds)
    result = loader.load_partition("2026-09-06")

    assert result["status"] == "SUCCESS"
    assert result["files_loaded"] == 1
    assert result["rows_loaded"] == 6931
    mock_cursor.execute.assert_called_once()
    assert "date=2026-09-06" in mock_cursor.execute.call_args[0][0]
    assert "FORCE = FALSE" in mock_cursor.execute.call_args[0][0]


@pytest.mark.parametrize(
    "execution_date", ["2026-9-6", "2026-02-30", "2026-09-06'; drop table x"]
)
@patch("src.load.stage_snowflake.snowflake.connector.connect")
def test_invalid_partition_is_rejected_before_connecting(mock_connect, execution_date):
    loader = SnowflakeStageLoader(connection_params={"database": "PUBLISHER_DWH"})
    with pytest.raises(ValueError):
        loader.load_partition(execution_date)
    mock_connect.assert_not_called()


@patch("src.load.stage_snowflake.snowflake.connector.connect")
def test_copy_no_files_summary_is_not_counted_as_a_file(mock_connect):
    connection = mock_connect.return_value.__enter__.return_value
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [("Copy executed with 0 files processed.",)]
    cursor.fetchone.return_value = (10,)
    loader = SnowflakeStageLoader(connection_params={"database": "PUBLISHER_DWH"})
    result = loader.load_partition("2026-09-06")
    assert result["files_loaded"] == result["rows_loaded"] == 0


@patch("src.load.stage_snowflake.snowflake.connector.connect")
def test_missing_partition_fails_instead_of_reporting_success(mock_connect):
    connection = mock_connect.return_value.__enter__.return_value
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [("Copy executed with 0 files processed.",)]
    cursor.fetchone.return_value = (0,)
    loader = SnowflakeStageLoader(connection_params={"database": "PUBLISHER_DWH"})
    with pytest.raises(ValueError, match="No loaded records"):
        loader.load_partition("2026-09-06")
