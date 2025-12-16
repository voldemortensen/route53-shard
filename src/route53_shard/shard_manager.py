"""Shard manager with consistent hashing for data distribution."""

import mmh3
from typing import List, Optional, Dict, Any
from dataclasses import dataclass

from .config import VIRTUAL_NODES_PER_SHARD


@dataclass
class Shard:
    """Represents a single shard (hosted zone)."""
    zone_id: str
    zone_name: str
    account_id: str
    record_count: int
    capacity_percentage: float

    def to_dict(self) -> Dict[str, Any]:
        """Convert shard to dictionary."""
        return {
            'zone_id': self.zone_id,
            'zone_name': self.zone_name,
            'account_id': self.account_id,
            'record_count': self.record_count,
            'capacity_percentage': self.capacity_percentage,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Shard':
        """Create shard from dictionary."""
        return cls(**data)


class ConsistentHashRing:
    """Consistent hash ring for distributing keys across shards."""

    def __init__(self, virtual_nodes: int = VIRTUAL_NODES_PER_SHARD):
        """
        Initialize consistent hash ring.

        Args:
            virtual_nodes: Number of virtual nodes per shard for better distribution
        """
        self.virtual_nodes = virtual_nodes
        self.ring: Dict[int, str] = {}  # hash -> shard_id
        self.shards: Dict[str, Shard] = {}  # shard_id -> Shard
        self._sorted_keys: List[int] = []

    def _hash(self, key: str) -> int:
        """
        Hash a key to a 32-bit integer.

        Args:
            key: The key to hash

        Returns:
            32-bit hash value
        """
        return mmh3.hash(key, signed=False)

    def add_shard(self, shard: Shard) -> None:
        """
        Add a shard to the hash ring.

        Args:
            shard: The shard to add
        """
        self.shards[shard.zone_id] = shard

        # Add virtual nodes
        for i in range(self.virtual_nodes):
            virtual_key = f"{shard.zone_id}:{i}"
            hash_value = self._hash(virtual_key)
            self.ring[hash_value] = shard.zone_id

        self._sorted_keys = sorted(self.ring.keys())

    def remove_shard(self, zone_id: str) -> None:
        """
        Remove a shard from the hash ring.

        Args:
            zone_id: The zone ID of the shard to remove
        """
        if zone_id not in self.shards:
            return

        # Remove virtual nodes
        keys_to_remove = [k for k, v in self.ring.items() if v == zone_id]
        for key in keys_to_remove:
            del self.ring[key]

        del self.shards[zone_id]
        self._sorted_keys = sorted(self.ring.keys())

    def get_shard(self, key: str) -> Optional[Shard]:
        """
        Get the shard responsible for a given key.

        Args:
            key: The key to look up

        Returns:
            The shard responsible for this key, or None if no shards exist
        """
        if not self.ring:
            return None

        hash_value = self._hash(key)

        # Find the first node >= hash_value
        for ring_key in self._sorted_keys:
            if ring_key >= hash_value:
                zone_id = self.ring[ring_key]
                return self.shards[zone_id]

        # Wrap around to the first node
        zone_id = self.ring[self._sorted_keys[0]]
        return self.shards[zone_id]

    def get_all_shards(self) -> List[Shard]:
        """
        Get all shards in the ring.

        Returns:
            List of all shards
        """
        return list(self.shards.values())

    def get_shard_count(self) -> int:
        """
        Get the number of shards in the ring.

        Returns:
            Number of shards
        """
        return len(self.shards)

    def update_shard(self, shard: Shard) -> None:
        """
        Update an existing shard's information.

        Args:
            shard: The shard with updated information
        """
        if shard.zone_id in self.shards:
            self.shards[shard.zone_id] = shard
