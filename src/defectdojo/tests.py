from models.tests import Test
from http_client import HttpClient
from .lookups import fetch_all_results, select_exact


class Tests:
    def __init__(self, client: HttpClient):
        self.client = client
        self.logger = self.client.logger
        self.endpoint = self.client.url + "/api/v2/tests/"

    def get(self, test: Test, metadata: dict = {}) -> int | None:
        """Get a test."""

        try:
            results = fetch_all_results(
                self.client,
                self.endpoint,
                params={
                    "title": test.title,
                    "engagement": test.engagement,
                    "test_type": test.test_type,
                    "tags__and": ",".join(test.tags),
                    **metadata,
                },
            )
        except Exception as err:
            self.logger.error(
                f"An error occured while getting test {test.title}.", exc_info=True
            )
            raise err
        result = select_exact(results, {"title": test.title}, self.logger, "test")
        if result is None:
            self.logger.warning(f"Test {test.title} not found. Will be created")
            return None
        test_id = result["id"]
        self.logger.info("Test found, id: %s", test_id)
        return test_id
