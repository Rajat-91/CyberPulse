# CyberPulse
### See the Signals. Detect the Threats.

CyberPulse is a cloud-based cybersecurity log analysis and threat monitoring system. Users upload CSV or JSON security logs; the files are stored in Amazon S3, processed by an AWS Lambda worker, checked against predefined detection rules, and the resulting alerts are shown in a React dashboard.

Detection is **rule-based**. The project does not include a trained machine-learning classifier.

## Features

- Upload CSV and JSON logs through a web dashboard (maximum 10 MB per file).
- Direct browser-to-S3 upload using pre-signed URLs.
- Automatic processing with an S3-triggered Lambda worker.
- Log parsing and normalization (several common field names are accepted).
- Four rule-based detections that generate alerts with severity levels.
- Upload history and alerts stored in DynamoDB; alerts can be marked `Open` or `Resolved`.

## Architecture

```mermaid
flowchart LR
    U[User / React dashboard on EC2] -->|1. POST /api/upload| A[API Lambda<br/>FastAPI + Mangum]
    A -->|2. upload record + pre-signed URL| U
    U -->|3. PUT file| S3[(Amazon S3<br/>uploads/)]
    S3 -->|4. ObjectCreated event| W[Worker Lambda]
    W -->|5. parse, normalize, detect| W
    W -->|6. save uploads and alerts| D[(Amazon DynamoDB)]
    A <-->|7. read uploads and alerts| D
    U -->|8. GET /api/uploads, /api/alerts| A
```

| Layer | Technology |
|---|---|
| Frontend | React, Vite, Recharts (hosted on Amazon EC2) |
| API | Python, FastAPI, Mangum (AWS Lambda + Function URL) |
| Storage | Amazon S3 |
| Processing | AWS Lambda (worker) |
| Database | Amazon DynamoDB |
| Region | `ap-southeast-2` (Sydney) |

## Detection rules

| Rule | Severity | Triggers when |
|---|---|---|
| Repeated Failed Logins | High | 5 or more failed logins from one IP within 1 minute |
| Multiple Account Failures | High | Failed logins from one IP against 3 or more different usernames |
| Unusual Request Volume | Medium | 20 or more requests from one IP within 1 minute |
| Unauthorized Access | High | An event with status `401`, `403`, `unauthorized`, `forbidden` or `denied` (one alert per event) |

Thresholds live in `worker/detection_rules.py`.

## Supported log format

CSV with a header row, or JSON (a list of objects, or an object with a `logs` or `events` list). The normalizer recognizes these fields (first match wins):

| Field | Accepted names |
|---|---|
| timestamp | `timestamp`, `time`, `date`, `@timestamp` |
| source IP | `source_ip`, `src_ip`, `ip`, `client_ip`, `ip_address` |
| username | `username`, `user`, `account`, `user_id` |
| action | `action`, `event`, `event_type`, `activity` |
| status | `status`, `result`, `outcome` |
| endpoint | `endpoint`, `url`, `path`, `request` |

Examples are in `sample_logs/`.

## API

Base URL: the API Lambda's Function URL.

| Method | Path | Description |
|---|---|---|
| GET | `/` , `/api/health` | Service check |
| POST | `/api/upload` | Body `{"filename": "x.csv"}`. Creates an upload record and returns a pre-signed S3 `upload_url` |
| PATCH | `/api/uploads/{upload_id}/failed` | Marks a `Processing` upload as `Failed` (used when the S3 upload fails) |
| GET | `/api/uploads` | Lists uploads. Uploads still `Processing` after 10 minutes are marked `Failed` |
| GET | `/api/alerts` | Lists alerts, newest first |
| PATCH | `/api/alerts/{alert_id}/status` | Body `{"status": "Open" or "Resolved"}` |

## Project structure

```text
CyberPulse/
├── api_lambda.py          # API Lambda (FastAPI + Mangum)  -> handler: api_lambda.handler
├── lambda_function.py     # Worker Lambda                  -> handler: lambda_function.lambda_handler
├── worker/                # Parser, normalizer, detection rules, tests
├── frontend/              # React + Vite dashboard
├── sample_logs/           # Example CSV / JSON logs
├── backend/               # Legacy local backend (PostgreSQL); not used by the AWS deployment
├── requirements.txt       # Dependencies for the API Lambda
└── build_lambda.sh        # Builds build/api.zip and build/worker.zip
```

## AWS deployment

Replace the example names with your own. Region: `ap-southeast-2`.

1. **S3 bucket** (for example `cyberpulse-logs-rajat91-2026`). Keep public access blocked and add a CORS rule so the browser can upload with pre-signed URLs:
   ```json
   [{
     "AllowedMethods": ["PUT"],
     "AllowedOrigins": ["http://<your-frontend-address>"],
     "AllowedHeaders": ["*"],
     "MaxAgeSeconds": 3000
   }]
   ```
2. **DynamoDB tables** (on-demand capacity): `CyberPulseUploads` with partition key `upload_id` (String) and `CyberPulseAlerts` with partition key `alert_id` (String).
3. **Build the packages:** `./build_lambda.sh` (set `PY_VERSION` and `ARCH` to match your Lambda settings).
4. **API Lambda** (`cyberpulse-api`): upload `build/api.zip`, handler `api_lambda.handler`. Create a **Function URL** with auth type `NONE`. Leave the Function URL's own CORS setting off, because FastAPI already sends the CORS headers.
5. **Worker Lambda**: upload `build/worker.zip`, handler `lambda_function.lambda_handler`. Suggested settings: 256 MB memory, 60 s timeout.
6. **S3 trigger:** on the bucket, add an event notification for `All object create events`, prefix `uploads/`, destination the worker Lambda.
7. **Environment variables** (both functions): `UPLOADS_TABLE`, `ALERTS_TABLE`. API Lambda only: `BUCKET_NAME`.
8. **IAM** (least privilege; both roles also need `AWSLambdaBasicExecutionRole` for logs):

   | Role | Allowed actions |
   |---|---|
   | API Lambda | `s3:PutObject` on `bucket/uploads/*`; `dynamodb:PutItem`, `GetItem`, `UpdateItem`, `Scan` on the uploads table; `dynamodb:Scan`, `UpdateItem` on the alerts table |
   | Worker Lambda | `s3:GetObject` on `bucket/uploads/*`; `dynamodb:UpdateItem` on the uploads table; `dynamodb:PutItem` on the alerts table |

9. **Frontend:** in `frontend/`, copy `.env.example` to `.env`, set `VITE_API_URL` to the Function URL, then run `npm install` and `npm run build`. Serve `dist/` from EC2 (for example with Nginx). Use an Elastic IP so the address does not change when the instance restarts.

## Local development

Worker logic tests (no AWS needed):

```bash
cd worker
python test_engine.py
python test_parser.py
```

Frontend against a deployed API:

```bash
cd frontend
cp .env.example .env     # set VITE_API_URL
npm install
npm run dev              # http://localhost:5173
```

## Testing

| Test file | Log records | Alerts | Alert types |
|---|---:|---:|---|
| `detection_test.csv` | 9 | 3 | Repeated Failed Logins, Unauthorized Access, Multiple Account Failures (all High) |
| `sample_logs/sample_logs.csv` | 7 | 3 | Repeated Failed Logins, Unauthorized Access x2 (all High) |
| `sample_logs/all_rules_test.csv` / `.json` | 29 | 5 | All four rules: 4 High, 1 Medium |

These counts come from running the detection engine locally. For a live check, upload each file in the dashboard and compare the alerts.

## Security notes

- Never commit AWS credentials, `.env` files or secrets (they are listed in `.gitignore`).
- Uploads use short-lived (5 minute) pre-signed URLs, so no AWS credentials reach the browser.
- The API currently allows all CORS origins and has no authentication. Before any real use, restrict CORS to the frontend domain and add authentication.

## Limitations and future work

- Handles uploaded files only; it is not continuous live monitoring.
- Fixed rule thresholds; no machine-learning detection.
- The API reads DynamoDB with `Scan`, which suits demo-scale data. Larger data would need queries with indexes.
- Possible next steps: more rules and log formats, alert filtering and reports, authentication and access control.

---

**CyberPulse: Cloud-Based Cybersecurity Log Analysis and Threat Monitoring System**
