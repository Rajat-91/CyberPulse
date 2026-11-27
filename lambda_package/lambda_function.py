
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from urllib.parse import unquote_plus

import boto3

from worker.log_parser import parse_log_file
from worker.detection_rules import analyze_logs


s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")

UPLOADS_TABLE = os.environ["UPLOADS_TABLE"]
ALERTS_TABLE = os.environ["ALERTS_TABLE"]

uploads_table = dynamodb.Table(UPLOADS_TABLE)
alerts_table = dynamodb.Table(ALERTS_TABLE)


def lambda_handler(event, context):
    results = []

    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        object_key = unquote_plus(record["s3"]["object"]["key"])

        parts = object_key.split("/", 2)

        if len(parts) != 3 or parts[0] != "uploads":
            raise ValueError(
                f"Invalid S3 object key: {object_key}"
            )

        upload_id = parts[1]
        filename = parts[2]
        extension = os.path.splitext(filename)[1].lower()

        if extension not in [".csv", ".json"]:
            raise ValueError(
                "Only CSV and JSON files are supported"
            )

        temporary_path = None

        try:
            response = s3.get_object(
                Bucket=bucket,
                Key=object_key
            )

            content = response["Body"].read()

            if not content:
                raise ValueError("Uploaded file is empty")

            if len(content) > 10 * 1024 * 1024:
                raise ValueError("File exceeds 10 MB")

            with tempfile.NamedTemporaryFile(
                mode="wb",
                suffix=extension,
                delete=False
            ) as temporary_file:
                temporary_file.write(content)
                temporary_path = temporary_file.name

            events = parse_log_file(temporary_path)
            alerts = analyze_logs(events)

            high_alerts = sum(
                1 for alert in alerts
                if alert["severity"] == "High"
            )

            medium_alerts = sum(
                1 for alert in alerts
                if alert["severity"] == "Medium"
            )

            detected_at = datetime.now(
                timezone.utc
            ).isoformat()

            for alert in alerts:
                alerts_table.put_item(
                    Item={
                        "alert_id": str(uuid.uuid4()),
                        "upload_id": upload_id,
                        "type": alert.get("type", "Unknown threat"),
                        "description": alert.get("description", ""),
                        "source_ip": alert.get("source_ip", "Unknown"),
                        "severity": alert.get("severity", "Low"),
                        "status": "Open",
                        "detected_at": detected_at
                    }
                )

            uploads_table.update_item(
                Key={"upload_id": upload_id},
                UpdateExpression=(
                    "SET #status = :status, "
                    "total_logs = :logs, "
                    "total_alerts = :alerts, "
                    "high_alerts = :high, "
                    "medium_alerts = :medium, "
                    "processed_at = :processed"
                ),
                ExpressionAttributeNames={
                    "#status": "status"
                },
                ExpressionAttributeValues={
                    ":status": "Completed",
                    ":logs": len(events),
                    ":alerts": len(alerts),
                    ":high": high_alerts,
                    ":medium": medium_alerts,
                    ":processed": detected_at
                }
            )

            results.append({
                "upload_id": upload_id,
                "status": "Completed",
                "total_logs": len(events),
                "total_alerts": len(alerts)
            })

        except Exception as error:
            uploads_table.update_item(
                Key={"upload_id": upload_id},
                UpdateExpression="SET #status = :status, error = :error",
                ExpressionAttributeNames={
                    "#status": "status"
                },
                ExpressionAttributeValues={
                    ":status": "Failed",
                    ":error": str(error)[:500]
                }
            )

            raise

        finally:
            if temporary_path and os.path.exists(temporary_path):
                os.remove(temporary_path)

    return {
        "statusCode": 200,
        "body": json.dumps(results)
    }
