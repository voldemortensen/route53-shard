"""Command-line interface for Route53 sharding."""

import json
import sys
from typing import Optional
import click
from tabulate import tabulate

from .client import Route53ShardClient
from .exceptions import Route53ShardError


def get_client(
    auto_scale: bool,
    zone_name_template: Optional[str],
    new_account_email: Optional[str],
) -> Route53ShardClient:
    """Create and initialize a client."""
    def zone_name_generator():
        import time
        if zone_name_template:
            return zone_name_template.format(timestamp=int(time.time()))
        return f"shard-{int(time.time())}.example.com"

    client = Route53ShardClient(
        auto_scale=auto_scale,
        zone_name_generator=zone_name_generator if auto_scale else None,
        new_account_email=new_account_email,
    )
    client.initialize()
    return client


@click.group()
@click.version_option(version="0.1.0")
def main():
    """Route53 Shard - Use AWS Route53 as a sharded database."""
    pass


@main.command()
@click.argument('key')
@click.argument('value')
@click.option('--ttl', default=300, type=int, help='Time to live in seconds')
@click.option('--auto-scale/--no-auto-scale', default=True, help='Enable auto-scaling')
@click.option('--zone-template', help='Zone name template (e.g., shard-{timestamp}.example.com)')
@click.option('--account-email', help='Email for new account creation')
@click.option('--json-value', is_flag=True, help='Parse value as JSON')
def put(key: str, value: str, ttl: int, auto_scale: bool, zone_template: Optional[str],
        account_email: Optional[str], json_value: bool):
    """Store a value with the given key."""
    try:
        client = get_client(auto_scale, zone_template, account_email)

        # Parse value as JSON if flag is set
        if json_value:
            value_obj = json.loads(value)
        else:
            value_obj = value

        client.put(key, value_obj, ttl)
        click.echo(f"✓ Stored key: {key}")

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except json.JSONDecodeError as e:
        click.echo(f"Invalid JSON: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('key')
@click.option('--raw', is_flag=True, help='Output raw value without formatting')
def get(key: str, raw: bool):
    """Retrieve a value by key."""
    try:
        client = get_client(False, None, None)
        value = client.get(key)

        if value is None:
            click.echo(f"Key not found: {key}", err=True)
            sys.exit(1)

        if raw:
            if isinstance(value, str):
                click.echo(value)
            else:
                click.echo(json.dumps(value))
        else:
            click.echo(f"Key: {key}")
            click.echo(f"Value: {json.dumps(value, indent=2)}")

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('key')
@click.argument('value')
@click.option('--ttl', default=300, type=int, help='Time to live in seconds')
@click.option('--json-value', is_flag=True, help='Parse value as JSON')
def update(key: str, value: str, ttl: int, json_value: bool):
    """Update an existing value."""
    try:
        client = get_client(False, None, None)

        # Parse value as JSON if flag is set
        if json_value:
            value_obj = json.loads(value)
        else:
            value_obj = value

        client.update(key, value_obj, ttl)
        click.echo(f"✓ Updated key: {key}")

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except json.JSONDecodeError as e:
        click.echo(f"Invalid JSON: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('key')
def delete(key: str):
    """Delete a value by key."""
    try:
        client = get_client(False, None, None)
        client.delete(key)
        click.echo(f"✓ Deleted key: {key}")

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('key')
def exists(key: str):
    """Check if a key exists."""
    try:
        client = get_client(False, None, None)
        if client.exists(key):
            click.echo(f"✓ Key exists: {key}")
            sys.exit(0)
        else:
            click.echo(f"✗ Key does not exist: {key}")
            sys.exit(1)

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('file', type=click.File('r'))
@click.option('--ttl', default=300, type=int, help='Time to live in seconds')
@click.option('--auto-scale/--no-auto-scale', default=True, help='Enable auto-scaling')
@click.option('--zone-template', help='Zone name template')
@click.option('--account-email', help='Email for new account creation')
def bulk_put(file, ttl: int, auto_scale: bool, zone_template: Optional[str],
             account_email: Optional[str]):
    """
    Store multiple key-value pairs from a JSON file.

    File format: {"key1": "value1", "key2": {"nested": "value"}, ...}
    """
    try:
        client = get_client(auto_scale, zone_template, account_email)
        data = json.load(file)

        results = client.bulk_put(data, ttl)

        success_count = sum(1 for v in results.values() if v)
        fail_count = len(results) - success_count

        click.echo(f"✓ Stored {success_count} keys")
        if fail_count > 0:
            click.echo(f"✗ Failed to store {fail_count} keys", err=True)

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except json.JSONDecodeError as e:
        click.echo(f"Invalid JSON: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('keys', nargs=-1, required=True)
@click.option('--output', type=click.File('w'), help='Output to file (JSON format)')
def bulk_get(keys, output):
    """Retrieve multiple values by keys."""
    try:
        client = get_client(False, None, None)
        results = client.bulk_get(list(keys))

        if output:
            json.dump(results, output, indent=2)
            click.echo(f"✓ Retrieved {len(results)} keys to {output.name}")
        else:
            for key, value in results.items():
                if value is not None:
                    click.echo(f"{key}: {json.dumps(value)}")
                else:
                    click.echo(f"{key}: (not found)", err=True)

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('keys', nargs=-1, required=True)
def bulk_delete(keys):
    """Delete multiple keys."""
    try:
        client = get_client(False, None, None)
        results = client.bulk_delete(list(keys))

        success_count = sum(1 for v in results.values() if v)
        fail_count = len(results) - success_count

        click.echo(f"✓ Deleted {success_count} keys")
        if fail_count > 0:
            click.echo(f"✗ Failed to delete {fail_count} keys", err=True)

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.option('--output', type=click.File('w'), help='Output to file (JSON format)')
def scan(output):
    """Scan all records across all shards."""
    try:
        client = get_client(False, None, None)
        results = client.scan()

        if output:
            json.dump(results, output, indent=2)
            click.echo(f"✓ Scanned {len(results)} keys to {output.name}")
        else:
            for key, value in results.items():
                click.echo(f"{key}: {json.dumps(value)}")

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.option('--json', 'output_json', is_flag=True, help='Output as JSON')
def capacity(output_json: bool):
    """Show capacity report for all shards."""
    try:
        client = get_client(False, None, None)
        report = client.get_capacity_report()

        if output_json:
            click.echo(json.dumps(report.to_dict(), indent=2))
        else:
            click.echo(f"\n=== Capacity Report ===\n")
            click.echo(f"Total Shards: {report.total_shards}")
            click.echo(f"Total Records: {report.total_records:,}")
            click.echo(f"Total Capacity: {report.total_capacity:,}")
            click.echo(f"Usage: {report.capacity_percentage:.1%}\n")

            click.echo(f"Shards by Status:")
            click.echo(f"  OK: {len(report.shards_by_status.get('ok', []))}")
            click.echo(f"  Warning (≥80%): {len(report.shards_by_status.get('warning', []))}")
            click.echo(f"  Critical (≥90%): {len(report.shards_by_status.get('critical', []))}\n")

            if report.needs_new_zone:
                click.echo("⚠ Recommendation: Create a new zone")
            if report.needs_new_account:
                click.echo("⚠ Recommendation: Create a new account")

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.option('--format', 'output_format', type=click.Choice(['table', 'json']), default='table')
def list_shards(output_format: str):
    """List all shards."""
    try:
        client = get_client(False, None, None)
        shards = client.list_shards()

        if output_format == 'json':
            shards_data = [s.to_dict() for s in shards]
            click.echo(json.dumps(shards_data, indent=2))
        else:
            table_data = []
            for shard in shards:
                table_data.append([
                    shard.zone_id[:20] + '...' if len(shard.zone_id) > 20 else shard.zone_id,
                    shard.zone_name,
                    shard.account_id[:12] + '...' if len(shard.account_id) > 12 else shard.account_id,
                    f"{shard.record_count:,}",
                    f"{shard.capacity_percentage:.1%}",
                ])

            headers = ['Zone ID', 'Zone Name', 'Account ID', 'Records', 'Capacity']
            click.echo(tabulate(table_data, headers=headers, tablefmt='grid'))

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@main.command()
@click.argument('zone_name')
def create_shard(zone_name: str):
    """Create a new shard (hosted zone)."""
    try:
        client = get_client(False, None, None)
        shard = client.create_shard(zone_name)

        click.echo(f"✓ Created shard:")
        click.echo(f"  Zone ID: {shard.zone_id}")
        click.echo(f"  Zone Name: {shard.zone_name}")
        click.echo(f"  Account: {shard.account_id}")

    except Route53ShardError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
