"""
AWS Lambda - Automated EBS Snapshot Backup and Cleanup

Creates a snapshot of an EBS volume, tags it, and deletes snapshots
older than the configured retention period.

Designed to run on an Amazon EventBridge schedule.
"""

import logging
import os
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

# ----------------------------------------------------
# Configuration
# ----------------------------------------------------
VOLUME_ID = os.getenv("VOLUME_ID")
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "30"))

TAG_KEY = os.getenv("TAG_KEY", "CreatedBy")
TAG_VALUE = os.getenv("TAG_VALUE", "Lambda-Backup")

# ----------------------------------------------------
# AWS Client
# ----------------------------------------------------
ec2 = boto3.client("ec2")

# ----------------------------------------------------
# Logging
# ----------------------------------------------------
logger = logging.getLogger()
logger.setLevel(logging.INFO)


def create_snapshot(volume_id: str) -> str:
    """
    Create an EBS snapshot and tag it.

    Returns:
        Snapshot ID
    """
    response = ec2.create_snapshot(
        VolumeId=volume_id,
        Description=f"Automated backup - {datetime.now(timezone.utc).isoformat()}",
        TagSpecifications=[
            {
                "ResourceType": "snapshot",
                "Tags": [
                    {"Key": TAG_KEY, "Value": TAG_VALUE}
                ]
            }
        ],
    )

    snapshot_id = response["SnapshotId"]

    logger.info("Created snapshot %s", snapshot_id)

    return snapshot_id


def cleanup_old_snapshots(retention_days: int) -> list[str]:
    """
    Delete snapshots older than the retention period.

    Returns:
        List of deleted snapshot IDs.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

    response = ec2.describe_snapshots(
        OwnerIds=["self"],
        Filters=[
            {
                "Name": f"tag:{TAG_KEY}",
                "Values": [TAG_VALUE],
            }
        ],
    )

    deleted = []

    for snapshot in response["Snapshots"]:
        snapshot_id = snapshot["SnapshotId"]

        if snapshot["StartTime"] >= cutoff:
            continue

        try:
            ec2.delete_snapshot(SnapshotId=snapshot_id)
            deleted.append(snapshot_id)
            logger.info("Deleted snapshot %s", snapshot_id)

        except ClientError as error:
            logger.error(
                "Failed deleting snapshot %s: %s",
                snapshot_id,
                error,
            )

    return deleted


def lambda_handler(event, context):
    """
    Lambda entry point.
    """
    if not VOLUME_ID:
        raise ValueError("VOLUME_ID environment variable is required.")

    logger.info(
        "Starting backup | Volume=%s | Retention=%s days",
        VOLUME_ID,
        RETENTION_DAYS,
    )

    snapshot_id = create_snapshot(VOLUME_ID)
    deleted_snapshots = cleanup_old_snapshots(RETENTION_DAYS)

    logger.info(
        "Backup completed. Created=%s Deleted=%d",
        snapshot_id,
        len(deleted_snapshots),
    )

    return {
        "statusCode": 200,
        "body": {
            "created_snapshot": snapshot_id,
            "deleted_count": len(deleted_snapshots),
            "deleted_snapshots": deleted_snapshots,
        },
    }
