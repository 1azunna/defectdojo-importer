import json
from http_client import HttpClient
from models.engagement import Engagement
from .lookups import fetch_all_results, select_exact


class Engagements:

    def __init__(self, client: HttpClient):
        self.client = client
        self.logger = self.client.logger
        self.endpoint = self.client.url + "/api/v2/engagements/"

    def get(self, engagement: Engagement) -> int | None:
        """Fetch an engagement by name."""
        try:
            results = fetch_all_results(
                self.client,
                self.endpoint,
                params={
                    "name": engagement.name,
                    "product": engagement.product,
                    "status": engagement.status.value,
                },
            )
        except Exception as err:
            self.logger.error(
                f"An error occured while getting engagement for name {engagement.name}.",
                exc_info=True,
            )
            raise err
        result = select_exact(
            results, {"name": engagement.name}, self.logger, "engagement"
        )
        if result is None:
            self.logger.warning(f"Engagement not found for name {engagement.name}.")
            return None
        engagement_id = result["id"]
        self.logger.info(f"Engagement found, id: {engagement_id}")
        return engagement_id

    def create(self, engagement: Engagement) -> int:
        """Create an engagement."""
        response = self.client.request("POST", self.endpoint, data=engagement.to_json())
        try:
            engagement_data = json.loads(response)
            engagement_id = engagement_data["id"]
        except Exception as err:
            self.logger.error(
                f"An error occured while creating engagement for name {engagement.name}.",
                exc_info=True,
            )
            raise err
        self.logger.info(f"Engagement created, id: {engagement_id}")
        return engagement_id

    def get_or_create(self, engagement: Engagement) -> int:
        """Get or create an engagement."""
        engagement_id = self.get(engagement)
        if engagement_id is None:
            engagement_id = self.create(engagement)
        return engagement_id
