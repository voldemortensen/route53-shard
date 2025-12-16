"""Configuration and constants for Route53 sharding."""

# AWS Route53 Limits
MAX_HOSTED_ZONES_PER_ACCOUNT = 500
MAX_RECORDS_PER_ZONE = 10000

# Capacity thresholds (percentages)
CAPACITY_WARNING_THRESHOLD = 0.80  # 80%
CAPACITY_CRITICAL_THRESHOLD = 0.90  # 90%

# Shard configuration
VIRTUAL_NODES_PER_SHARD = 150  # For consistent hashing
DEFAULT_TTL = 300  # 5 minutes

# Metadata zone configuration
METADATA_ZONE_PREFIX = "r53db-meta"
METADATA_RECORD_TYPE = "TXT"

# Record configuration
DATA_RECORD_TYPE = "TXT"
MAX_TXT_RECORD_LENGTH = 255  # Per string, can have multiple strings
MAX_TXT_RECORD_TOTAL_LENGTH = 4000  # Total length across all strings

# Account creation
ACCOUNT_NAME_PREFIX = "r53db-shard"
