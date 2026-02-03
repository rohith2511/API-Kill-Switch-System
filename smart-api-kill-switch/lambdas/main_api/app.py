import json
import os
import time

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ["TABLE_NAME"]
CONFIG_KEY = os.environ.get("CONFIG_KEY", "GLOBAL")

_dynamodb = boto3.resource("dynamodb")
_table = _dynamodb.Table(TABLE_NAME)


def _get_config():
    # Fetch throttling configuration and kill-switch state.
    try:
        response = _table.get_item(Key={"rule_id": CONFIG_KEY})
        return response.get("Item")
    except ClientError as exc:
        print(f"Failed to read config: {exc}")
        return None


def handler(event, context):
    # Read current state from DynamoDB.
    config = _get_config() or {}

    # Block requests while kill-switch is active.
    if config.get("kill_switch_active") is True:
        return {
            "statusCode": 429,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(
                {
                    "message": "API temporarily throttled due to abnormal usage.",
                    "requestId": getattr(context, "aws_request_id", "n/a"),
                }
            ),
        }

    response_body = {
        "message": "Hello from Smart API Kill-Switch!",
        "path": event.get("path"),
        "httpMethod": event.get("httpMethod"),
        "requestId": getattr(context, "aws_request_id", "n/a"),
        "timestamp": int(time.time()),
    }

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(response_body),
    }
