import json
from http_client import HttpClient


class Languages:
    """Manage language report import operations against DefectDojo API v2."""

    def __init__(self, client: HttpClient):
        self.client = client
        self.logger = self.client.logger
        self.headers = {**(self.client.headers or {})}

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

    def upload(self, product: int, files: list) -> dict:
        """Import a language and lines of code report and return the parsed API response."""
        endpoint = self.client.url + "/api/v2/import-languages/"
        headers = self.headers.copy()
        if "Content-Type" in headers:
            headers["Content-Type"] = None
        response = self.client.request(
            "POST",
            endpoint,
            data={"product": product},
            files=files,
            headers=headers,
        )
        data = self._parse_response(response, endpoint)

        test_id = data.get("test_id") if data.get("test_id") is not None else data.get("test")
        engagement_id = (
            data.get("engagement_id")
            if data.get("engagement_id") is not None
            else data.get("engagement")
        )
        product_id = data.get("product_id")
        if product_id is None:
            product_id = data.get("product")
        if product_id is None:
            product_id = product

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
            self.logger.info("Language report imported successfully (%s)", ", ".join(summary_parts))
        else:
            self.logger.info("Language report imported successfully")
        return data
