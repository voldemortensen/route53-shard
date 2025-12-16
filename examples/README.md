# Route53 Shard Examples

This directory contains example scripts demonstrating various features of Route53 Shard.

## Prerequisites

1. AWS credentials configured (via environment variables, AWS CLI, or IAM role)
2. Appropriate IAM permissions (see main README for details)
3. At least one Route53 hosted zone (will be auto-discovered)

## Running Examples

### Basic Usage

Simple CRUD operations and capacity monitoring:

```bash
uv run python examples/basic_usage.py
```

This example demonstrates:
- Client initialization
- Storing data (put)
- Retrieving data (get)
- Checking existence
- Bulk operations
- Capacity reporting
- Listing shards

### Advanced Usage

More complex scenarios and configurations:

```bash
uv run python examples/advanced_usage.py
```

This example demonstrates:
- Custom zone name generation
- Storing various data types (strings, numbers, complex objects)
- Bulk operations with many records
- Scanning all data
- Detailed capacity monitoring
- Per-shard breakdown

## Important Notes

### Cost Awareness

These examples will create and use Route53 hosted zones, which cost **$0.50 per zone per month**. Make sure to clean up test zones after running examples.

### API Rate Limits

Route53 has API rate limits. If you run these examples frequently or with large datasets, you may hit rate limits.

### Cleanup

Both examples include cleanup code to delete test data, but they **do not delete hosted zones**. You'll need to manually delete test zones using:

```bash
# List zones
aws route53 list-hosted-zones

# Delete a zone (after removing all records except NS and SOA)
aws route53 delete-hosted-zone --id /hostedzone/ZONE_ID
```

Or use the AWS Console to delete zones.

## Modifying Examples

Feel free to modify these examples to test your specific use cases:

1. Change zone names and domain patterns
2. Adjust data structures and sizes
3. Test different capacity thresholds
4. Experiment with multi-account setups (requires AWS Organizations)

## Troubleshooting

**Error: "No shards available"**
- Ensure you have at least one Route53 hosted zone
- Or create one manually via AWS Console or CLI

**Error: "AWS credentials not configured"**
- Configure AWS credentials using `aws configure`
- Or set environment variables: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`

**Error: "Access denied"**
- Verify your IAM permissions (see main README)
- Ensure you have Route53 permissions

## Next Steps

After running these examples, check out:

- The CLI documentation in the main README
- The API reference for library usage
- AWS IAM permissions required for production use
