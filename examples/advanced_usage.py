#!/usr/bin/env python3
"""
Advanced usage example for Route53 Shard.

This example demonstrates:
- Custom zone name generation
- Manual shard creation
- Multi-account setup
- Scan operations
"""

import time
from route53_shard import Route53ShardClient

def custom_zone_generator():
    """Generate custom zone names."""
    timestamp = int(time.time())
    return f"myapp-shard-{timestamp}.example.com"

def main():
    print("=== Advanced Route53 Shard Usage ===\n")

    # Initialize with custom configuration
    print("Initializing with custom configuration...")
    client = Route53ShardClient(
        auto_scale=True,
        zone_name_generator=custom_zone_generator,
        new_account_email='aws-accounts@example.com',  # For multi-account
    )

    # Option 1: Auto-discover zones
    client.initialize()

    # Option 2: Initialize with specific zones (commented out)
    # client.initialize(zone_configs=[
    #     {'zone_id': 'Z1234567890ABC', 'zone_name': 'shard1.example.com'},
    #     {'zone_id': 'Z0987654321XYZ', 'zone_name': 'shard2.example.com'},
    # ])

    print(f"Initialized with {len(client.list_shards())} shard(s)\n")

    # Manually create a new shard if needed
    # Uncomment the following to create a new shard:
    # print("Creating a new shard...")
    # new_shard = client.create_shard('shard2.example.com')
    # print(f"Created shard: {new_shard.zone_name}\n")

    # Store various types of data
    print("Storing various data types...")

    # Simple strings
    client.put('config:app_name', 'MyApplication')
    client.put('config:version', '1.0.0')

    # Numbers (will be stored as JSON)
    client.put('metrics:requests', 1000)
    client.put('metrics:errors', 5)

    # Complex objects
    client.put('user:profile:123', {
        'name': 'John Doe',
        'email': 'john@example.com',
        'preferences': {
            'theme': 'dark',
            'notifications': True,
        },
        'tags': ['premium', 'verified'],
    })

    # Lists
    client.put('features:enabled', ['auth', 'notifications', 'analytics'])

    print("Data stored successfully\n")

    # Bulk put operation with diverse data
    print("Performing bulk put operation...")
    bulk_data = {
        f'sensor:{i}': {
            'temperature': 20 + i,
            'humidity': 50 + i * 2,
            'timestamp': time.time(),
        }
        for i in range(10)
    }
    results = client.bulk_put(bulk_data)
    success_count = sum(1 for v in results.values() if v)
    print(f"Successfully stored {success_count}/{len(bulk_data)} records\n")

    # Scan all data (warning: can be slow for large datasets)
    print("Scanning all data (limited output)...")
    all_data = client.scan()
    print(f"Total keys in database: {len(all_data)}")

    # Show a few samples
    sample_keys = list(all_data.keys())[:5]
    print("Sample data:")
    for key in sample_keys:
        value = all_data[key]
        # Truncate long values for display
        value_str = str(value)
        if len(value_str) > 50:
            value_str = value_str[:47] + '...'
        print(f"  {key}: {value_str}")
    print()

    # Capacity monitoring
    print("Detailed capacity report:")
    report = client.get_capacity_report()
    print(f"  Total shards: {report.total_shards}")
    print(f"  Total records: {report.total_records:,}")
    print(f"  Total capacity: {report.total_capacity:,}")
    print(f"  Usage: {report.capacity_percentage:.2%}")
    print()

    # Per-shard breakdown
    print("Per-shard breakdown:")
    for shard in client.list_shards():
        status = "OK"
        if shard.capacity_percentage >= 0.90:
            status = "CRITICAL"
        elif shard.capacity_percentage >= 0.80:
            status = "WARNING"

        print(f"  {shard.zone_name}")
        print(f"    Zone ID: {shard.zone_id}")
        print(f"    Account: {shard.account_id}")
        print(f"    Records: {shard.record_count:,}/10,000")
        print(f"    Capacity: {shard.capacity_percentage:.1%} [{status}]")
    print()

    # Recommendations
    if report.needs_new_zone:
        print("⚠️  RECOMMENDATION: Create a new zone (capacity threshold exceeded)")
    if report.needs_new_account:
        print("⚠️  RECOMMENDATION: Create a new AWS account (zone limit reached)")
    print()

    # Cleanup
    print("Cleaning up test data...")
    cleanup_keys = ['config:app_name', 'config:version', 'metrics:requests',
                   'metrics:errors', 'user:profile:123', 'features:enabled']
    cleanup_keys.extend(bulk_data.keys())
    client.bulk_delete(cleanup_keys)
    print("Cleanup complete")


if __name__ == '__main__':
    main()
