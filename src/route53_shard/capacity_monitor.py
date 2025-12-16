"""Capacity monitor for tracking and auto-scaling shards."""

import time
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass

from .zone_manager import ZoneManager
from .account_manager import AccountManager
from .shard_manager import ConsistentHashRing, Shard
from .config import (
    MAX_RECORDS_PER_ZONE,
    MAX_HOSTED_ZONES_PER_ACCOUNT,
    CAPACITY_WARNING_THRESHOLD,
    CAPACITY_CRITICAL_THRESHOLD,
)
from .exceptions import CapacityError


@dataclass
class CapacityReport:
    """Report on current capacity usage."""
    total_shards: int
    total_records: int
    total_capacity: int
    capacity_percentage: float
    shards_by_status: Dict[str, List[Shard]]  # 'ok', 'warning', 'critical'
    zones_per_account: Dict[str, int]
    needs_new_zone: bool
    needs_new_account: bool

    def to_dict(self) -> Dict[str, Any]:
        """Convert report to dictionary."""
        return {
            'total_shards': self.total_shards,
            'total_records': self.total_records,
            'total_capacity': self.total_capacity,
            'capacity_percentage': self.capacity_percentage,
            'shards_ok': len(self.shards_by_status.get('ok', [])),
            'shards_warning': len(self.shards_by_status.get('warning', [])),
            'shards_critical': len(self.shards_by_status.get('critical', [])),
            'zones_per_account': self.zones_per_account,
            'needs_new_zone': self.needs_new_zone,
            'needs_new_account': self.needs_new_account,
        }


class CapacityMonitor:
    """Monitors capacity and handles auto-scaling."""

    def __init__(
        self,
        zone_manager: ZoneManager,
        account_manager: AccountManager,
        hash_ring: ConsistentHashRing,
        auto_scale: bool = True,
    ):
        """
        Initialize capacity monitor.

        Args:
            zone_manager: ZoneManager instance
            account_manager: AccountManager instance
            hash_ring: ConsistentHashRing instance
            auto_scale: Whether to automatically create new zones/accounts
        """
        self.zone_manager = zone_manager
        self.account_manager = account_manager
        self.hash_ring = hash_ring
        self.auto_scale = auto_scale

    def calculate_capacity_percentage(self, record_count: int) -> float:
        """
        Calculate capacity percentage for a zone.

        Args:
            record_count: Number of records in the zone

        Returns:
            Capacity percentage (0.0 to 1.0)
        """
        return record_count / MAX_RECORDS_PER_ZONE

    def get_shard_status(self, shard: Shard) -> str:
        """
        Get the status of a shard based on capacity.

        Args:
            shard: The shard to check

        Returns:
            Status: 'ok', 'warning', or 'critical'
        """
        if shard.capacity_percentage >= CAPACITY_CRITICAL_THRESHOLD:
            return 'critical'
        elif shard.capacity_percentage >= CAPACITY_WARNING_THRESHOLD:
            return 'warning'
        else:
            return 'ok'

    def refresh_shard_capacity(self, shard: Shard) -> Shard:
        """
        Refresh capacity information for a shard.

        Args:
            shard: The shard to refresh

        Returns:
            Updated shard
        """
        record_count = self.zone_manager.get_zone_record_count(shard.zone_id)
        shard.record_count = record_count
        shard.capacity_percentage = self.calculate_capacity_percentage(record_count)
        return shard

    def get_capacity_report(self) -> CapacityReport:
        """
        Generate a capacity report for all shards.

        Returns:
            CapacityReport with current capacity information
        """
        shards = self.hash_ring.get_all_shards()

        # Refresh capacity for all shards
        refreshed_shards = []
        for shard in shards:
            refreshed_shard = self.refresh_shard_capacity(shard)
            self.hash_ring.update_shard(refreshed_shard)
            refreshed_shards.append(refreshed_shard)

        # Categorize shards by status
        shards_by_status = {
            'ok': [],
            'warning': [],
            'critical': [],
        }

        for shard in refreshed_shards:
            status = self.get_shard_status(shard)
            shards_by_status[status].append(shard)

        # Calculate totals
        total_records = sum(s.record_count for s in refreshed_shards)
        total_capacity = len(refreshed_shards) * MAX_RECORDS_PER_ZONE
        capacity_percentage = total_records / total_capacity if total_capacity > 0 else 0

        # Count zones per account
        zones_per_account: Dict[str, int] = {}
        for shard in refreshed_shards:
            zones_per_account[shard.account_id] = zones_per_account.get(shard.account_id, 0) + 1

        # Determine if we need new zones/accounts
        needs_new_zone = len(shards_by_status['critical']) > 0
        needs_new_account = any(
            count >= MAX_HOSTED_ZONES_PER_ACCOUNT
            for count in zones_per_account.values()
        )

        return CapacityReport(
            total_shards=len(refreshed_shards),
            total_records=total_records,
            total_capacity=total_capacity,
            capacity_percentage=capacity_percentage,
            shards_by_status=shards_by_status,
            zones_per_account=zones_per_account,
            needs_new_zone=needs_new_zone,
            needs_new_account=needs_new_account,
        )

    def create_new_shard(
        self,
        zone_name: str,
        account_id: Optional[str] = None,
    ) -> Shard:
        """
        Create a new shard (hosted zone).

        Args:
            zone_name: Domain name for the zone
            account_id: Optional account ID. If None, uses current account.

        Returns:
            New shard

        Raises:
            CapacityError: If creation fails
        """
        # If account_id is provided and different from current, assume role
        if account_id and account_id != self.zone_manager.account_id:
            session = self.account_manager.assume_role_in_account(account_id)
            zone_manager = ZoneManager(session)
        else:
            zone_manager = self.zone_manager
            account_id = self.zone_manager.account_id

        # Create the zone
        shard = zone_manager.create_zone(
            zone_name=zone_name,
            comment=f"Route53 shard database zone - {int(time.time())}",
        )

        # Add to hash ring
        self.hash_ring.add_shard(shard)

        return shard

    def scale_up(
        self,
        zone_name: str,
        new_account_email: Optional[str] = None,
    ) -> Shard:
        """
        Scale up by creating a new shard, potentially in a new account.

        Args:
            zone_name: Domain name for the new zone
            new_account_email: Email for new account creation (if needed)

        Returns:
            New shard

        Raises:
            CapacityError: If scaling fails
        """
        report = self.get_capacity_report()

        # Check if we need a new account
        if report.needs_new_account:
            if not self.account_manager.is_organization_enabled():
                raise CapacityError(
                    "All accounts at capacity but AWS Organizations not enabled"
                )

            if not new_account_email:
                raise CapacityError(
                    "New account needed but no email provided for account creation"
                )

            # Create new account
            account_info = self.account_manager.create_account(
                email=new_account_email,
            )
            account_id = account_info['account_id']
        else:
            # Use existing account with most capacity
            account_id = min(
                report.zones_per_account.keys(),
                key=lambda aid: report.zones_per_account[aid]
            )

        # Create new shard
        return self.create_new_shard(zone_name, account_id)

    def check_and_scale(
        self,
        zone_name_generator: Optional[Callable[[], str]] = None,
        new_account_email: Optional[str] = None,
    ) -> Optional[Shard]:
        """
        Check capacity and automatically scale if needed.

        Args:
            zone_name_generator: Optional function to generate zone names
            new_account_email: Email for new account creation (if needed)

        Returns:
            New shard if created, None otherwise

        Raises:
            CapacityError: If scaling is needed but fails
        """
        if not self.auto_scale:
            return None

        report = self.get_capacity_report()

        if report.needs_new_zone:
            # Generate zone name
            if zone_name_generator:
                zone_name = zone_name_generator()
            else:
                timestamp = int(time.time())
                zone_name = f"shard-{timestamp}.example.com"

            return self.scale_up(zone_name, new_account_email)

        return None
