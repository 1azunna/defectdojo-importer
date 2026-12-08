import logging
from argparse import Namespace
from config import env_config
from models.config import Config
from models.common import SeverityLevel, ReimportConditions
from models.exceptions import ConfigurationError
from models.product import VALID_PRODUCT_PLATFORMS
from common.utils import get_branch_tag, get_build_id, get_commit_hash, get_scm_uri

logger = logging.getLogger("defectdojo_importer")


_TRUE_VALUES = {"true", "1", "yes", "y", "on"}
_FALSE_VALUES = {"false", "0", "no", "n", "off"}


def parse_optional_bool(value, name: str) -> bool | None:
    """Parse a bool from CLI/env input. Returns None when the value is unset."""
    if value is None or isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text == "":
        return None
    if text in _TRUE_VALUES:
        return True
    if text in _FALSE_VALUES:
        return False
    raise ConfigurationError(f"Invalid boolean value for {name}: '{value}'. Use true or false.")


def get_bool(config: dict, key: str, default: bool = False) -> bool:
    """Strictly parse a boolean config value, returning ``default`` when unset or empty."""
    value = parse_optional_bool(config.get(key), key)
    return default if value is None else value


def validate_product_platform(platform) -> str | None:
    """Validate the product platform against DefectDojo's allowed platform slugs."""
    if platform is None or str(platform).strip() == "":
        return None
    normalized = str(platform).strip().lower()
    if normalized not in VALID_PRODUCT_PLATFORMS:
        allowed = ", ".join(f"'{p}'" for p in VALID_PRODUCT_PLATFORMS)
        raise ConfigurationError(
            f"Invalid product platform '{platform}'. Allowed values are: {allowed}."
        )
    return normalized


def validate_config(args: Namespace) -> Config:

    merged_config = env_config(args)
    # merged_config_output = {key: value for key, value in merged_config.items() if key not in ["api_key", "dtrack_api_key"]}

    if not merged_config.get("api_url"):
        raise ConfigurationError("DefectDojo API URL is required.")
    if not merged_config.get("api_key"):
        raise ConfigurationError("DefectDojo API Key is required.")
    if not merged_config.get("product_name"):
        raise ConfigurationError("Product name is required.")
    if not merged_config.get("product_type_name"):
        raise ConfigurationError("Product type name is required.")
    if not merged_config.get("test_type_name"):
        raise ConfigurationError("Test type name is required.")

    config_obj = Config(
        api_url=str(merged_config.get("api_url")),
        api_key=str(merged_config.get("api_key")),
        product_name=str(merged_config.get("product_name")),
        product_type_name=str(merged_config.get("product_type_name")),
        engagement_name=merged_config.get("engagement_name", "CI/CD Engagement"),
        critical_product=get_bool(merged_config, "critical_product"),
        product_platform=validate_product_platform(merged_config.get("product_platform")),
        test_name=merged_config.get("test_name"),
        test_type_name=str(merged_config.get("test_type_name")),
        tool_configuration_name=merged_config.get("tool_configuration_name"),
        tool_configuration_params=merged_config.get("tool_configuration_params"),
        static_tool=get_bool(merged_config, "static_tool"),
        dynamic_tool=get_bool(merged_config, "dynamic_tool"),
        minimum_severity=SeverityLevel(merged_config.get("minimum_severity", "Info")),
        push_to_jira=get_bool(merged_config, "push_to_jira"),
        close_old_findings=get_bool(merged_config, "close_old_findings", default=True),
        build_id=merged_config.get("build_id", get_build_id()),
        commit_hash=merged_config.get("commit_hash", get_commit_hash()),
        branch_tag=merged_config.get("branch_tag", get_branch_tag()),
        scm_uri=merged_config.get("scm_uri", get_scm_uri()),
        reimport=get_bool(merged_config, "reimport"),
        reimport_condition=ReimportConditions(merged_config.get("reimport_condition", "default")),
        debug=get_bool(merged_config, "debug"),
        dtrack_api_url=merged_config.get("dtrack_api_url"),
        dtrack_api_key=merged_config.get("dtrack_api_key"),
        dtrack_project_name=merged_config.get("dtrack_project_name"),
        dtrack_project_version=merged_config.get("dtrack_project_version"),
        dtrack_reimport=get_bool(merged_config, "dtrack_reimport"),
        dtrack_reactivate=get_bool(merged_config, "dtrack_reactivate"),
        active=parse_optional_bool(merged_config.get("active"), "active"),
        verified=parse_optional_bool(merged_config.get("verified"), "verified"),
        server_side_context=get_bool(merged_config, "server_side_context"),
    )

    config_obj.test_name = config_obj.test_name or config_obj.test_type_name

    if config_obj.debug:
        logger.setLevel(logging.DEBUG)

    if args.sub_command == "integration":

        match args.integration_type:
            case "dtrack":
                if not config_obj.dtrack_api_url:
                    raise ConfigurationError("Dependency Track API URL is required.")
                if not config_obj.dtrack_api_key:
                    raise ConfigurationError("Dependency Track API Key is required.")

                if not config_obj.dtrack_project_name:
                    logger.warning(
                        "If --dtrack-project-name or DD_DTRACK_PROJECT_NAME is not explicitly set, there may be errors."
                    )
                    config_obj.dtrack_project_name = config_obj.product_name
                if not config_obj.dtrack_project_version:
                    logger.warning(
                        "If --dtrack-project-version or DD_DTRACK_PROJECT_VERSION is not explicitly set, there may be errors."
                    )
                    config_obj.dtrack_project_version = config_obj.branch_tag or config_obj.build_id

    elif config_obj.tool_configuration_name:
        if not config_obj.tool_configuration_params:
            raise ConfigurationError(
                "Tool configuration parameters are required for the specified tool configuration."
            )
    elif not args.file:
        raise ConfigurationError("File is required for import.")

    logger.info(config_obj.to_json())
    return config_obj
