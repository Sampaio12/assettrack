"""Domain errors for AssetTrack."""


class AssetTrackError(Exception):
    """Base error raised for user-facing failures."""


class ValidationError(AssetTrackError):
    """Raised when user input fails validation."""


class NotFoundError(AssetTrackError):
    """Raised when an asset id does not exist."""


class StorageError(AssetTrackError):
    """Raised when the data file cannot be read or written safely."""
