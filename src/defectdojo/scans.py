import json
from models.scan import Scan
from http_client import HttpClient


class Scans:
    """Manage scan import and re-import operations against DefectDojo API v2."""

    def __init__(self, client: HttpClient):
        self.client = client
        self.logger = self.client.logger
        self.headers = {**(self.client.headers or {})}
        if "Content-Type" in self.headers:
            self.headers["Content-Type"] = None

    @staticmethod
    def _parse_response(response: str, endpoint: str) -> dict:
        """Parse a JSON response string into a dictionary."""
        if not response or not response.strip():
            return {}
        try:
            data = json.loads(response)
        except json.JSONDecodeError as err:
            raise ValueError(f"Invalid JSON response from {endpoint}: {err}") from err
        return data if isinstance(data, dict) else {"response": data}

    def _log_summary(self, action: str, data: dict) -> None:
        """Log a concise summary of import/reimport response metadata."""
        test_id = data.get("test_id") if data.get("test_id") is not None else data.get("test")
        engagement_id = (
            data.get("engagement_id")
            if data.get("engagement_id") is not None
            else data.get("engagement")
        )
        product_id = (
            data.get("product_id") if data.get("product_id") is not None else data.get("product")
        )

        summary_parts = []
        if test_id is not None:
            summary_parts.append(f"test_id={test_id}")
        if engagement_id is not None:
            summary_parts.append(f"engagement_id={engagement_id}")
        if product_id is not None:
            summary_parts.append(f"product_id={product_id}")
        if data.get("statistics") is not None:
            summary_parts.append(f"statistics={json.dumps(data['statistics'])}")

        if summary_parts:
            self.logger.info("%s (%s)", action, ", ".join(summary_parts))
        else:
            self.logger.info("%s", action)

    def upload(self, scan: Scan, files: list) -> dict:
        """Import scan findings and return the parsed API response."""
        endpoint = self.client.url + "/api/v2/import-scan/"
        response = self.client.request(
            "POST", endpoint, data=scan.to_dict(), files=files, headers=self.headers
        )
        data = self._parse_response(response, endpoint)
        self._log_summary("Scan report imported successfully", data)
        return data

    def reupload(self, scan: Scan, files: list) -> dict:
        """Re-import scan findings and return the parsed API response."""
        endpoint = self.client.url + "/api/v2/reimport-scan/"
        response = self.client.request(
            "POST", endpoint, data=scan.to_dict(), files=files, headers=self.headers
        )
        data = self._parse_response(response, endpoint)
        statistics = data.get("statistics")
        # reimport-scan with auto_create_context creates a new test when none matches; the
        # response then has no "before" statistics.
        if isinstance(statistics, dict) and "after" in statistics and "before" not in statistics:
            self._log_summary("Scan report imported successfully into a new test", data)
        else:
            self._log_summary("Scan report re-imported successfully", data)
        return data
