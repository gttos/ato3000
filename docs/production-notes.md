# Production Notes

## What works in the lab

- LangGraph stateful workflows (sync and async)
- Fake Lambda behind port/adapter
- DB-backed queue and polling worker inside Docker Compose
- PostgresSaver checkpointing with HITL (in Docker)
- Structured audit trail
- Complete containerized test coverage

## What needs to change for production

| Concern | Lab | Production |
|---|---|---|
| Queue | DB table + polling in PostgreSQL | AWS SQS or Redis + Celery |
| Worker | Single-process polling in Docker | ECS task or Lambda consumer |
| Checkpointer | PostgresSaver | PostgresSaver (RDS) or DynamoDB |
| Database | PostgreSQL in Docker | RDS PostgreSQL |
| LLM | OpenAI direct | API Gateway + rate limiting + caching |
| Lambda | Fake Python function | boto3.invoke() + VPC + IAM |
| Logging | structlog to stdout | CloudWatch / Datadog |
| Metrics | In-memory | Prometheus + Grafana or CloudWatch |
| Auth | None | JWT/OAuth2 on API, IAM on Lambda |
| Secrets | .env file | AWS Secrets Manager / Parameter Store |
| HITL notification | Polling GET | SNS + email/Slack webhook |
| Concurrency | Single worker | Multiple workers with SQS visibility timeout |
| Error recovery | In-process retry | Dead-letter queue (DLQ) |

## Paths to AWS

```
WorkflowJobQueue (DB table)
  → AWS SQS queue

WorkflowWorker (polling loop)
  → AWS Lambda triggered by SQS, or ECS Fargate worker

FakeLambdaRiskScoringService
  → BotoLambdaRiskScoringService (boto3.invoke())

PostgresSaver checkpointer
  → LangGraph RDS PostgresSaver or custom DynamoDB saver

PostgreSQL database in Docker
  → Amazon RDS PostgreSQL

POST /workflow-runs
  → API Gateway → Lambda (FastAPI via Mangum adapter)
```
