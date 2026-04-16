"""Tests for _extract_error_from_logs S3 range-read path."""

from io import BytesIO
from unittest.mock import MagicMock, patch
from uuid import uuid4

from botocore.exceptions import ClientError

from metta.app_backend.job_runner.event_processor import _extract_error_from_logs


def _mock_s3_response(body: str, content_range: str = "") -> dict:
    resp: dict = {"Body": BytesIO(body.encode("utf-8"))}
    if content_range:
        resp["ContentRange"] = content_range
    return resp


def _client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": ""}}, "GetObject")


@patch("metta.app_backend.job_runner.event_processor.get_dispatch_config")
@patch("metta.app_backend.job_runner.event_processor.get_s3_client")
class TestExtractErrorFromLogs:
    def test_returns_none_for_missing_log(self, mock_s3, mock_cfg) -> None:
        s3 = MagicMock()
        s3.get_object.side_effect = _client_error("NoSuchKey")
        mock_s3.return_value = s3
        mock_cfg.return_value = MagicMock(EVAL_S3_BUCKET="bucket")

        assert _extract_error_from_logs(uuid4()) is None

    def test_extracts_error_from_small_log(self, mock_s3, mock_cfg) -> None:
        """Small log (< 256 KiB) — S3 returns full object, Content-Range starts at byte 0."""
        logs = "INFO starting\nTraceback (most recent call last):\n  File 'x.py'\nRuntimeError: boom\n"
        s3 = MagicMock()
        s3.get_object.return_value = _mock_s3_response(logs, content_range="bytes 0-99/100")
        mock_s3.return_value = s3
        mock_cfg.return_value = MagicMock(EVAL_S3_BUCKET="bucket")

        result = _extract_error_from_logs(uuid4())

        assert result is not None
        assert "RuntimeError" in result

    def test_drops_truncated_first_line_on_partial_range(self, mock_s3, mock_cfg) -> None:
        """Partial range — first line is truncated and should be dropped."""
        # Simulate a suffix read that starts mid-line followed by real content
        logs = (
            "ncated garbage from previous line\n"
            "INFO normal line\n"
            "Traceback (most recent call last):\n"
            "  File 'x.py'\n"
            "ValueError: bad value\n"
        )
        s3 = MagicMock()
        # Content-Range starting at 50000 means we got a partial range
        s3.get_object.return_value = _mock_s3_response(logs, content_range="bytes 50000-51000/51001")
        mock_s3.return_value = s3
        mock_cfg.return_value = MagicMock(EVAL_S3_BUCKET="bucket")

        result = _extract_error_from_logs(uuid4())

        assert result is not None
        assert "ValueError" in result
        assert "ncated garbage" not in result

    def test_keeps_first_line_when_full_object_returned(self, mock_s3, mock_cfg) -> None:
        """Full object (Content-Range starts at 0) — first line should NOT be dropped."""
        logs = "Traceback (most recent call last):\n  File 'x.py'\nRuntimeError: first line matters\n"
        s3 = MagicMock()
        s3.get_object.return_value = _mock_s3_response(logs, content_range="bytes 0-80/81")
        mock_s3.return_value = s3
        mock_cfg.return_value = MagicMock(EVAL_S3_BUCKET="bucket")

        result = _extract_error_from_logs(uuid4())

        assert result is not None
        assert "Traceback" in result
        assert "RuntimeError" in result

    def test_keeps_first_line_when_no_content_range(self, mock_s3, mock_cfg) -> None:
        """No Content-Range header at all — treat as full object."""
        logs = "Traceback (most recent call last):\n  File 'x.py'\nValueError: no range header\n"
        s3 = MagicMock()
        s3.get_object.return_value = _mock_s3_response(logs)
        mock_s3.return_value = s3
        mock_cfg.return_value = MagicMock(EVAL_S3_BUCKET="bucket")

        result = _extract_error_from_logs(uuid4())

        assert result is not None
        assert "ValueError" in result

    def test_returns_none_for_empty_body(self, mock_s3, mock_cfg) -> None:
        s3 = MagicMock()
        s3.get_object.return_value = _mock_s3_response("")
        mock_s3.return_value = s3
        mock_cfg.return_value = MagicMock(EVAL_S3_BUCKET="bucket")

        assert _extract_error_from_logs(uuid4()) is None

    def test_uses_suffix_range_header(self, mock_s3, mock_cfg) -> None:
        """Verify we request a suffix range, not a positional one."""
        s3 = MagicMock()
        s3.get_object.return_value = _mock_s3_response("INFO nothing interesting\n")
        mock_s3.return_value = s3
        mock_cfg.return_value = MagicMock(EVAL_S3_BUCKET="bucket")

        _extract_error_from_logs(uuid4())

        call_kwargs = s3.get_object.call_args[1]
        assert call_kwargs["Range"] == "bytes=-262144"
