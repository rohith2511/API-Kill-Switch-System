import json
import os
import time

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ["TABLE_NAME"]
CONFIG_KEY = os.environ.get("CONFIG_KEY", "GLOBAL")
REST_API_ID = os.environ["REST_API_ID"]
STAGE_NAME = os.environ["STAGE_NAME"]

KILL_RATE_LIMIT = float(os.environ.get("KILL_RATE_LIMIT", "0.1"))
KILL_BURST_LIMIT = int(os.environ.get("KILL_BURST_LIMIT", "1"))

_dynamodb = boto3.resource("dynamodb")
_table = _dynamodb.Table(TABLE_NAME)
_apigw = boto3.client("apigateway")


def _load_config():
    # Load normal throttling limits from DynamoDB.
    try:
        response = _table.get_item(Key={"rule_id": CONFIG_KEY})
        return response.get("Item") or {}
    except ClientError as exc:
        print(f"Failed to load config: {exc}")
        return {}


def _save_state(active: bool):
    # Persist kill-switch state for visibility and API Lambda checks.
    try:
        _table.update_item(
            Key={"rule_id": CONFIG_KEY},
            UpdateExpression="SET kill_switch_active = :active, last_updated = :ts",
            ExpressionAttributeValues={":active": active, ":ts": int(time.time())},
        )
    except ClientError as exc:
        print(f"Failed to update state: {exc}")


def _update_throttle(rate_limit: float, burst_limit: int):
    # Update stage-level throttling for all methods.
    patches = [
        {
            "op": "replace",
            "path": "/~1*~1*/throttling/rateLimit",
            "value": str(rate_limit),
        },
        {
            "op": "replace",
            "path": "/~1*~1*/throttling/burstLimit",
            "value": str(burst_limit),
        },
    ]

    return _apigw.update_stage(
        restApiId=REST_API_ID,
        stageName=STAGE_NAME,
        patchOperations=patches,
    )


def _extract_alarm_state(event):
    # Supports SNS-wrapped CloudWatch alarm events and direct alarm events.
    if "Records" in event and event["Records"]:
        sns = event["Records"][0].get("Sns")
        if sns and "Message" in sns:
            try:
                payload = json.loads(sns["Message"])
                return payload.get("NewStateValue")
            except json.JSONDecodeError:
                return None
    if "detail" in event:
        return event["detail"].get("state", {}).get("value")
    return None


def handler(event, context):
    # Toggle kill-switch based on alarm state.
    alarm_state = _extract_alarm_state(event)
    if alarm_state not in {"ALARM", "OK"}:
        print("Ignoring event without alarm state.")
        return {"status": "ignored"}

    config = _load_config()
    normal_rate = float(config.get("rate_limit", 5))
    normal_burst = int(config.get("burst_limit", 10))

    if alarm_state == "ALARM":
        _update_throttle(KILL_RATE_LIMIT, KILL_BURST_LIMIT)
        _save_state(True)
        return {
            "status": "kill-switch-activated",
            "rate_limit": KILL_RATE_LIMIT,
            "burst_limit": KILL_BURST_LIMIT,
        }

    _update_throttle(normal_rate, normal_burst)
    _save_state(False)
    return {
        "status": "kill-switch-deactivated",
        "rate_limit": normal_rate,
        "burst_limit": normal_burst,
    }
