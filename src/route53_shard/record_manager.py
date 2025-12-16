"""Record manager for CRUD operations on data records."""

import json
import base64
from typing import Optional, Any, Dict
from hashlib import sha256

from .zone_manager import ZoneManager
from .shard_manager import ConsistentHashRing, Shard
from .config import DATA_RECORD_TYPE, DEFAULT_TTL, MAX_TXT_RECORD_TOTAL_LENGTH
from .exceptions import RecordNotFoundError, CapacityError


class RecordManager:
    """Manages CRUD operations on data records."""

    def __init__(
        self,
        zone_manager: ZoneManager,
        hash_ring: ConsistentHashRing,
    ):
        """
        Initialize record manager.

        Args:
            zone_manager: ZoneManager instance for Route53 operations
            hash_ring: ConsistentHashRing for shard selection
        """
        self.zone_manager = zone_manager
        self.hash_ring = hash_ring

    def _encode_value(self, value: Any) -> str:
        """
        Encode a value for storage in TXT record.

        Args:
            value: The value to encode

        Returns:
            Base64-encoded JSON string
        """
        json_str = json.dumps(value)
        encoded = base64.b64encode(json_str.encode('utf-8')).decode('utf-8')

        if len(encoded) > MAX_TXT_RECORD_TOTAL_LENGTH:
            raise ValueError(
                f"Encoded value exceeds maximum TXT record length "
                f"({len(encoded)} > {MAX_TXT_RECORD_TOTAL_LENGTH})"
            )

        return encoded

    def _decode_value(self, encoded: str) -> Any:
        """
        Decode a value from TXT record storage.

        Args:
            encoded: Base64-encoded JSON string

        Returns:
            Decoded value
        """
        # Remove quotes if present (from TXT record format)
        encoded = encoded.strip('"')
        json_str = base64.b64decode(encoded.encode('utf-8')).decode('utf-8')
        return json.loads(json_str)

    def _generate_record_name(self, key: str, zone_name: str) -> str:
        """
        Generate a record name from a key.

        Args:
            key: The key
            zone_name: The zone name

        Returns:
            Full record name
        """
        # Hash the key to create a safe DNS name
        key_hash = sha256(key.encode('utf-8')).hexdigest()[:16]

        # Sanitize key for DNS (replace invalid characters)
        safe_key = key.replace('/', '-').replace(':', '-').replace('_', '-')
        safe_key = ''.join(c for c in safe_key if c.isalnum() or c == '-')
        safe_key = safe_key[:63]  # DNS label length limit

        if not zone_name.endswith('.'):
            zone_name = f"{zone_name}."

        return f"{key_hash}.{safe_key}.{zone_name}"

    def _get_shard_for_key(self, key: str) -> Shard:
        """
        Get the shard responsible for a key.

        Args:
            key: The key

        Returns:
            Shard for this key

        Raises:
            CapacityError: If no shards are available
        """
        shard = self.hash_ring.get_shard(key)
        if not shard:
            raise CapacityError("No shards available")
        return shard

    def put(self, key: str, value: Any, ttl: int = DEFAULT_TTL) -> None:
        """
        Store a value with the given key.

        Args:
            key: The key to store under
            value: The value to store (will be JSON-encoded)
            ttl: Time to live in seconds

        Raises:
            CapacityError: If no shards are available
        """
        shard = self._get_shard_for_key(key)
        record_name = self._generate_record_name(key, shard.zone_name)
        encoded_value = self._encode_value(value)

        self.zone_manager.create_record(
            zone_id=shard.zone_id,
            record_name=record_name,
            record_value=encoded_value,
            record_type=DATA_RECORD_TYPE,
            ttl=ttl,
        )

        # Update shard record count
        shard.record_count += 1
        self.hash_ring.update_shard(shard)

    def get(self, key: str) -> Optional[Any]:
        """
        Retrieve a value by key.

        Args:
            key: The key to retrieve

        Returns:
            The stored value, or None if not found
        """
        shard = self._get_shard_for_key(key)
        record_name = self._generate_record_name(key, shard.zone_name)

        record = self.zone_manager.get_record(
            zone_id=shard.zone_id,
            record_name=record_name,
            record_type=DATA_RECORD_TYPE,
        )

        if not record or not record.get('ResourceRecords'):
            return None

        encoded_value = record['ResourceRecords'][0]['Value']
        return self._decode_value(encoded_value)

    def update(self, key: str, value: Any, ttl: int = DEFAULT_TTL) -> None:
        """
        Update an existing value.

        Args:
            key: The key to update
            value: The new value
            ttl: Time to live in seconds

        Raises:
            RecordNotFoundError: If the key doesn't exist
        """
        shard = self._get_shard_for_key(key)
        record_name = self._generate_record_name(key, shard.zone_name)

        # Get the old record
        old_record = self.zone_manager.get_record(
            zone_id=shard.zone_id,
            record_name=record_name,
            record_type=DATA_RECORD_TYPE,
        )

        if not old_record or not old_record.get('ResourceRecords'):
            raise RecordNotFoundError(f"Key '{key}' not found")

        old_value = old_record['ResourceRecords'][0]['Value'].strip('"')
        new_value = self._encode_value(value)

        self.zone_manager.update_record(
            zone_id=shard.zone_id,
            record_name=record_name,
            old_value=old_value,
            new_value=new_value,
            record_type=DATA_RECORD_TYPE,
            ttl=ttl,
        )

    def delete(self, key: str) -> None:
        """
        Delete a value by key.

        Args:
            key: The key to delete

        Raises:
            RecordNotFoundError: If the key doesn't exist
        """
        shard = self._get_shard_for_key(key)
        record_name = self._generate_record_name(key, shard.zone_name)

        self.zone_manager.delete_record(
            zone_id=shard.zone_id,
            record_name=record_name,
            record_type=DATA_RECORD_TYPE,
        )

        # Update shard record count
        shard.record_count = max(0, shard.record_count - 1)
        self.hash_ring.update_shard(shard)

    def exists(self, key: str) -> bool:
        """
        Check if a key exists.

        Args:
            key: The key to check

        Returns:
            True if the key exists, False otherwise
        """
        return self.get(key) is not None

    def list_keys_in_shard(self, zone_id: str) -> list[str]:
        """
        List all keys stored in a specific shard.

        Args:
            zone_id: The zone ID

        Returns:
            List of keys (note: requires parsing record names)
        """
        records = self.zone_manager.list_records(
            zone_id=zone_id,
            record_type=DATA_RECORD_TYPE,
        )

        # Extract keys from record names
        # This is a best-effort attempt since we hash keys
        keys = []
        for record in records:
            name = record['Name']
            # The format is: <hash>.<safe-key>.<zone-name>
            # We can extract the safe-key part
            parts = name.split('.')
            if len(parts) >= 3:
                keys.append(parts[1])  # This is the sanitized key

        return keys
