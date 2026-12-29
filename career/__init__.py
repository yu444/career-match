"""Career Development Agent CLI."""

__version__ = "0.1.0"

EXIT_OK, EXIT_CHECK, EXIT_USAGE, EXIT_ENV = 0, 1, 2, 3


class NotInitialised(Exception):
    """The workspace is missing a required file or folder (exit 3)."""


class UsageError(Exception):
    """The command was used with invalid input (exit 2)."""


class NetError(Exception):
    """A network call failed (exit 3)."""
