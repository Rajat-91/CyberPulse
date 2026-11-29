# CyberPulse
### See the Signals. Detect the Threats.

CyberPulse is a cloud-based cybersecurity log analysis and threat monitoring system. It analyzes uploaded CSV and JSON security logs, identifies suspicious activities using predefined detection rules, and generates security alerts with severity levels.

## Features

- Upload security logs in CSV and JSON formats.
- Automatically store uploaded files in Amazon S3.
- Parse and normalize log records.
- Detect suspicious activities using rule-based detection.
- Identify repeated failed login attempts and multiple account failures.
- Generate security alerts with severity information.
- Store upload records and alerts in Amazon DynamoDB.
- Monitor uploads and alerts through an interactive React dashboard.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite |
| Backend | Python, FastAPI |
| API Adapter | Mangum |
| Cloud Platform | AWS |
| Frontend Hosting | Amazon EC2 |
| Object Storage | Amazon S3 |
| Serverless Computing | AWS Lambda |
| Database | Amazon DynamoDB |

## AWS Architecture

CyberPulse uses the following AWS services:

- **Amazon EC2:** Hosts the React frontend.
- **AWS Lambda (API):** Runs the FastAPI backend through a Lambda Function URL.
- **Amazon S3:** Stores uploaded CSV and JSON log files.
- **AWS Lambda (Worker):** Processes uploaded files and runs the detection engine.
- **Amazon DynamoDB:** Stores upload records and generated security alerts.

### Processing Workflow

1. The user uploads a log file through the React dashboard.
2. The backend generates a pre-signed S3 upload URL.
3. The frontend uploads the file directly to Amazon S3.
4. An S3 object-created event triggers the processing Lambda.
5. The worker parses and normalizes the log records.
6. The detection engine applies predefined security rules.
7. Upload information and generated alerts are saved in DynamoDB.
8. The frontend retrieves and displays the results through the API.

## Project Structure

```text
CyberPulse/
├── backend/
├── frontend/
├── worker/
├── lambda_package/
├── sample_logs/
├── api_lambda.py
├── lambda_function.py
├── .gitignore
└── README.md
```

## Supported Log Formats

- CSV
- JSON

## Detection Capabilities

The implemented rule-based detection engine identifies suspicious patterns such as:

- Repeated failed login attempts.
- Multiple account failures.
- Other suspicious activities covered by the configured detection rules.

Alerts are generated with severity information and stored for monitoring.

## Cloud Deployment

The application is deployed on AWS in the `ap-southeast-2` (Sydney) region.

The deployed resources include:

- Amazon EC2 for frontend hosting.
- AWS Lambda for API and background processing.
- Amazon S3 for uploaded log storage.
- Amazon DynamoDB for upload and alert records.

## Testing

The application was tested with sample log files.

| Test File | Log Records | Generated Alerts |
|---|---:|---:|
| detection_test.csv | 9 | 3 |
| sample_logs.csv | 7 | 3 |

The tests demonstrated successful log processing and generation of security alerts.

## Repository Setup

Clone the repository:

```bash
git clone https://github.com/Rajat-91/CyberPulse.git
cd CyberPulse
```

Install the backend and frontend dependencies using the dependency files included in their respective folders.

For local development, start the FastAPI backend using the project's configured Uvicorn entry point, then start the frontend using:

```bash
cd frontend
npm install
npm run dev
```

The frontend development server is typically available at:

```text
http://localhost:5173
```

For AWS deployment, configure the required environment variables and IAM permissions for the API and worker Lambda functions. Do not commit AWS credentials or secret configuration files.

## Project Objective

CyberPulse demonstrates how cloud computing and automated log analysis can be combined to create a practical cybersecurity monitoring solution.

The project focuses on cloud-based storage, serverless log processing, rule-based threat detection, alert generation and centralized monitoring.

---

**CyberPulse – Cloud-Based Cybersecurity Log Analysis and Threat Monitoring System**
