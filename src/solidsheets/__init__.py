"""SolidSheets - desktop and mobile spreadsheet editor."""

__version__ = "2.4.1"
__brand_version__ = "2026.12"


def display_version() -> str:
    """Return branding and technical version string (e.g. '2026.12 (2.4.0)')."""
    return f"{__brand_version__} ({__version__})"


__all__ = ["__brand_version__", "__version__", "display_version"]
