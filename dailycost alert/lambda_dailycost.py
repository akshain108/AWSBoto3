"""
AWS Lambda - Daily AWS Cost Alert

Checks the current month's AWS spend using Cost Explorer and sends an
SNS notification if the configured threshold is exceeded.

Recommended Trigger:
    Amazon EventBridge (Daily)
"""

import logging
import os
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

# ----------------------------------------------------
# Configuration
# ----------------------------------------------------
SNS_TOPIC_ARN = os.getenv("SNS_TOPIC_ARN")
THRESHOLD = float(os.getenv("THRESHOLD", "10"))
COST_METRIC = os.getenv("COST_METRIC", "UnblendedCost")

# ----------------------------------------------------
# AWS Clients
# ----------------------------------------------------
ce = boto3.client("ce")
sns = boto3.client("sns")

# ----------------------------------------------------
# Logging
# ----------------------------------------------------
logger = logging.getLogger()
logger.setLevel(logging.INFO)


def get_month_to_date_cost() -> float:
    """
    Returns the current month's AWS cost.
    """
    today = datetime.now(timezone.utc).date()

    start_date = today.replace(day=1).strftime("%Y-%m-%d")
    end_date = today.strftime("%Y-%m-%d")

    response = ce.get_cost_and_usage(
        TimePeriod={
            "Start": start_date,
            "End": end_date,
        },
        Granularity="MONTHLY",
        Metrics=[COST_METRIC],
    )

    amount = float(
        response["ResultsByTime"][0]["Total"][COST_METRIC]["Amount"]
    )

    return amount


def send_alert(current_cost: float) -> None:
    """
    Publish SNS notification.
    """
    message = f"""
AWS Cost Alert

Current Month Spend : ${current_cost:.2f}
Configured Threshold : ${THRESHOLD:.2f}

Your AWS costs have exceeded the configured spending limit.

Please review:
• Cost Explorer
• Running EC2 instances
• EBS volumes
• NAT Gateways
• Load Balancers
• S3 Storage
"""

    sns.publish(
        TopicArn=SNS_TOPIC_ARN,
        Subject="AWS Monthly Cost Alert",
        Message=message,
    )

    logger.info("SNS notification sent.")


def lambda_handler(event, context):
    """
    Lambda entry point.
    """
    if not SNS_TOPIC_ARN:
        raise ValueError("SNS_TOPIC_ARN environment variable is missing.")

    try:
        logger.info("Checking AWS month-to-date costs...")

        current_cost = get_month_to_date_cost()

        logger.info(
            "Current cost: $%.2f | Threshold: $%.2f",
            current_cost,
            THRESHOLD,
        )

        alert_sent = False

        if current_cost >= THRESHOLD:
            send_alert(current_cost)
            alert_sent = True

        logger.info("Execution completed successfully.")

        return {
            "statusCode": 200,
            "body": {
                "current_cost": current_cost,
                "threshold": THRESHOLD,
                "alert_sent": alert_sent,
            },
        }

    except ClientError as error:
        logger.exception("AWS API Error")

        return {
            "statusCode": 500,
            "body": {
                "error": str(error),
            },
        }

    except Exception as error:
        logger.exception("Unexpected error")

        return {
            "statusCode": 500,
            "body": {
                "error": str(error),
            },
        }
