# Smart API Kill-Switch System - Architecture

## System Design

```
User/API Client
       ↓
   API Gateway (REST API)
       ↓
   Lambda (Main API)
       ↓
   DynamoDB (Config Check)
       ↓
   (kill_switch_active = true/false)
       ↓
   Return Response (200 OK or 429 Throttled)
```

## Automation Flow (When Abnormal Usage Detected)

```
CloudWatch Alarm (API Request Count >= 3/min)
       ↓
   SNS Topic (api-usage-alerts)
       ↓
   Kill-Switch Lambda (triggered)
       ↓
   DynamoDB (set kill_switch_active = true)
       ↓
   API Gateway (throttling updated)
       ↓
   Email Alert to Admin
       ↓
   API returns 429 (Too Many Requests)
```

## Components

### 1. Main API Lambda (`lambdas/main_api/app.py`)
- Handles incoming API requests
- Reads `kill_switch_active` from DynamoDB
- Returns 200 (OK) or 429 (Throttled)

### 2. Kill-Switch Lambda (`lambdas/kill_switch/app.py`)
- Triggered by SNS topic when alarm fires
- Updates DynamoDB state
- Modifies API Gateway throttling
- Logs actions for audit trail

### 3. DynamoDB Table (`api-usage-rules`)
- Stores API configuration
- Tracks kill-switch state
- Single item: `rule_id = GLOBAL`

### 4. CloudWatch Alarm
- Monitors API Gateway request count
- Threshold: >= 3 requests per 1 minute
- Actions: SNS notification

### 5. SNS Topic (`api-usage-alerts`)
- Sends email to admin
- Triggers kill-switch Lambda

### 6. API Gateway (REST)
- Public endpoint for API
- Resource: `/smart`
- Method: ANY (GET, POST, etc.)
- Integration: Lambda proxy

## Data Flow

**Request Path (Normal):**
1. API Gateway receives request → Lambda
2. Lambda reads DynamoDB config
3. If `kill_switch_active = false`, return 200 OK
4. Response returned to client

**Request Path (Blocked):**
1. API Gateway receives request → Lambda
2. Lambda reads DynamoDB config
3. If `kill_switch_active = true`, return 429 Throttled
4. Response returned to client

**Alert Flow (Abnormal Usage):**
1. CloudWatch detects spike (3+ requests/min)
2. Alarm triggers → SNS notification
3. SNS calls Kill-Switch Lambda
4. Lambda updates DynamoDB (`kill_switch_active = true`)
5. Lambda updates API Gateway throttling
6. Admin receives email alert
7. Subsequent API calls return 429

**Recovery Flow (Normal Usage):**
1. CloudWatch detects normal traffic
2. Alarm returns to OK state
3. SNS triggers Kill-Switch Lambda (OK action)
4. Lambda updates DynamoDB (`kill_switch_active = false`)
5. Lambda restores API Gateway throttling
6. API returns to normal operation

## Technologies Used

- **AWS Lambda** - Serverless compute
- **API Gateway** - REST API endpoint
- **DynamoDB** - NoSQL database
- **CloudWatch** - Monitoring and alarms
- **SNS** - Notifications
- **IAM** - Access control
- **Python 3.10** - Lambda code

## Security & Cost

- **Free Tier Safe**: All services within AWS Always Free quota
- **Least Privilege IAM**: Minimal permissions per Lambda
- **Auto-Scaling**: Handles traffic spikes automatically
- **No EC2/RDS**: Serverless = no infrastructure overhead

## Monitoring

- Lambda execution logs in CloudWatch Logs
- DynamoDB metrics in CloudWatch
- API Gateway request metrics
- CloudWatch Alarms for abnormal patterns
