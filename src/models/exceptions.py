"""Custom exceptions raised by the DefectDojo importer."""


class InvalidScanType(Exception):
    """Raised when the requested scan/test type is not known to DefectDojo."""


class ConfigurationError(Exception):
    """Raised when the importer configuration is missing or invalid."""


class DefectDojoApiError(Exception):
    """Raised when a DefectDojo API response is missing or malformed."""
