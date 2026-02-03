# Deployment Guide

## Prerequisites

- AWS Account (Free Tier eligible)
- AWS CLI configured (or use Console)
- Python 3.10+
- Basic understanding of AWS services

## Step-by-Step Deployment

### 1. Create DynamoDB Table

```bash
aws dynamodb create-table \
  --table-name api-usage-rules \
  --attribute-definitions AttributeName=rule_id,AttributeType=S \
  --key-schema AttributeName=rule_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region us-east-1
```

### 2. Seed DynamoDB Item

```bash
aws dynamodb put-item \
  --table-name api-usage-rules \
  --item '{
    "rule_id": {"S": "GLOBAL"},
    "rate_limit": {"N": "5"},
    "burst_limit": {"N": "10"},
    "kill_switch_active": {"BOOL": false}
  }' \
  --region us-east-1
```

### 3. Create IAM Roles & Policies

**Main API Lambda Role Policy:**
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem"],
      "Resource": "arn:aws:dynamodb:us-east-1:YOUR_ACCOUNT_ID:table/api-usage-rules"
    },
    {
      "Effect": "Allow",
      "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "*"
    }
  ]
}
```

**Kill-Switch Lambda Role Policy:**
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:UpdateItem"],
      "Resource": "arn:aws:dynamodb:us-east-1:YOUR_ACCOUNT_ID:table/api-usage-rules"
    },
    {
      "Effect": "Allow",
      "Action": ["apigateway:PATCH"],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "*"
    }
  ]
}
```

### 4. Create Lambda Functions

**Main API Lambda:**
- Go to AWS Lambda → Create function
- Name: `smart_api_kill_switch_system`
- Runtime: Python 3.10
- Code: Copy from `lambdas/main_api/app.py`
- Environment variables:
  - `TABLE_NAME` = `api-usage-rules`
  - `CONFIG_KEY` = `GLOBAL`
- Attach IAM role

**Kill-Switch Lambda:**
- Go to AWS Lambda → Create function
- Name: `kill_switch_lambda`
- Runtime: Python 3.10
- Code: Copy from `lambdas/kill_switch/app.py`
- Environment variables:
  - `TABLE_NAME` = `api-usage-rules`
  - `CONFIG_KEY` = `GLOBAL`
  - `REST_API_ID` = (from API Gateway)
  - `STAGE_NAME` = `prod`
- Attach IAM role
- Add SNS trigger (after creating SNS topic)

### 5. Create SNS Topic

```bash
aws sns create-topic --name api-usage-alerts --region us-east-1
```

Subscribe to email:
```bash
aws sns subscribe \
  --topic-arn arn:aws:sns:us-east-1:YOUR_ACCOUNT_ID:api-usage-alerts \
  --protocol email \
  --notification-endpoint your-email@example.com \
  --region us-east-1
```

### 6. Create API Gateway

- Go to API Gateway → Create REST API
- API name: `SmartKillSwitchAPI`
- Create resource: `/smart`
- Create method: ANY
- Integration: Lambda Function (Main API Lambda)
- Deploy to stage: `prod`
- Copy Invoke URL

### 7. Create CloudWatch Alarm

```bash
aws cloudwatch put-metric-alarm \
  --alarm-name api-request-spike-alarm \
  --alarm-description "Trigger kill-switch when API requests spike" \
  --metric-name Count \
  --namespace AWS/ApiGateway \
  --statistic Sum \
  --period 60 \
  --threshold 3 \
  --comparison-operator GreaterThanOrEqualToThreshold \
  --evaluation-periods 1 \
  --alarm-actions arn:aws:sns:us-east-1:YOUR_ACCOUNT_ID:api-usage-alerts \
  --region us-east-1
```

## Testing

### Test 1: Normal API Request
```bash
curl https://YOUR_API_ID.execute-api.us-east-1.amazonaws.com/prod/smart
```

Expected: `{"message": "Hello from Smart API Kill-Switch!", ...}`

### Test 2: Generate Spike
Make 5+ API requests in 1 minute:
```bash
for i in {1..10}; do curl https://YOUR_API_ID.execute-api.us-east-1.amazonaws.com/prod/smart; done
```

### Test 3: Verify Alarm
- Check CloudWatch Alarms → should show "ALARM" state
- Check email inbox for SNS notification

### Test 4: Verify Block
```bash
curl https://YOUR_API_ID.execute-api.us-east-1.amazonaws.com/prod/smart
```

Expected: `{"message": "API temporarily throttled due to abnormal usage.", ...}` (Status: 429)

## Monitoring

- **Lambda Logs:** AWS Lambda → Monitor → View logs in CloudWatch
- **API Metrics:** API Gateway → Stage → Dashboard
- **DynamoDB State:** DynamoDB → Tables → api-usage-rules → Items
- **Alarms:** CloudWatch → Alarms

## Cleanup (To Avoid Costs)

```bash
# Delete Lambda functions
aws lambda delete-function --function-name smart_api_kill_switch_system
aws lambda delete-function --function-name kill_switch_lambda

# Delete API Gateway
aws apigateway delete-rest-api --rest-api-id YOUR_API_ID

# Delete DynamoDB table
aws dynamodb delete-table --table-name api-usage-rules

# Delete SNS topic
aws sns delete-topic --topic-arn arn:aws:sns:us-east-1:YOUR_ACCOUNT_ID:api-usage-alerts

# Delete CloudWatch Alarm
aws cloudwatch delete-alarms --alarm-names api-request-spike-alarm
```

## Troubleshooting

**Lambda not executing:**
- Check IAM role permissions
- Check Lambda environment variables
- Check CloudWatch Logs

**Alarm not triggering:**
- Verify CloudWatch Metrics data
- Check alarm threshold value
- Make sure SNS topic exists and Lambda has trigger

**DynamoDB not updating:**
- Verify IAM permissions for UpdateItem
- Check DynamoDB item structure
- Check CloudWatch Logs for errors

## Support

For issues or questions, refer to:
- [AWS Lambda Documentation](https://docs.aws.amazon.com/lambda/)
- [AWS API Gateway Documentation](https://docs.aws.amazon.com/apigateway/)
- [AWS DynamoDB Documentation](https://docs.aws.amazon.com/dynamodb/)
