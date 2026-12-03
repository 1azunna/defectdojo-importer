import json
import pytest
from requests.exceptions import HTTPError
from defectdojo.languages import Languages


class TestLanguages:
    def test_upload_success_parses_and_logs_summary(self, mock_http_client):
        payload = {
            "product_id": 5,
            "statistics": {"files": 12},
        }
        mock_http_client.request.return_value = json.dumps(payload)
        languages = Languages(mock_http_client)

        result = languages.upload(product=5, files=[])

        assert result == payload
        mock_http_client.logger.info.assert_called_once()
        log_msg = (
            mock_http_client.logger.info.call_args[0][0]
            % mock_http_client.logger.info.call_args[0][1:]
        )
        assert "product_id=5" in log_msg
        assert "statistics=" in log_msg

    def test_upload_propagates_http_error(self, mock_http_client):
        mock_http_client.request.side_effect = HTTPError("Upload failed (413)")
        languages = Languages(mock_http_client)

        with pytest.raises(HTTPError, match="Upload failed \\(413\\)"):
            languages.upload(product=5, files=[])

    def test_upload_invalid_json_raises_value_error(self, mock_http_client):
        mock_http_client.request.return_value = "{broken"
        languages = Languages(mock_http_client)

        with pytest.raises(ValueError, match="Invalid JSON response"):
            languages.upload(product=5, files=[])

    def test_upload_empty_body_returns_empty_dict(self, mock_http_client):
        mock_http_client.request.return_value = ""
        languages = Languages(mock_http_client)

        result = languages.upload(product=5, files=[])

        assert result == {}
        log_msg = (
            mock_http_client.logger.info.call_args[0][0]
            % mock_http_client.logger.info.call_args[0][1:]
        )
        assert "product_id=5" in log_msg
