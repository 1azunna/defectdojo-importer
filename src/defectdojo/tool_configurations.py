from http_client import HttpClient
from .lookups import fetch_all_results, select_exact


class ToolConfigurations:

    def __init__(self, client: HttpClient):
        self.client = client
        self.logger = self.client.logger
        self.endpoint = self.client.url + "/api/v2/tool_configurations/"

    def get(self, name: str) -> int | None:
        """Fetch tool configuration details by name."""

        try:
            results = fetch_all_results(
                self.client, self.endpoint, params={"name": name}
            )
        except Exception as err:
            self.logger.error(
                f"An error occured while getting tool configuration details for {name}.",
                exc_info=True,
            )
            raise err
        result = select_exact(
            results, {"name": name}, self.logger, "tool configuration"
        )
        if result is None:
            self.logger.warning("Tool configuration %s not found", name)
            return None
        tool_config_id = result["id"]
        self.logger.info("Tool configuration found, id: %s", tool_config_id)
        return tool_config_id
