"""Zone manager for Route53 hosted zone operations."""

import json
import uuid
from typing import Optional, List, Dict, Any
import boto3
from botocore.exceptions import ClientError

from .config import (
    MAX_RECORDS_PER_ZONE,
    DATA_RECORD_TYPE,
    DEFAULT_TTL,
    METADATA_ZONE_PREFIX,
)
from .exceptions import ZoneCreationError, RecordNotFoundError
from .shard_manager import Shard


class ZoneManager:
    """Manages Route53 hosted zones and records."""

    def __init__(self, session: Optional[boto3.Session] = None):
        """
        Initialize zone manager.

        Args:
            session: Optional boto3 session. If None, uses default credentials.
        """
        self.session = session or boto3.Session()
        self.route53 = self.session.client('route53')
        self.sts = self.session.client('sts')
        self._account_id: Optional[str] = None

    @property
    def account_id(self) -> str:
        """Get current AWS account ID."""
        if not self._account_id:
            self._account_id = self.sts.get_caller_identity()['Account']
        return self._account_id

    def create_zone(self, zone_name: str, comment: Optional[str] = None) -> Shard:
        """
        Create a new hosted zone.

        Args:
            zone_name: Domain name for the hosted zone
            comment: Optional comment for the zone

        Returns:
            Shard object representing the new zone

        Raises:
            ZoneCreationError: If zone creation fails
        """
        if not zone_name.endswith('.'):
            zone_name = f"{zone_name}."

        caller_reference = str(uuid.uuid4())

        try:
            response = self.route53.create_hosted_zone(
                Name=zone_name,
                CallerReference=caller_reference,
                HostedZoneConfig={
                    'Comment': comment or f'Route53 shard database zone',
                    'PrivateZone': False,
                }
            )

            zone_id = response['HostedZone']['Id'].split('/')[-1]

            return Shard(
                zone_id=zone_id,
                zone_name=zone_name,
                account_id=self.account_id,
                record_count=2,  # Start with 2 (NS and SOA records)
                capacity_percentage=2 / MAX_RECORDS_PER_ZONE,
            )

        except ClientError as e:
            raise ZoneCreationError(f"Failed to create zone {zone_name}: {e}")

    def delete_zone(self, zone_id: str) -> None:
        """
        Delete a hosted zone.

        Args:
            zone_id: The zone ID to delete

        Raises:
            ZoneCreationError: If zone deletion fails
        """
        try:
            # First, delete all non-default records
            records = self.list_records(zone_id)
            for record in records:
                if record['Type'] not in ['NS', 'SOA']:
                    self.delete_record(
                        zone_id,
                        record['Name'],
                        record['Type'],
                        record.get('SetIdentifier')
                    )

            # Now delete the zone
            self.route53.delete_hosted_zone(Id=zone_id)

        except ClientError as e:
            raise ZoneCreationError(f"Failed to delete zone {zone_id}: {e}")

    def get_zone(self, zone_id: str) -> Dict[str, Any]:
        """
        Get information about a hosted zone.

        Args:
            zone_id: The zone ID

        Returns:
            Zone information dictionary
        """
        try:
            response = self.route53.get_hosted_zone(Id=zone_id)
            return response['HostedZone']
        except ClientError as e:
            raise ZoneCreationError(f"Failed to get zone {zone_id}: {e}")

    def list_zones(self) -> List[Dict[str, Any]]:
        """
        List all hosted zones in the account.

        Returns:
            List of zone information dictionaries
        """
        zones = []
        paginator = self.route53.get_paginator('list_hosted_zones')

        for page in paginator.paginate():
            zones.extend(page['HostedZones'])

        return zones

    def get_zone_record_count(self, zone_id: str) -> int:
        """
        Get the number of records in a zone.

        Args:
            zone_id: The zone ID

        Returns:
            Number of records in the zone
        """
        try:
            response = self.route53.get_hosted_zone(Id=zone_id)
            return response['HostedZone']['ResourceRecordSetCount']
        except ClientError as e:
            raise ZoneCreationError(f"Failed to get record count for zone {zone_id}: {e}")

    def create_record(
        self,
        zone_id: str,
        record_name: str,
        record_value: str,
        record_type: str = DATA_RECORD_TYPE,
        ttl: int = DEFAULT_TTL,
    ) -> None:
        """
        Create a record in a hosted zone.

        Args:
            zone_id: The zone ID
            record_name: The record name (must end with zone name)
            record_value: The record value
            record_type: The record type (default: TXT)
            ttl: Time to live in seconds

        Raises:
            ZoneCreationError: If record creation fails
        """
        try:
            # For TXT records, values must be quoted
            if record_type == 'TXT':
                record_value = f'"{record_value}"'

            self.route53.change_resource_record_sets(
                HostedZoneId=zone_id,
                ChangeBatch={
                    'Changes': [{
                        'Action': 'CREATE',
                        'ResourceRecordSet': {
                            'Name': record_name,
                            'Type': record_type,
                            'TTL': ttl,
                            'ResourceRecords': [{'Value': record_value}],
                        }
                    }]
                }
            )
        except ClientError as e:
            raise ZoneCreationError(f"Failed to create record {record_name}: {e}")

    def update_record(
        self,
        zone_id: str,
        record_name: str,
        old_value: str,
        new_value: str,
        record_type: str = DATA_RECORD_TYPE,
        ttl: int = DEFAULT_TTL,
    ) -> None:
        """
        Update a record in a hosted zone.

        Args:
            zone_id: The zone ID
            record_name: The record name
            old_value: The current record value
            new_value: The new record value
            record_type: The record type (default: TXT)
            ttl: Time to live in seconds

        Raises:
            ZoneCreationError: If record update fails
        """
        try:
            # For TXT records, values must be quoted
            if record_type == 'TXT':
                old_value = f'"{old_value}"'
                new_value = f'"{new_value}"'

            self.route53.change_resource_record_sets(
                HostedZoneId=zone_id,
                ChangeBatch={
                    'Changes': [
                        {
                            'Action': 'DELETE',
                            'ResourceRecordSet': {
                                'Name': record_name,
                                'Type': record_type,
                                'TTL': ttl,
                                'ResourceRecords': [{'Value': old_value}],
                            }
                        },
                        {
                            'Action': 'CREATE',
                            'ResourceRecordSet': {
                                'Name': record_name,
                                'Type': record_type,
                                'TTL': ttl,
                                'ResourceRecords': [{'Value': new_value}],
                            }
                        }
                    ]
                }
            )
        except ClientError as e:
            raise ZoneCreationError(f"Failed to update record {record_name}: {e}")

    def delete_record(
        self,
        zone_id: str,
        record_name: str,
        record_type: str = DATA_RECORD_TYPE,
        set_identifier: Optional[str] = None,
    ) -> None:
        """
        Delete a record from a hosted zone.

        Args:
            zone_id: The zone ID
            record_name: The record name
            record_type: The record type (default: TXT)
            set_identifier: Optional set identifier for weighted/latency records

        Raises:
            ZoneCreationError: If record deletion fails
        """
        try:
            # First get the record to delete
            record = self.get_record(zone_id, record_name, record_type)
            if not record:
                raise RecordNotFoundError(f"Record {record_name} not found")

            change = {
                'Action': 'DELETE',
                'ResourceRecordSet': record
            }

            self.route53.change_resource_record_sets(
                HostedZoneId=zone_id,
                ChangeBatch={'Changes': [change]}
            )
        except ClientError as e:
            raise ZoneCreationError(f"Failed to delete record {record_name}: {e}")

    def get_record(
        self,
        zone_id: str,
        record_name: str,
        record_type: str = DATA_RECORD_TYPE,
    ) -> Optional[Dict[str, Any]]:
        """
        Get a record from a hosted zone.

        Args:
            zone_id: The zone ID
            record_name: The record name
            record_type: The record type (default: TXT)

        Returns:
            Record information dictionary or None if not found
        """
        try:
            response = self.route53.list_resource_record_sets(
                HostedZoneId=zone_id,
                StartRecordName=record_name,
                StartRecordType=record_type,
                MaxItems='1'
            )

            for record_set in response['ResourceRecordSets']:
                if record_set['Name'] == record_name and record_set['Type'] == record_type:
                    return record_set

            return None
        except ClientError:
            return None

    def list_records(
        self,
        zone_id: str,
        record_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        List all records in a hosted zone.

        Args:
            zone_id: The zone ID
            record_type: Optional filter by record type

        Returns:
            List of record dictionaries
        """
        records = []
        paginator = self.route53.get_paginator('list_resource_record_sets')

        for page in paginator.paginate(HostedZoneId=zone_id):
            for record in page['ResourceRecordSets']:
                if record_type is None or record['Type'] == record_type:
                    records.append(record)

        return records
