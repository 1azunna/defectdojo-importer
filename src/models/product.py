import json
from dataclasses import dataclass, field, asdict

# Valid Product.platform slugs. Product.platform is a slug FK whose values come from
# core DefectDojo (migration 0297).
VALID_PRODUCT_PLATFORMS = ("web service", "web", "mobile", "desktop", "iot")


@dataclass
class Product:
    """Product payload for the DefectDojo /api/v2/products/ endpoint."""

    name: str
    prod_type: int
    tags: list[str] = field(default_factory=lambda: ["defectdojo-importer"])
    enable_full_risk_acceptance: bool = True
    enable_simple_risk_acceptance: bool = True
    description: str = "Created by Defectdojo Importer"
    platform: str | None = None

    def to_dict(self):
        """Return the payload as a dict, omitting unset (None) fields."""
        return dict((x, y) for x, y in asdict(self).items() if y is not None)

    def to_json(self):
        """Return the payload serialized as JSON."""
        return json.dumps(self.to_dict())


@dataclass
class ProductType:
    """Product type payload for the DefectDojo /api/v2/product_types/ endpoint."""

    name: str
    description: str = "Created by Defectdojo Importer"
    critical_product: bool = False
    key_product: bool = True

    def to_dict(self):
        """Return the payload as a dict, omitting unset (None) fields."""
        return dict((x, y) for x, y in asdict(self).items() if y is not None)

    def to_json(self):
        """Return the payload serialized as JSON."""
        return json.dumps(self.to_dict())
