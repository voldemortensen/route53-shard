"""Account manager for AWS Organizations operations."""

import time
from typing import Optional, List, Dict, Any
import boto3
from botocore.exceptions import ClientError

from .config import ACCOUNT_NAME_PREFIX
from .exceptions import AccountCreationError


class AccountManager:
    """Manages AWS Organization accounts for sharding."""

    def __init__(self, session: Optional[boto3.Session] = None):
        """
        Initialize account manager.

        Args:
            session: Optional boto3 session. If None, uses default credentials.
        """
        self.session = session or boto3.Session()
        self.organizations = self.session.client('organizations')
        self.sts = self.session.client('sts')
        self._organization_id: Optional[str] = None

    @property
    def organization_id(self) -> Optional[str]:
        """Get the organization ID."""
        if not self._organization_id:
            try:
                response = self.organizations.describe_organization()
                self._organization_id = response['Organization']['Id']
            except ClientError:
                # Not in an organization
                return None
        return self._organization_id

    def is_organization_enabled(self) -> bool:
        """
        Check if AWS Organizations is enabled.

        Returns:
            True if in an organization, False otherwise
        """
        return self.organization_id is not None

    def create_account(
        self,
        account_name: Optional[str] = None,
        email: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a new AWS account in the organization.

        Args:
            account_name: Optional account name. If None, generates one.
            email: Email address for the account (required by AWS)

        Returns:
            Account information dictionary

        Raises:
            AccountCreationError: If account creation fails
        """
        if not self.is_organization_enabled():
            raise AccountCreationError("AWS Organizations is not enabled")

        if not email:
            raise AccountCreationError("Email address is required for account creation")

        # Generate account name if not provided
        if not account_name:
            timestamp = int(time.time())
            account_name = f"{ACCOUNT_NAME_PREFIX}-{timestamp}"

        try:
            response = self.organizations.create_account(
                Email=email,
                AccountName=account_name,
            )

            request_id = response['CreateAccountStatus']['Id']

            # Wait for account creation to complete
            return self._wait_for_account_creation(request_id)

        except ClientError as e:
            raise AccountCreationError(f"Failed to create account {account_name}: {e}")

    def _wait_for_account_creation(
        self,
        request_id: str,
        max_wait_seconds: int = 300,
        poll_interval: int = 10,
    ) -> Dict[str, Any]:
        """
        Wait for account creation to complete.

        Args:
            request_id: The create account request ID
            max_wait_seconds: Maximum time to wait in seconds
            poll_interval: Time between status checks in seconds

        Returns:
            Account information dictionary

        Raises:
            AccountCreationError: If creation fails or times out
        """
        start_time = time.time()

        while time.time() - start_time < max_wait_seconds:
            try:
                response = self.organizations.describe_create_account_status(
                    CreateAccountRequestId=request_id
                )
                status = response['CreateAccountStatus']

                if status['State'] == 'SUCCEEDED':
                    return {
                        'account_id': status['AccountId'],
                        'account_name': status['AccountName'],
                    }
                elif status['State'] == 'FAILED':
                    reason = status.get('FailureReason', 'Unknown error')
                    raise AccountCreationError(f"Account creation failed: {reason}")

                # Still in progress
                time.sleep(poll_interval)

            except ClientError as e:
                raise AccountCreationError(f"Failed to check account creation status: {e}")

        raise AccountCreationError("Account creation timed out")

    def list_accounts(self) -> List[Dict[str, Any]]:
        """
        List all accounts in the organization.

        Returns:
            List of account information dictionaries

        Raises:
            AccountCreationError: If listing fails
        """
        if not self.is_organization_enabled():
            raise AccountCreationError("AWS Organizations is not enabled")

        accounts = []
        try:
            paginator = self.organizations.get_paginator('list_accounts')

            for page in paginator.paginate():
                accounts.extend(page['Accounts'])

            return accounts

        except ClientError as e:
            raise AccountCreationError(f"Failed to list accounts: {e}")

    def get_account(self, account_id: str) -> Dict[str, Any]:
        """
        Get information about a specific account.

        Args:
            account_id: The account ID

        Returns:
            Account information dictionary

        Raises:
            AccountCreationError: If account retrieval fails
        """
        if not self.is_organization_enabled():
            raise AccountCreationError("AWS Organizations is not enabled")

        try:
            response = self.organizations.describe_account(AccountId=account_id)
            return response['Account']
        except ClientError as e:
            raise AccountCreationError(f"Failed to get account {account_id}: {e}")

    def assume_role_in_account(
        self,
        account_id: str,
        role_name: str = "OrganizationAccountAccessRole",
    ) -> boto3.Session:
        """
        Assume a role in another account to perform operations.

        Args:
            account_id: The account ID to assume role in
            role_name: The role name to assume (default: OrganizationAccountAccessRole)

        Returns:
            boto3.Session with assumed role credentials

        Raises:
            AccountCreationError: If role assumption fails
        """
        try:
            role_arn = f"arn:aws:iam::{account_id}:role/{role_name}"

            response = self.sts.assume_role(
                RoleArn=role_arn,
                RoleSessionName=f"route53-shard-{int(time.time())}",
            )

            credentials = response['Credentials']

            return boto3.Session(
                aws_access_key_id=credentials['AccessKeyId'],
                aws_secret_access_key=credentials['SecretAccessKey'],
                aws_session_token=credentials['SessionToken'],
            )

        except ClientError as e:
            raise AccountCreationError(f"Failed to assume role in account {account_id}: {e}")

    def get_shard_accounts(self) -> List[Dict[str, Any]]:
        """
        Get all accounts that are part of the Route53 sharding system.

        Returns:
            List of shard account information dictionaries
        """
        if not self.is_organization_enabled():
            return []

        accounts = self.list_accounts()
        return [
            acc for acc in accounts
            if acc['Name'].startswith(ACCOUNT_NAME_PREFIX)
        ]
