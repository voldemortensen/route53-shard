"""Main client interface for Route53 sharding."""

import json
from typing import Optional, Any, List, Dict, Callable
import boto3

from .zone_manager import ZoneManager
from .account_manager import AccountManager
from .shard_manager import ConsistentHashRing, Shard
from .record_manager import RecordManager
from .capacity_monitor import CapacityMonitor, CapacityReport
from .config import DATA_RECORD_TYPE, DEFAULT_TTL


class Route53ShardClient:
    """
    Main client for Route53 sharding operations.

    This client provides a high-level interface for storing and retrieving
    data using AWS Route53 as a distributed database with automatic sharding.
    """

    def __init__(
        self,
        session: Optional[boto3.Session] = None,
        auto_scale: bool = True,
        zone_name_generator: Optional[Callable[[], str]] = None,
        new_account_email: Optional[str] = None,
    ):
        """
        Initialize Route53 shard client.

        Args:
            session: Optional boto3 session. If None, uses default credentials.
            auto_scale: Whether to automatically create new zones/accounts when needed
            zone_name_generator: Optional function to generate zone names for new shards
            new_account_email: Email address for creating new accounts (if needed)
        """
        self.session = session or boto3.Session()
        self.zone_manager = ZoneManager(self.session)
        self.account_manager = AccountManager(self.session)
        self.hash_ring = ConsistentHashRing()
        self.record_manager = RecordManager(self.zone_manager, self.hash_ring)
        self.capacity_monitor = CapacityMonitor(
            self.zone_manager,
            self.account_manager,
            self.hash_ring,
            auto_scale=auto_scale,
        )
        self.zone_name_generator = zone_name_generator
        self.new_account_email = new_account_email
        self._initialized = False

    def initialize(self, zone_configs: Optional[List[Dict[str, str]]] = None) -> None:
        """
        Initialize the client by loading existing zones or creating initial zones.

        Args:
            zone_configs: Optional list of zone configurations with 'zone_id' and 'zone_name'.
                         If None, discovers zones automatically.
        """
        if self._initialized:
            return

        if zone_configs:
            # Load specified zones
            for config in zone_configs:
                zone_id = config['zone_id']
                zone_name = config['zone_name']

                record_count = self.zone_manager.get_zone_record_count(zone_id)
                capacity = record_count / 10000  # MAX_RECORDS_PER_ZONE

                shard = Shard(
                    zone_id=zone_id,
                    zone_name=zone_name,
                    account_id=self.zone_manager.account_id,
                    record_count=record_count,
                    capacity_percentage=capacity,
                )
                self.hash_ring.add_shard(shard)
        else:
            # Auto-discover zones
            zones = self.zone_manager.list_zones()
            for zone in zones:
                zone_id = zone['Id'].split('/')[-1]
                zone_name = zone['Name']

                # Skip metadata zones (if we add them later)
                if 'r53db-meta' in zone_name:
                    continue

                record_count = self.zone_manager.get_zone_record_count(zone_id)
                capacity = record_count / 10000

                shard = Shard(
                    zone_id=zone_id,
                    zone_name=zone_name,
                    account_id=self.zone_manager.account_id,
                    record_count=record_count,
                    capacity_percentage=capacity,
                )
                self.hash_ring.add_shard(shard)

        self._initialized = True

    def ensure_initialized(self) -> None:
        """Ensure the client is initialized."""
        if not self._initialized:
            self.initialize()

    # CRUD Operations

    def put(self, key: str, value: Any, ttl: int = DEFAULT_TTL) -> None:
        """
        Store a value with the given key.

        Args:
            key: The key to store under
            value: The value to store (will be JSON-encoded)
            ttl: Time to live in seconds

        Example:
            client.put('user:123', {'name': 'John', 'email': 'john@example.com'})
        """
        self.ensure_initialized()

        # Check capacity and scale if needed
        self.capacity_monitor.check_and_scale(
            self.zone_name_generator,
            self.new_account_email,
        )

        self.record_manager.put(key, value, ttl)

    def get(self, key: str) -> Optional[Any]:
        """
        Retrieve a value by key.

        Args:
            key: The key to retrieve

        Returns:
            The stored value, or None if not found

        Example:
            user = client.get('user:123')
        """
        self.ensure_initialized()
        return self.record_manager.get(key)

    def update(self, key: str, value: Any, ttl: int = DEFAULT_TTL) -> None:
        """
        Update an existing value.

        Args:
            key: The key to update
            value: The new value
            ttl: Time to live in seconds

        Example:
            client.update('user:123', {'name': 'John Doe', 'email': 'john@example.com'})
        """
        self.ensure_initialized()
        self.record_manager.update(key, value, ttl)

    def delete(self, key: str) -> None:
        """
        Delete a value by key.

        Args:
            key: The key to delete

        Example:
            client.delete('user:123')
        """
        self.ensure_initialized()
        self.record_manager.delete(key)

    def exists(self, key: str) -> bool:
        """
        Check if a key exists.

        Args:
            key: The key to check

        Returns:
            True if the key exists, False otherwise

        Example:
            if client.exists('user:123'):
                print('User exists')
        """
        self.ensure_initialized()
        return self.record_manager.exists(key)

    # Bulk Operations

    def bulk_put(self, items: Dict[str, Any], ttl: int = DEFAULT_TTL) -> Dict[str, bool]:
        """
        Store multiple key-value pairs.

        Args:
            items: Dictionary of key-value pairs to store
            ttl: Time to live in seconds

        Returns:
            Dictionary mapping keys to success status

        Example:
            results = client.bulk_put({
                'user:123': {'name': 'John'},
                'user:456': {'name': 'Jane'},
            })
        """
        self.ensure_initialized()
        results = {}

        for key, value in items.items():
            try:
                self.put(key, value, ttl)
                results[key] = True
            except Exception as e:
                results[key] = False

        return results

    def bulk_get(self, keys: List[str]) -> Dict[str, Optional[Any]]:
        """
        Retrieve multiple values by keys.

        Args:
            keys: List of keys to retrieve

        Returns:
            Dictionary mapping keys to values (None if not found)

        Example:
            values = client.bulk_get(['user:123', 'user:456'])
        """
        self.ensure_initialized()
        results = {}

        for key in keys:
            try:
                results[key] = self.get(key)
            except Exception:
                results[key] = None

        return results

    def bulk_delete(self, keys: List[str]) -> Dict[str, bool]:
        """
        Delete multiple keys.

        Args:
            keys: List of keys to delete

        Returns:
            Dictionary mapping keys to success status

        Example:
            results = client.bulk_delete(['user:123', 'user:456'])
        """
        self.ensure_initialized()
        results = {}

        for key in keys:
            try:
                self.delete(key)
                results[key] = True
            except Exception:
                results[key] = False

        return results

    # Query Operations

    def scan(self) -> Dict[str, Any]:
        """
        Scan all records across all shards.

        Returns:
            Dictionary of all key-value pairs

        Warning:
            This operation can be slow for large datasets as it scans all zones.

        Example:
            all_data = client.scan()
        """
        self.ensure_initialized()
        results = {}

        for shard in self.hash_ring.get_all_shards():
            records = self.zone_manager.list_records(
                zone_id=shard.zone_id,
                record_type=DATA_RECORD_TYPE,
            )

            for record in records:
                if not record.get('ResourceRecords'):
                    continue

                # Extract key from record name
                # Format: <hash>.<safe-key>.<zone-name>
                name_parts = record['Name'].split('.')
                if len(name_parts) >= 3:
                    safe_key = name_parts[1]

                    # Decode value
                    encoded_value = record['ResourceRecords'][0]['Value']
                    try:
                        value = self.record_manager._decode_value(encoded_value)
                        results[safe_key] = value
                    except Exception:
                        continue

        return results

    # Capacity Management

    def get_capacity_report(self) -> CapacityReport:
        """
        Get a capacity report for all shards.

        Returns:
            CapacityReport with current capacity information

        Example:
            report = client.get_capacity_report()
            print(f"Total shards: {report.total_shards}")
            print(f"Capacity: {report.capacity_percentage:.1%}")
        """
        self.ensure_initialized()
        return self.capacity_monitor.get_capacity_report()

    def create_shard(self, zone_name: str) -> Shard:
        """
        Manually create a new shard.

        Args:
            zone_name: Domain name for the zone

        Returns:
            New shard

        Example:
            shard = client.create_shard('shard2.example.com')
        """
        self.ensure_initialized()
        return self.capacity_monitor.create_new_shard(zone_name)

    def list_shards(self) -> List[Shard]:
        """
        List all shards.

        Returns:
            List of all shards

        Example:
            for shard in client.list_shards():
                print(f"{shard.zone_name}: {shard.capacity_percentage:.1%} used")
        """
        self.ensure_initialized()
        return self.hash_ring.get_all_shards()
