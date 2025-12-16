# Route53 Shard

Use AWS Route53 as a sharded database with automatic scaling across hosted zones and AWS accounts.

## Overview

Route53 Shard is a Python library and CLI tool that leverages AWS Route53 TXT records as a distributed key-value store. It automatically shards data across multiple hosted zones and AWS accounts to work within AWS limits:

- **500 hosted zones per account**
- **10,000 records per hosted zone**

### Features

- **Automatic Sharding**: Uses consistent hashing to distribute data evenly across zones
- **Auto-scaling**: Automatically creates new zones and accounts when capacity thresholds are reached
- **CRUD Operations**: Simple put/get/update/delete interface
- **Bulk Operations**: Efficient batch operations for multiple keys
- **Query Support**: Scan across all shards
- **Capacity Monitoring**: Real-time capacity tracking and reporting
- **Multi-account Support**: Seamlessly spans AWS Organizations accounts
- **CLI & Library**: Use as a command-line tool or import as a library

## Installation

### Using uv (recommended)

```bash
git clone <repository-url>
cd route53-shard
uv sync
```

### Using pip

```bash
pip install route53-shard
```

## Quick Start

### Command Line Interface

#### Store and retrieve data

```bash
# Store a simple value
route53-shard put user:123 "John Doe"

# Store JSON data
route53-shard put user:123 '{"name": "John", "email": "john@example.com"}' --json-value

# Retrieve a value
route53-shard get user:123

# Update a value
route53-shard update user:123 '{"name": "John Doe", "email": "john@example.com"}' --json-value

# Delete a value
route53-shard delete user:123

# Check if a key exists
route53-shard exists user:123
```

#### Bulk operations

```bash
# Bulk put from JSON file
cat data.json
{
  "user:1": {"name": "Alice"},
  "user:2": {"name": "Bob"},
  "user:3": {"name": "Charlie"}
}

route53-shard bulk-put data.json

# Bulk get
route53-shard bulk-get user:1 user:2 user:3

# Bulk delete
route53-shard bulk-delete user:1 user:2 user:3
```

#### Capacity management

```bash
# View capacity report
route53-shard capacity

# List all shards
route53-shard list-shards

# Create a new shard manually
route53-shard create-shard shard2.example.com
```

#### Scan all data

```bash
# Scan and output all records
route53-shard scan

# Scan to file
route53-shard scan --output data.json
```

### Python Library

#### Basic usage

```python
from route53_shard import Route53ShardClient

# Initialize client (auto-discovers existing zones)
client = Route53ShardClient(auto_scale=True)
client.initialize()

# Store data
client.put('user:123', {'name': 'John', 'email': 'john@example.com'})

# Retrieve data
user = client.get('user:123')
print(user)  # {'name': 'John', 'email': 'john@example.com'}

# Update data
client.update('user:123', {'name': 'John Doe', 'email': 'john@example.com'})

# Delete data
client.delete('user:123')

# Check existence
if client.exists('user:123'):
    print('User exists')
```

#### Bulk operations

```python
# Bulk put
data = {
    'user:1': {'name': 'Alice'},
    'user:2': {'name': 'Bob'},
    'user:3': {'name': 'Charlie'},
}
results = client.bulk_put(data)

# Bulk get
keys = ['user:1', 'user:2', 'user:3']
values = client.bulk_get(keys)

# Bulk delete
results = client.bulk_delete(keys)
```

#### Capacity monitoring

```python
# Get capacity report
report = client.get_capacity_report()
print(f"Total shards: {report.total_shards}")
print(f"Total records: {report.total_records}")
print(f"Capacity: {report.capacity_percentage:.1%}")

# List shards
for shard in client.list_shards():
    print(f"{shard.zone_name}: {shard.capacity_percentage:.1%} used")

# Create a new shard
shard = client.create_shard('shard2.example.com')
```

#### Advanced configuration

```python
import time

# Custom zone name generator
def my_zone_generator():
    timestamp = int(time.time())
    return f"myapp-shard-{timestamp}.example.com"

# Initialize with custom configuration
client = Route53ShardClient(
    auto_scale=True,
    zone_name_generator=my_zone_generator,
    new_account_email='aws-accounts@example.com',
)

# Initialize with specific zones (skip auto-discovery)
client.initialize(zone_configs=[
    {'zone_id': 'Z1234567890ABC', 'zone_name': 'shard1.example.com'},
    {'zone_id': 'Z0987654321XYZ', 'zone_name': 'shard2.example.com'},
])
```

#### Scan all data

```python
# Scan all records across all shards
all_data = client.scan()
for key, value in all_data.items():
    print(f"{key}: {value}")
```

## Architecture

### Components

1. **Shard Manager**: Implements consistent hashing for even data distribution
2. **Zone Manager**: Handles Route53 hosted zone operations
3. **Account Manager**: Manages AWS Organizations accounts
4. **Record Manager**: Provides CRUD operations interface
5. **Capacity Monitor**: Tracks usage and triggers auto-scaling

### Data Storage

- Keys are hashed and stored as TXT records
- Values are JSON-encoded and base64-encoded
- Record names format: `<hash>.<sanitized-key>.<zone-name>`
- Maximum value size: ~4KB (TXT record limit)

### Sharding Strategy

- Uses MurmurHash3 for consistent hashing
- 150 virtual nodes per shard for even distribution
- Automatic rebalancing when new shards are added
- Minimal data movement on scale-up

### Auto-scaling

- Monitors capacity at 80% (warning) and 90% (critical) thresholds
- Creates new zones when any shard reaches 90% capacity
- Creates new AWS accounts when all accounts reach 500 zones
- Seamless cross-account operations via IAM role assumption

## AWS Setup

### Prerequisites

1. **AWS Credentials**: Configure AWS credentials with appropriate permissions
2. **Route53 Permissions**: Ability to create/manage hosted zones
3. **AWS Organizations** (optional): For multi-account sharding

### Required IAM Permissions

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "route53:CreateHostedZone",
        "route53:DeleteHostedZone",
        "route53:GetHostedZone",
        "route53:ListHostedZones",
        "route53:ListResourceRecordSets",
        "route53:ChangeResourceRecordSets",
        "route53:GetChange"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "organizations:CreateAccount",
        "organizations:DescribeAccount",
        "organizations:DescribeOrganization",
        "organizations:DescribeCreateAccountStatus",
        "organizations:ListAccounts"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "sts:AssumeRole"
      ],
      "Resource": "arn:aws:iam::*:role/OrganizationAccountAccessRole"
    }
  ]
}
```

### Setting up AWS Organizations

1. Enable AWS Organizations in your management account
2. Ensure `OrganizationAccountAccessRole` exists in member accounts
3. Provide email addresses for new account creation

## Configuration

### Environment Variables

```bash
# AWS credentials (standard AWS SDK)
export AWS_ACCESS_KEY_ID=your_access_key
export AWS_SECRET_ACCESS_KEY=your_secret_key
export AWS_DEFAULT_REGION=us-east-1

# Optional: Use AWS profile
export AWS_PROFILE=your_profile
```

### CLI Configuration

Auto-scaling with custom zone names:

```bash
route53-shard put user:123 "John" \
  --auto-scale \
  --zone-template "myapp-shard-{timestamp}.example.com" \
  --account-email "aws-accounts@example.com"
```

## Limits and Considerations

### AWS Limits

- **Hosted Zones**: 500 per account (soft limit, can be increased)
- **Records per Zone**: 10,000 (hard limit)
- **TXT Record Size**: ~4KB total (255 bytes per string, multiple strings allowed)
- **API Rate Limits**: Route53 API has rate limits on write operations

### Performance

- **Write Performance**: Limited by Route53 API rate limits (~5 requests/sec)
- **Read Performance**: DNS resolution is fast, but API calls are slower
- **Bulk Operations**: More efficient than individual operations
- **Scan Operations**: Slow for large datasets (requires listing all records in all zones)

### Costs

- **Hosted Zone**: $0.50 per zone per month
- **Queries**: First 1 billion queries/month: $0.40 per million
- **Record Changes**: No additional charge beyond API usage

For 500 zones across 10 accounts = $2,500/month in hosting costs alone.

### Best Practices

1. **Use bulk operations** when possible to reduce API calls
2. **Monitor capacity** regularly to avoid hitting limits
3. **Set appropriate TTLs** based on your data volatility
4. **Consider costs** - Route53 sharding is expensive at scale
5. **Not for high-frequency writes** - API rate limits apply
6. **Not a replacement** for traditional databases - use for specific use cases

## Use Cases

### When to use Route53 Shard

- Distributed configuration management
- Feature flags across regions
- DNS-based service discovery data
- Metadata storage for DNS-routed applications
- Testing and experimentation with distributed systems

### When NOT to use Route53 Shard

- High-frequency writes (>5/sec)
- Cost-sensitive applications
- Large binary data storage
- Traditional OLTP workloads
- Real-time analytics

## Development

### Running tests

```bash
# Install dev dependencies
uv add --dev pytest pytest-cov moto

# Run tests
uv run pytest

# Run with coverage
uv run pytest --cov=route53_shard
```

### Project structure

```
route53-shard/
├── src/
│   └── route53_shard/
│       ├── __init__.py
│       ├── client.py              # Main client interface
│       ├── zone_manager.py        # Route53 operations
│       ├── account_manager.py     # AWS Organizations
│       ├── shard_manager.py       # Consistent hashing
│       ├── record_manager.py      # CRUD operations
│       ├── capacity_monitor.py    # Capacity tracking
│       ├── cli.py                 # CLI interface
│       ├── config.py              # Configuration
│       └── exceptions.py          # Custom exceptions
├── tests/
├── pyproject.toml
└── README.md
```

## Troubleshooting

### Common Issues

**Issue**: "No shards available"
- **Solution**: Initialize client with existing zones or create initial zone

**Issue**: "Failed to assume role in account"
- **Solution**: Ensure OrganizationAccountAccessRole exists and has correct permissions

**Issue**: "Account creation timed out"
- **Solution**: AWS account creation can take several minutes; increase timeout or check AWS console

**Issue**: "Rate limit exceeded"
- **Solution**: Implement exponential backoff or reduce write frequency

## License

MIT License - see LICENSE file for details

## Contributing

Contributions welcome! Please open an issue or submit a pull request.

## Acknowledgments

- Built with [boto3](https://boto3.amazonaws.com/v1/documentation/api/latest/index.html)
- Uses [MurmurHash3](https://github.com/hajimes/mmh3) for consistent hashing
- CLI powered by [Click](https://click.palletsprojects.com/)
