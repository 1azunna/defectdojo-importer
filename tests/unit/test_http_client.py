import logging
import responses
import pytest
from unittest.mock import MagicMock
from requests.exceptions import HTTPError
from src.http_client import HttpClient

default_headers = {
    "Content-Type": "application/text",
    "Accept": "application/text",
}
client = HttpClient("http://localhost", default_headers, False, MagicMock())
url = client.url


class TestHttpClient:
    def test_default_ssl_verify_is_true(self):
        default_client = HttpClient("https://localhost")
        assert default_client.ssl_verify is True

    @responses.activate
    def test_http_client_requests(self):
        responses.add(responses.GET, url=url, status=200)
        responses.add(responses.POST, url=url, status=200)
        responses.add(responses.PUT, url=url, status=200)
        responses.add(responses.PATCH, url=url, status=200)

        client.request("POST", url)
        client.request("GET", url)
        client.request("PATCH", url)
        client.request("PUT", url)

    @responses.activate
    def test_http_client_with_headers(self):
        responses.add(responses.GET, url=url, status=200)
        responses.add(responses.POST, url=url, status=200)
        responses.add(responses.PUT, url=url, status=200)
        responses.add(responses.PATCH, url=url, status=200)

        headers = {
            "X-API-Key": "my-api-key",
        }

        client.request("POST", url, headers=headers)

        # Assert that the X-API-Key header is present in the request
        for call in responses.calls:
            assert call.request.headers.get("X-API-Key") == "my-api-key"

    @responses.activate
    def test_http_client_http_error(self):
        responses.add(responses.GET, url=url, status=404)
        responses.add(responses.POST, url=url, status=404)
        responses.add(responses.PUT, url=url, status=404)
        responses.add(responses.PATCH, url=url, status=404)

        with pytest.raises(HTTPError):
            client.request("POST", url)

        with pytest.raises(HTTPError):
            client.request("GET", url)

        with pytest.raises(HTTPError):
            client.request("PATCH", url)

        with pytest.raises(HTTPError):
            client.request("PUT", url)

    def test_http_client_exception(self):
        with pytest.raises(Exception):
            client.request("POST", url)

        with pytest.raises(Exception):
            client.request("GET", url)

        with pytest.raises(Exception):
            client.request("PATCH", url)

        with pytest.raises(Exception):
            client.request("PUT", url)

    @responses.activate
    def test_http_client_401_error_message(self):
        responses.add(
            responses.POST,
            url=url,
            status=401,
            body='{"detail":"Password reset required"}',
        )

        with pytest.raises(HTTPError) as exc_info:
            client.request("POST", url)

        message = str(exc_info.value)
        assert "401" in message
        assert "invalid/expired" in message
        assert "password reset" in message
        assert "Password reset required" in message

    @responses.activate
    def test_http_client_403_error_message(self):
        responses.add(
            responses.GET,
            url=url,
            status=403,
            body='{"detail":"You do not have permission"}',
        )

        with pytest.raises(HTTPError) as exc_info:
            client.request("GET", url)

        message = str(exc_info.value)
        assert "403" in message
        assert "permission" in message.lower()
        assert "You do not have permission" in message

    @responses.activate
    def test_http_client_413_error_message(self):
        responses.add(
            responses.POST,
            url=url,
            status=413,
            body="Request Entity Too Large",
        )

        with pytest.raises(HTTPError) as exc_info:
            client.request("POST", url)

        message = str(exc_info.value)
        assert "report file too large for server upload limits" in message
        assert "Request Entity Too Large" in message

    @responses.activate
    def test_deprecation_warning_logged_once_per_endpoint(self, caplog):
        test_logger = logging.getLogger("test_http_client_deprecation")
        dep_client = HttpClient("http://localhost", default_headers, True, test_logger)
        endpoint_a = "http://localhost/api/v2/import-scan/"
        endpoint_b = "http://localhost/api/v2/reimport-scan/"

        responses.add(
            responses.POST,
            url=f"{endpoint_a}?foo=1",
            status=200,
            body="{}",
            headers={"X-Deprecated": "true", "X-End-Of-Life-Date": "2027-01-01"},
        )
        responses.add(
            responses.POST,
            url=f"{endpoint_a}?foo=2",
            status=200,
            body="{}",
            headers={"X-Deprecated": "true", "X-End-Of-Life-Date": "2027-01-01"},
        )
        responses.add(
            responses.POST,
            url=endpoint_b,
            status=200,
            body="{}",
            headers={"X-Deprecated": "true"},
        )

        with caplog.at_level(logging.WARNING, logger="test_http_client_deprecation"):
            dep_client.request("POST", f"{endpoint_a}?foo=1")
            dep_client.request("POST", f"{endpoint_a}?foo=2")
            dep_client.request("POST", endpoint_b)

        warnings = [r for r in caplog.records if r.levelname == "WARNING"]
        assert len(warnings) == 2
        assert endpoint_a in warnings[0].message
        assert "2027-01-01" in warnings[0].message
        assert endpoint_b in warnings[1].message

    @responses.activate
    def test_deprecation_false_does_not_warn(self, caplog):
        test_logger = logging.getLogger("test_http_client_no_deprecation")
        dep_client = HttpClient("http://localhost", default_headers, True, test_logger)
        responses.add(
            responses.GET,
            url=url,
            status=200,
            body="{}",
            headers={"X-Deprecated": "false"},
        )

        with caplog.at_level(logging.WARNING, logger="test_http_client_no_deprecation"):
            dep_client.request("GET", url)

        assert [r for r in caplog.records if r.levelname == "WARNING"] == []
