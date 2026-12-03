import logging
from logging import Logger
from urllib.parse import urlsplit, urlunsplit
import requests
from requests.exceptions import HTTPError
from urllib3.exceptions import InsecureRequestWarning
from urllib3 import disable_warnings

# Disable SSL Warnings
disable_warnings(InsecureRequestWarning)

MAX_ERROR_BODY_LENGTH = 500

HTTP_STATUS_MESSAGES = {
    401: (
        "Authentication failed (401): API token is invalid/expired or "
        "account requires password reset"
    ),
    403: "Authorization failed (403): insufficient permissions for this endpoint",
    413: "Upload failed (413): report file too large for server upload limits",
}


class HttpClient:
    """This class handles http requests"""

    def __init__(
        self,
        url: str,
        headers: dict | None = None,
        ssl_verify: bool = True,
        logger: Logger | None = None,
    ):
        self.url = url
        self.headers = headers
        self.ssl_verify = ssl_verify
        self.logger = logger if logger is not None else logging.getLogger(__name__)
        self._warned_deprecated_endpoints: set[str] = set()

    def _check_deprecation(self, url: str, response: requests.Response) -> None:
        """Log a deprecation warning once per endpoint when X-Deprecated is present."""
        deprecated = response.headers.get("X-Deprecated")
        if deprecated is None or str(deprecated).strip().lower() in ("false", "0"):
            return

        parts = urlsplit(url)
        endpoint_key = (
            urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            if parts.scheme and parts.netloc
            else parts.path or url
        )
        if endpoint_key in self._warned_deprecated_endpoints:
            return
        self._warned_deprecated_endpoints.add(endpoint_key)

        eol_date = response.headers.get("X-End-Of-Life-Date")
        if eol_date:
            self.logger.warning(
                "Endpoint %s is deprecated (X-Deprecated: %s; X-End-Of-Life-Date: %s).",
                endpoint_key,
                deprecated,
                eol_date,
            )
        else:
            self.logger.warning(
                "Endpoint %s is deprecated (X-Deprecated: %s).",
                endpoint_key,
                deprecated,
            )

    @staticmethod
    def _format_http_error(http_err: HTTPError, response: requests.Response) -> str:
        """Build a descriptive error message for HTTP status failures."""
        body = " ".join((response.text or "").split())
        if len(body) > MAX_ERROR_BODY_LENGTH:
            body = f"{body[: MAX_ERROR_BODY_LENGTH - 3]}..."
        base_message = HTTP_STATUS_MESSAGES.get(response.status_code, str(http_err))
        if body:
            return f"{base_message} - Server response: {body}"
        return base_message

    def request(self, method: str, url: str, **kwargs) -> str:
        """Handle HTTP requests for different methods."""
        headers = {**(self.headers or {}), **(kwargs.pop("headers", {}) or {})}
        headers = {k: v for k, v in headers.items() if v is not None}

        # Set default timeout based on method
        timeout = 300 if method.upper() == "POST" else 120
        if "timeout" not in kwargs:
            kwargs["timeout"] = timeout

        try:
            response = requests.request(
                method, url, headers=headers, verify=self.ssl_verify, **kwargs
            )
            self._check_deprecation(url, response)
            response.raise_for_status()
        except HTTPError as http_err:
            message = self._format_http_error(http_err, response)
            self.logger.debug("%s", message)
            raise HTTPError(message, request=http_err.request, response=response) from http_err
        except Exception as err:
            self.logger.debug("Could not make request: %s", err)
            raise
        self.logger.debug(response.text)
        return response.text
