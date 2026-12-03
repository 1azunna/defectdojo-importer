class InvalidScanType(Exception):
    pass


class ConfigurationError(Exception):
    pass


class DefectDojoApiError(Exception):
    """Raised when a DefectDojo API response is missing or malformed."""
