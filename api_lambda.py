
import os
import uuid
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

import boto3
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum
from pydantic import BaseModel

from botocore.config import Config

s3 = boto3.client(
    "s3",
    region_name="ap-southeast-2",
    endpoint_url="https://s3.ap-southeast-2.amazonaws.com",
    config=Config(signature_version="s3v4")
)

dynamodb = boto3.resource("dynamodb")

BUCKET_NAME = os.environ["BUCKET_NAME"]
UPLOADS_TABLE = dynamodb.Table(os.environ["UPLOADS_TABLE"])
ALERTS_TABLE = dynamodb.Table(os.environ["ALERTS_TABLE"])

app = FastAPI(
    title="CyberPulse API",
    description="Cybersecurity Log Analysis and Threat Monitoring",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


class UploadRequest(BaseModel):
    filename: str


class AlertStatusRequest(BaseModel):
    status: str

class UploadFailureRequest(BaseModel):
    error: str = "S3 upload failed"

def scan_all(table):
    items = []
    response = table.scan()
    items.extend(response.get("Items", []))

    while "LastEvaluatedKey" in response:
        response = table.scan(
            ExclusiveStartKey=response["LastEvaluatedKey"]
        )
        items.extend(response.get("Items", []))

    return items

def mark_upload_failed(upload_id, error):
    try:
        UPLOADS_TABLE.update_item(
            Key={"upload_id": upload_id},
            UpdateExpression="SET #status = :failed, #error = :error",
            ConditionExpression="#status = :processing",
            ExpressionAttributeNames={
                "#status": "status",
                "#error": "error"
            },
            ExpressionAttributeValues={
                ":failed": "Failed",
                ":processing": "Processing",
                ":error": error[:500]
            }
        )

        return "Failed"

    except UPLOADS_TABLE.meta.client.exceptions.ConditionalCheckFailedException:
        response = UPLOADS_TABLE.get_item(
            Key={"upload_id": upload_id},
            ConsistentRead=True
        )

        item = response.get("Item")

        if not item:
            raise HTTPException(status_code=404, detail="Upload not found")

        return item.get("status", "Unknown")


@app.get("/")
def home():
    return {
        "message": "Welcome to CyberPulse API",
        "status": "Running"
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "CyberPulse Backend"
    }


@app.post("/api/upload")
def upload_logs(request: UploadRequest):
    filename = os.path.basename(request.filename.strip())

    if not filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is missing"
        )

    extension = os.path.splitext(filename)[1].lower()

    if extension not in [".csv", ".json"]:
        raise HTTPException(
            status_code=400,
            detail="Only CSV and JSON files are supported"
        )

    upload_id = str(uuid.uuid4())
    s3_key = f"uploads/{upload_id}/{filename}"
    uploaded_at = datetime.now(timezone.utc).isoformat()

    try:
        UPLOADS_TABLE.put_item(
            Item={
                "upload_id": upload_id,
                "filename": filename,
                "file_format": extension.replace(".", "").upper(),
                "total_logs": 0,
                "total_alerts": 0,
                "high_alerts": 0,
                "medium_alerts": 0,
                "status": "Processing",
                "uploaded_at": uploaded_at,
                "s3_key": s3_key
            },
            ConditionExpression="attribute_not_exists(upload_id)"
        )

        upload_url = s3.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": BUCKET_NAME,
                "Key": s3_key,
                "ContentType": (
                    "text/csv" if extension == ".csv"
                    else "application/json"
                )
            },
            ExpiresIn=300
        )

        return {
            "success": True,
            "upload_id": upload_id,
            "filename": filename,
            "file_format": extension.replace(".", "").upper(),
            "status": "Processing",
            "upload_url": upload_url,
            "s3_key": s3_key
        }

    except Exception as error:
        UPLOADS_TABLE.update_item(
            Key={"upload_id": upload_id},
            UpdateExpression="SET #status = :status, #error = :error",
            ExpressionAttributeNames={
                "#status": "status",
                "#error": "error"
            },
            ExpressionAttributeValues={
                ":status": "Failed",
                ":error": str(error)[:500]
            }
        )
        raise HTTPException(
            status_code=500,
            detail="Could not create the upload request"
        )

@app.patch("/api/uploads/{upload_id}/failed")
def fail_upload(upload_id: str, request: UploadFailureRequest):
    status = mark_upload_failed(
        upload_id,
        request.error or "S3 upload failed"
    )

    return {
        "success": True,
        "upload_id": upload_id,
        "status": status
    }

@app.get("/api/uploads")
def get_uploads():
    try:
        uploads = scan_all(UPLOADS_TABLE)
        current_time = datetime.now(timezone.utc)

        for item in uploads:
            if item.get("status") != "Processing":
                continue

            uploaded_at = item.get("uploaded_at", "")

            try:
                upload_time = datetime.fromisoformat(
                    uploaded_at.replace("Z", "+00:00")
                )

                if upload_time.tzinfo is None:
                    upload_time = upload_time.replace(
                        tzinfo=timezone.utc
                    )

                if current_time - upload_time > timedelta(minutes=10):
                    error_message = (
                        "Upload timed out. The file was not processed "
                        "within 10 minutes."
                    )

                    status = mark_upload_failed(
                        item["upload_id"],
                        error_message
                    )

                    item["status"] = status

                    if status == "Failed":
                        item["error"] = error_message

            except (ValueError, TypeError):
                continue

        uploads.sort(
            key=lambda item: item.get("uploaded_at", ""),
            reverse=True
        )

        return {
            "success": True,
            "uploads": [
                {
                    "id": item["upload_id"],
                    "filename": item.get("filename", ""),
                    "file_format": item.get("file_format", ""),
                    "total_logs": int(item.get("total_logs", 0)),
                    "total_alerts": int(item.get("total_alerts", 0)),
                    "high_alerts": int(item.get("high_alerts", 0)),
                    "medium_alerts": int(item.get("medium_alerts", 0)),
                    "uploaded_at": item.get("uploaded_at", ""),
                    "status": item.get("status", "Processing"),
                    "error": item.get("error", "")
                }
                for item in uploads
            ]
        }

    except Exception as error:
        print(f"GET /api/uploads ERROR: {repr(error)}")
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve uploads"
        )


@app.get("/api/alerts")
def get_alerts():
    try:
        alerts = scan_all(ALERTS_TABLE)

        alerts.sort(
            key=lambda item: item.get("detected_at", ""),
            reverse=True
        )

        return {
            "success": True,
            "alerts": [
                {
                    "id": item["alert_id"],
                    "upload_id": item.get("upload_id", ""),
                    "type": item.get("type", ""),
                    "description": item.get("description", ""),
                    "source_ip": item.get("source_ip", "Unknown"),
                    "severity": item.get("severity", "Low"),
                    "status": item.get("status", "Open"),
                    "detected_at": item.get("detected_at", "")
                }
                for item in alerts
            ]
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve alerts"
        )


@app.patch("/api/alerts/{alert_id}/status")
def update_alert_status(
    alert_id: str,
    request: AlertStatusRequest
):
    if request.status not in ["Open", "Resolved"]:
        raise HTTPException(
            status_code=400,
            detail="Status must be Open or Resolved"
        )

    try:
        response = ALERTS_TABLE.update_item(
            Key={"alert_id": alert_id},
            UpdateExpression="SET #status = :status",
            ConditionExpression="attribute_exists(alert_id)",
            ExpressionAttributeNames={
                "#status": "status"
            },
            ExpressionAttributeValues={
                ":status": request.status
            },
            ReturnValues="ALL_NEW"
        )

        return {
            "success": True,
            "message": "Alert status updated successfully",
            "alert": {
                "id": response["Attributes"]["alert_id"],
                "status": response["Attributes"]["status"]
            }
        }

    except ALERTS_TABLE.meta.client.exceptions.ConditionalCheckFailedException:
        raise HTTPException(
            status_code=404,
            detail="Alert not found"
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not update alert status"
        )


handler = Mangum(app)
