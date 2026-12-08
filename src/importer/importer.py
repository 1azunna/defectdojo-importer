import logging
import sys
from arguments import main_parser
from defectdojo import DefectDojo
from http_client import HttpClient
from models.exceptions import ConfigurationError
from .findings import (
    setup_product_engagement,
    setup_test,
    import_findings,
    import_findings_server_side,
    integration_findings,
)
from .languages import import_languages
from .validations import validate_config

LOGGER_NAME = "defectdojo_importer"
logging.basicConfig(format="%(levelname)s - %(message)s")
logger = logging.getLogger(LOGGER_NAME)
logger.setLevel(logging.INFO)
logger.propagate = True


def use_server_side_context(config, parsed_args) -> bool:
    """Server-side context applies to findings imports without a tool configuration only."""
    if not getattr(config, "server_side_context", False):
        return False
    if (
        parsed_args.sub_command != "integration"
        and parsed_args.import_type == "findings"
        and not config.tool_configuration_name
    ):
        return True
    logger.warning(
        "--server-side-context only applies to findings imports without a tool configuration; "
        "resolving the product and engagement client-side for this run."
    )
    return False


class Importer:
    """CLI runner for importing findings and languages into DefectDojo."""

    @staticmethod
    def run(args: list[str]):
        """Parse CLI arguments, configure clients, and execute the requested import."""
        if len(args) == 0:
            main_parser().print_help()
            sys.exit(0)
        parsed_args = main_parser().parse_args(args)
        try:
            config = validate_config(parsed_args)
        except ConfigurationError as e:
            main_parser().print_help()
            logger.error("Configuration error: %s", e)
            sys.exit(1)

        logger.setLevel(logging.DEBUG if config.debug else logging.INFO)
        ssl_verify = not parsed_args.insecure
        if not ssl_verify:
            logger.warning(
                "TLS certificate verification is disabled (--insecure); "
                "connections are not verified."
            )

        try:
            client = HttpClient(config.api_url, ssl_verify=ssl_verify, logger=logger)
            defectdojo = DefectDojo(client, config.api_key)
            if use_server_side_context(config, parsed_args):
                import_findings_server_side(defectdojo, config, parsed_args.file)
                return
            engagement_config = setup_product_engagement(defectdojo, config)

            if parsed_args.sub_command == "integration":
                match parsed_args.integration_type:
                    case "dtrack":
                        client = HttpClient(
                            str(config.dtrack_api_url),
                            ssl_verify=ssl_verify,
                            logger=logger,
                        )
                integration_findings(
                    client,
                    config,
                    engagement_config["engagement_id"],
                    parsed_args.integration_type,
                )

            elif parsed_args.import_type == "findings":
                test_config = setup_test(defectdojo, config, engagement_config)
                import_findings(
                    defectdojo, config, parsed_args.file, test_config, engagement_config
                )
            elif parsed_args.import_type == "languages":
                import_languages(
                    defectdojo, config, engagement_config["product_id"], str(parsed_args.file)
                )
        except Exception as err:
            error_message = " ".join(str(err).split()) or err.__class__.__name__
            logger.error("%s", error_message, exc_info=config.debug or None)
            sys.exit(1)
