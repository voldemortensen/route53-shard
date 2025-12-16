"""Route53 Shard - Use AWS Route53 as a sharded database."""

from .client import Route53ShardClient
from .exceptions import (
    Route53ShardError,
    CapacityError,
    ShardNotFoundError,
    RecordNotFoundError,
    MetadataError,
    AccountCreationError,
    ZoneCreationError,
)
from .shard_manager import Shard, ConsistentHashRing
from .capacity_monitor import CapacityReport

__version__ = "0.1.0"

__all__ = [
    "Route53ShardClient",
    "Route53ShardError",
    "CapacityError",
    "ShardNotFoundError",
    "RecordNotFoundError",
    "MetadataError",
    "AccountCreationError",
    "ZoneCreationError",
    "Shard",
    "ConsistentHashRing",
    "CapacityReport",
]
