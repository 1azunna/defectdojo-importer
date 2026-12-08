import json
import pytest
from requests.exceptions import HTTPError
from defectdojo.scans import Scans
from models.scan import Scan


class TestScans:
    def _make_scan(self) -> Scan:
        return Scan(
            scan_type="Trivy Scan",
            product_name="Test Product",
            test_title="Test Title",
            engagement=10,
            engagement_name="CI/CD",
        )

    def test_upload_success_parses_and_logs_summary(self, mock_http_client):
        payload = {
            "test_id": 42,
            "engagement_id": 10,
            "product_id": 5,
            "statistics": {"after": {"total": 3}},
        }
        mock_http_client.request.return_value = json.dumps(payload)
        scans = Scans(mock_http_client)

        result = scans.upload(self._make_scan(), files=[])

        assert result == payload
        mock_http_client.logger.info.assert_called_once()
        log_msg = (
            mock_http_client.logger.info.call_args[0][0]
            % mock_http_client.logger.info.call_args[0][1:]
        )
        assert "test_id=42" in log_msg
        assert "engagement_id=10" in log_msg
        assert "product_id=5" in log_msg
        assert "statistics=" in log_msg

    def test_upload_success_without_statistics(self, mock_http_client):
        payload = {"test": 99, "engagement": 11, "product": 7}
        mock_http_client.request.return_value = json.dumps(payload)
        scans = Scans(mock_http_client)

        result = scans.upload(self._make_scan(), files=[])

        assert result == payload
        log_msg = (
            mock_http_client.logger.info.call_args[0][0]
            % mock_http_client.logger.info.call_args[0][1:]
        )
        assert "test_id=99" in log_msg
        assert "engagement_id=11" in log_msg
        assert "product_id=7" in log_msg
        assert "statistics=" not in log_msg

    def test_reupload_success_parses_and_logs_summary(self, mock_http_client):
        payload = {
            "test_id": 77,
            "engagement_id": 12,
            "product_id": 8,
            "statistics": {"delta": {"created": 1}},
        }
        mock_http_client.request.return_value = json.dumps(payload)
        scans = Scans(mock_http_client)

        result = scans.reupload(self._make_scan(), files=[])

        assert result == payload
        log_msg = (
            mock_http_client.logger.info.call_args[0][0]
            % mock_http_client.logger.info.call_args[0][1:]
        )
        assert "re-imported successfully" in log_msg
        assert "test_id=77" in log_msg
        assert "engagement_id=12" in log_msg
        assert "product_id=8" in log_msg

    def test_upload_propagates_http_error(self, mock_http_client):
        mock_http_client.request.side_effect = HTTPError("Upload failed (413)")
        scans = Scans(mock_http_client)

        with pytest.raises(HTTPError, match="Upload failed \\(413\\)"):
            scans.upload(self._make_scan(), files=[])

    def test_reupload_propagates_http_error(self, mock_http_client):
        mock_http_client.request.side_effect = HTTPError("Authentication failed (401)")
        scans = Scans(mock_http_client)

        with pytest.raises(HTTPError, match="Authentication failed \\(401\\)"):
            scans.reupload(self._make_scan(), files=[])

    def test_upload_invalid_json_raises_value_error(self, mock_http_client):
        mock_http_client.request.return_value = "not-json"
        scans = Scans(mock_http_client)

        with pytest.raises(ValueError, match="Invalid JSON response"):
            scans.upload(self._make_scan(), files=[])

    def test_upload_empty_body_returns_empty_dict(self, mock_http_client):
        mock_http_client.request.return_value = ""
        scans = Scans(mock_http_client)

        result = scans.upload(self._make_scan(), files=[])

        assert result == {}
        mock_http_client.logger.info.assert_called_once_with(
            "%s", "Scan report imported successfully"
        )


class TestReuploadNewTestMessage:
    """reimport-scan omits "before" statistics when it created a new test."""

    def _reupload_log(self, mock_http_client, body: dict) -> str:
        mock_http_client.request.return_value = json.dumps(body)
        scans = Scans(mock_http_client)
        scans.reupload(Scan("Snyk Scan", "P", "T", None, "E"), [])
        return mock_http_client.logger.info.call_args.args[1]

    def test_new_test_created(self, mock_http_client):
        message = self._reupload_log(mock_http_client, {"test_id": 1, "statistics": {"after": {}}})
        assert message == "Scan report imported successfully into a new test"

    def test_existing_test_reimported(self, mock_http_client):
        message = self._reupload_log(
            mock_http_client, {"test_id": 1, "statistics": {"before": {}, "after": {}}}
        )
        assert message == "Scan report re-imported successfully"
