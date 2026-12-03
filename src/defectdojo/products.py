import json
from http_client import HttpClient
from models.exceptions import DefectDojoApiError
from models.product import Product
from .lookups import fetch_all_results, select_exact


class Products:

    def __init__(self, client: HttpClient):
        self.client = client
        self.logger = self.client.logger
        self.endpoint = self.client.url + "/api/v2/products/"

    def get(self, product: Product) -> int | None:
        """Fetch a product by its exact (case-sensitive) name."""
        try:
            results = fetch_all_results(
                self.client, self.endpoint, params={"name_exact": product.name}
            )
        except Exception as err:
            self.logger.error(
                f"An error occured while getting product for name {product.name}.",
                exc_info=True,
            )
            raise err
        result = select_exact(results, {"name": product.name}, self.logger, "product")
        if result is None:
            self.logger.warning(f"Product not found for name {product.name}.")
            return None
        product_id = result["id"]
        self.logger.info("Product found, id: %s", product_id)
        return product_id

    def create(self, product: Product) -> int:
        """Create a product."""
        response = self.client.request("POST", self.endpoint, data=product.to_json())
        try:
            product_data = json.loads(response)
            product_id = product_data["id"]
        except Exception as err:
            self.logger.error(
                f"An error occured while creating product for name {product.name}.",
                exc_info=True,
            )
            raise DefectDojoApiError(
                f"Failed to create product '{product.name}': unexpected API response."
            ) from err
        self.logger.info(f"Product created, id: {product_id}")
        return product_id

    def get_or_create(self, product: Product) -> int:
        """Get or create a product."""
        product_id = self.get(product)
        if product_id is None:
            product_id = self.create(product)
        return product_id
