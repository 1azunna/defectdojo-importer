import logging
import sys
from importer import Importer

logger = logging.getLogger("defectdojo_importer")


def main():
    """Entry point for the DefectDojo Importer CLI."""
    try:
        Importer.run(sys.argv[1:])
    except Exception as err:
        debug = logger.isEnabledFor(logging.DEBUG) or any(
            arg in ("-v", "--verbose") for arg in sys.argv[1:]
        )
        error_message = " ".join(str(err).split()) or err.__class__.__name__
        logger.error("%s", error_message, exc_info=debug or None)
        sys.exit(1)
