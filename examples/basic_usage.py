#!/usr/bin/env python3
"""
Basic usage example for Route53 Shard.

This example demonstrates:
- Initializing the client
- Storing and retrieving data
- Bulk operations
- Capacity monitoring
"""

from route53_shard import Route53ShardClient

def main():
    # Initialize client with auto-scaling enabled
    print("Initializing Route53 Shard client...")
    client = Route53ShardClient(auto_scale=True)

    # Initialize will auto-discover existing zones
    # Or create initial zones if none exist
    client.initialize()

    print(f"Client initialized with {len(client.list_shards())} shard(s)\n")

    # Store some data
    print("Storing data...")
    client.put('user:1', {'name': 'Alice', 'email': 'alice@example.com', 'age': 30})
    client.put('user:2', {'name': 'Bob', 'email': 'bob@example.com', 'age': 25})
    client.put('user:3', {'name': 'Charlie', 'email': 'charlie@example.com', 'age': 35})
    print("Data stored successfully\n")

    # Retrieve data
    print("Retrieving data...")
    user1 = client.get('user:1')
    print(f"user:1 = {user1}\n")

    # Check existence
    print("Checking existence...")
    if client.exists('user:2'):
        print("user:2 exists\n")

    # Bulk operations
    print("Bulk get operation...")
    users = client.bulk_get(['user:1', 'user:2', 'user:3'])
    for key, value in users.items():
        print(f"  {key}: {value}")
    print()

    # Update data
    print("Updating user:1...")
    client.update('user:1', {'name': 'Alice Smith', 'email': 'alice@example.com', 'age': 31})
    updated_user = client.get('user:1')
    print(f"Updated user:1 = {updated_user}\n")

    # Get capacity report
    print("Capacity report:")
    report = client.get_capacity_report()
    print(f"  Total shards: {report.total_shards}")
    print(f"  Total records: {report.total_records}")
    print(f"  Capacity usage: {report.capacity_percentage:.2%}")
    print(f"  Shards OK: {len(report.shards_by_status.get('ok', []))}")
    print(f"  Shards Warning: {len(report.shards_by_status.get('warning', []))}")
    print(f"  Shards Critical: {len(report.shards_by_status.get('critical', []))}")
    print()

    # List all shards
    print("Shards:")
    for shard in client.list_shards():
        print(f"  {shard.zone_name}: {shard.record_count} records ({shard.capacity_percentage:.1%})")
    print()

    # Cleanup - delete test data
    print("Cleaning up test data...")
    client.bulk_delete(['user:1', 'user:2', 'user:3'])
    print("Cleanup complete")


if __name__ == '__main__':
    main()
