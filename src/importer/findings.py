import logging
from http_client import HttpClient
from models.config import Config
from models.product import Product, ProductType
from models.engagement import Engagement
from models.tests import Test, TestType
from models.scan import Scan
from models.dtrack import Project, ProjectProperty
from models.common import ReimportConditions
from models.api_scan_configuration import ApiScanConfig
from models.exceptions import InvalidScanType, ConfigurationError
from defectdojo import DefectDojo
from integrations.dtrack import Dtrack
from common import utils

logger = logging.getLogger("defectdojo_importer")

TOOL_CONFIGURATION_DEPRECATION_WARNING = (
    "--tool-configuration-name / --tool-configuration-params (DD_TOOL_CONFIGURATION_NAME / "
    "DD_TOOL_CONFIGURATION_PARAMS) are deprecated: DefectDojo's /api/v2/tool_configurations/ "
    "and /api/v2/product_api_scan_configurations/ endpoints are deprecated and will be removed "
    "in DefectDojo 3.6.0. Migrate to DefectDojo Pro connectors. "
    "This option still works for now."
)

# Matches the target_end the importer uses when it creates engagements client-side
# (models.engagement.Engagement), so server-created engagements get the same end date.
SERVER_SIDE_ENGAGEMENT_END_DATE = "2999-12-31"


def server_side_ignored_settings(config: Config) -> list[str]:
    """Return configured options that only apply when the importer creates the context itself."""
    ignored = []
    if config.critical_product:
        ignored.append("--critical-product")
    if config.product_platform:
        ignored.append("--product-platform")
    return ignored


def validate_server_side_context(config: Config) -> None:
    """Refuse settings that server-side context mode cannot honour."""
    if config.reimport and config.reimport_condition != ReimportConditions.DEFAULT:
        raise ConfigurationError(
            f"--reimport-condition {config.reimport_condition.value} cannot be used with "
            "--server-side-context: in this mode DefectDojo matches the test only by engagement "
            "name, test title and scan type, so scans from different branches/commits/builds/PRs "
            "would fold into one test and may close each other's findings. Put the branch/PR in "
            "--engagement-name or --test-name and drop --reimport-condition, or turn the mode off."
        )


def import_findings_server_side(
    defectdojo: DefectDojo, config: Config, filename: str | None
) -> dict:
    """Import findings letting DefectDojo resolve the context by name (auto_create_context).

    No product type, product, engagement or test lookups happen client-side. The scan is sent
    to reimport-scan with names only: DefectDojo reimports into the latest test in the named
    engagement with the same test_title and scan_type, or, when there is none, creates the
    product type, product, engagement and test (server-side, under its own locks) and imports.
    This mirrors the client-side flow, which reimports into a matching test when one exists.
    """
    validate_server_side_context(config)
    ignored = server_side_ignored_settings(config)
    if ignored:
        logger.warning(
            "Server-side context mode: ignoring %s (DefectDojo creates the product type/product "
            "with its own defaults and does not accept these settings on import).",
            ", ".join(ignored),
        )

    files = utils.get_files(filename)
    scan = Scan(
        config.test_type_name,
        config.product_name,
        str(config.test_name),
        None,
        str(config.engagement_name),
        product_type_name=config.product_type_name,
        auto_create_context=True,
        engagement_end_date=SERVER_SIDE_ENGAGEMENT_END_DATE,
        push_to_jira=config.push_to_jira,
        active=config.active,
        verified=config.verified,
        close_old_findings=config.close_old_findings,
        minimum_severity=config.minimum_severity,
        build_id=config.build_id,
        commit_hash=config.commit_hash,
        branch_tag=config.branch_tag,
        source_code_management_uri=config.scm_uri,
    )
    return defectdojo.scans.reupload(scan, files)


def setup_product_engagement(defectdojo: DefectDojo, config: Config) -> dict:
    """Setup and validate engagement, product, test type, and API scan configuration."""

    # Get Product type and Product
    product_type = ProductType(
        config.product_type_name, critical_product=config.critical_product
    )
    product_type_id = defectdojo.product_types.get_or_create(product_type)
    product = Product(
        config.product_name, product_type_id, platform=config.product_platform
    )
    product_id = defectdojo.products.get_or_create(product)

    # Get Engagement
    engagement = Engagement(
        str(config.engagement_name),
        product_id,
        build_id=config.build_id,
        commit_hash=config.commit_hash,
        branch_tag=config.branch_tag,
    )
    engagement_id = defectdojo.engagements.get_or_create(engagement)

    return {
        "product_id": product_id,
        "product_type_id": product_type_id,
        "engagement_id": engagement_id,
    }


def setup_test(defectdojo: DefectDojo, config: Config, engagement_config: dict) -> dict:
    """Setup and validate test type and test."""

    test_type = TestType(
        str(config.test_type_name),
        static_tool=config.static_tool,
        dynamic_tool=config.dynamic_tool,
    )
    valid_test_type = defectdojo.test_types.get(test_type)

    if not valid_test_type:
        raise InvalidScanType(f"Test type '{config.test_type_name}' is not valid.")

    # Get Test
    test = Test(
        str(config.test_name),
        engagement_config["engagement_id"],
        valid_test_type,
        build_id=config.build_id,
        commit_hash=config.commit_hash,
        branch_tag=config.branch_tag,
    )
    test_metadata = {}
    if config.reimport:
        match config.reimport_condition:
            case ReimportConditions.PULL_REQUEST:
                pull_request_id = utils.get_pull_request_id()
                if pull_request_id:
                    test.tags.append(f"pull_request:{pull_request_id}")
            case ReimportConditions.BRANCH:
                test_metadata["branch_tag"] = config.branch_tag
            case ReimportConditions.COMMIT:
                test_metadata["commit_hash"] = config.commit_hash
            case ReimportConditions.BUILD:
                test_metadata["build_id"] = config.build_id
            case _:
                pass

    test_id = defectdojo.tests.get(test, test_metadata)

    return {
        "test_id": test_id,
        "test_type_id": valid_test_type,
    }


def import_findings(
    defectdojo: DefectDojo,
    config: Config,
    filename: str | None,
    test_config: dict,
    engagement_config: dict,
):
    """Import test findings into defectdojo API using the client."""

    files = utils.get_files(filename)
    api_scan_configuration = None
    if config.tool_configuration_name:
        logger.warning(TOOL_CONFIGURATION_DEPRECATION_WARNING)
        tool_configuration = defectdojo.tool_configurations.get(
            config.tool_configuration_name
        )
        if not tool_configuration:
            raise ConfigurationError(
                f"Tool configuration '{config.tool_configuration_name}' not found."
            )
        api_scan = ApiScanConfig(
            engagement_config["product_id"],
            tool_configuration,
            service_key_1=utils.get_service_keys(
                str(config.tool_configuration_params), 0
            ),
            service_key_2=utils.get_service_keys(
                str(config.tool_configuration_params), 1
            ),
            service_key_3=utils.get_service_keys(
                str(config.tool_configuration_params), 2
            ),
        )
        api_scan_configuration = (
            defectdojo.product_api_scan_configuration.get_or_create(api_scan)
        )

    scan = Scan(
        config.test_type_name,
        config.product_name,
        str(config.test_name),
        engagement_config["engagement_id"],
        str(config.engagement_name),
        test=test_config["test_id"],
        api_scan_configuration=api_scan_configuration,
        push_to_jira=config.push_to_jira,
        active=config.active,
        verified=config.verified,
        close_old_findings=config.close_old_findings,
        minimum_severity=config.minimum_severity,
        build_id=config.build_id,
        commit_hash=config.commit_hash,
        branch_tag=config.branch_tag,
        source_code_management_uri=config.scm_uri,
    )

    if test_config["test_id"] is None:
        defectdojo.scans.upload(scan, files)
    else:
        defectdojo.scans.reupload(scan, files)


def integration_findings(
    client: HttpClient, config: Config, engagement_id: int, type: str
):
    """Integrate external tool findings into defectdojo API."""

    match type:
        case "dtrack":
            dtrack = Dtrack(client, str(config.dtrack_api_key))
            integration_is_enabled = dtrack.get_integration()
            if not integration_is_enabled:
                client.logger.warning(
                    "Dependency Track - DefectDojo integration is not enabled. Attempting to enable it."
                )
                integration_is_enabled = dtrack.update_integration(config)

            if integration_is_enabled:
                dtrack_project = Project(
                    str(config.dtrack_project_name), str(config.dtrack_project_version)
                )
                dtrack_project_uuid = dtrack.get_project_uuid(dtrack_project)
                dtrack_project_properties = ProjectProperty(
                    dtrack_project_uuid,
                    engagement_id,
                    config.dtrack_reimport,
                    config.dtrack_reactivate,
                )
                dtrack.update_project_properties(dtrack_project_properties)

            else:
                client.logger.error(
                    "Skipping Dependency Track integration due to missing configuration."
                )
                return
