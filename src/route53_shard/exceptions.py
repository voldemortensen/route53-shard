"""Custom exceptions for Route53 sharding."""


class Route53ShardError(Exception):
    """Base exception for all Route53 shard errors."""
    pass


class CapacityError(Route53ShardError):
    """Raised when capacity limits are reached."""
    pass


class ShardNotFoundError(Route53ShardError):
    """Raised when a shard cannot be found."""
    pass


class RecordNotFoundError(Route53ShardError):
    """Raised when a record cannot be found."""
    pass


class MetadataError(Route53ShardError):
    """Raised when there's an issue with metadata operations."""
    pass


class AccountCreationError(Route53ShardError):
    """Raised when account creation fails."""
    pass


class ZoneCreationError(Route53ShardError):
    """Raised when zone creation fails."""
    pass
