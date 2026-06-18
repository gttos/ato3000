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

## Paths to AWS: Detailed Architecture Guide

The current laboratory implementation uses Dockerized services to emulate a distributed environment. When migrating to a production-grade AWS environment, the architecture must leverage managed services to ensure scalability, resilience, and operational efficiency. Below is the detailed migration path for each core component, explaining both the *how* and the *why*.

### 1. Workflow Job Queue: From PostgreSQL Table to AWS SQS

*   **Lab Implementation:** `WorkflowJobQueue` relies on a PostgreSQL table (`workflow_jobs`) and a polling mechanism with `SELECT FOR UPDATE SKIP LOCKED`.
*   **Production Migration:** Replace the database table with **Amazon SQS (Simple Queue Service)**.
*   **How:** Modify the application to publish messages directly to an SQS queue when a workflow is triggered asynchronously. The worker will consume messages from this queue.
*   **Why:** SQS is a fully managed message queuing service designed for high throughput and durability.
    *   **Decoupling and Scaling:** SQS inherently decouples producers (the API) from consumers (the workers), allowing each to scale independently.
    *   **Visibility Timeout:** Instead of managing row locks in PostgreSQL, SQS uses the `VisibilityTimeout` parameter. When a worker pulls a message, SQS hides it from other workers for a specified duration. If the worker fails to process the job and delete the message before the timeout expires, the message becomes visible again for another worker to retry, natively preventing duplicate processing without complex database locking logic.
    *   **Dead-Letter Queues (DLQ):** SQS seamlessly integrates with DLQs to isolate messages that fail processing multiple times, enabling robust error recovery and inspection.

### 2. Workflow Worker: From Polling Loop to ECS Fargate or AWS Lambda

*   **Lab Implementation:** A single Python process (`WorkflowWorker`) runs a continuous `while True` loop, polling the database for new jobs.
*   **Production Migration:** Deploy the worker application on **Amazon ECS with AWS Fargate** or adapt it to run as an **AWS Lambda function** triggered directly by SQS.
*   **How (ECS Fargate):** Package the worker logic into a Docker container. Configure an ECS Service running on Fargate tasks to execute the container. Set up Auto Scaling based on the SQS queue depth (`ApproximateNumberOfMessagesVisible` CloudWatch metric). The worker process will poll SQS instead of the database.
*   **How (AWS Lambda):** Configure SQS as an event source mapping for an AWS Lambda function. The Lambda function acts as the consumer, invoked automatically by AWS when messages arrive.
*   **Why:** Both options remove the need to manage underlying servers (EC2).
    *   **Concurrency and Auto-scaling:** ECS Fargate allows you to run multiple instances of the worker container concurrently, scaling horizontally based on queue depth. Lambda offers virtually infinite automatic concurrency out-of-the-box, scaling instantly per message (up to the concurrency limit).
    *   **Cost Efficiency:** Fargate charges only for the vCPU and memory used by the tasks. Lambda charges per invocation and execution time, ensuring you pay nothing when there are no workflows to process.

### 3. Checkpointer: From Docker PostgresSaver to RDS-backed PostgresSaver or DynamoDB

*   **Lab Implementation:** `PostgresSaver` connects to a PostgreSQL instance running in a Docker container.
*   **Production Migration:** Connect `PostgresSaver` to an **Amazon RDS for PostgreSQL** instance, or implement a custom checkpointer backed by **Amazon DynamoDB**.
*   **How (RDS):** Update the `CHECKPOINT_DB_URL` environment variable to point to the RDS endpoint. Ensure the RDS instance is placed within private subnets of a VPC, with security groups allowing access only from the ECS/Lambda worker instances.
*   **Why:** The checkpointer is critical for the pause-and-resume (HITL) capability and state persistence of LangGraph.
    *   **Transactional Persistence (RDS):** RDS provides managed, highly available relational databases with automated backups, Multi-AZ deployments, and automated patching. Using RDS ensures the transactional integrity required by `PostgresSaver` when handling concurrent state updates from multiple workers.
    *   **Alternative (DynamoDB):** For a fully serverless architecture, a custom DynamoDB checkpointer can offer lower latency and simpler scaling characteristics, though it requires adapting the checkpointer logic to a NoSQL access pattern.

### 4. External Services (Risk Scoring): From Fake Lambda to Real AWS Lambda

*   **Lab Implementation:** `FakeLambdaRiskScoringService` is a local Python class implementing the `RiskScoringService` port.
*   **Production Migration:** Implement `BotoLambdaRiskScoringService` to invoke a real AWS Lambda function.
*   **How:** Create a new adapter class that uses the `boto3.client('lambda')` to call the remote Lambda function synchronously (`InvocationType='RequestResponse'`). Inject this new adapter via the application configuration.
*   **Why:** This demonstrates the power of the Port/Adapter (Hexagonal) architecture. The core domain logic remains entirely unchanged. Moving to a real Lambda involves configuring IAM roles for the worker to assume the necessary permissions (`lambda:InvokeFunction`) and ensuring network connectivity (e.g., VPC Endpoints if the worker is in a private subnet).

### 5. API Gateway and Hosting

*   **Lab Implementation:** FastAPI running directly via Uvicorn on port 8000.
*   **Production Migration:** Expose the FastAPI application through **Amazon API Gateway** and host it on **AWS Lambda** (using an adapter like Mangum) or **ECS Fargate**.
*   **How:**
    *   **Serverless:** Wrap the FastAPI `app` with `mangum.Mangum(app)`. Deploy as an AWS Lambda function and configure an API Gateway HTTP API to route requests to it.
    *   **Containerized:** Deploy the Uvicorn-based FastAPI container to ECS Fargate, placed behind an Application Load Balancer (ALB).
*   **Why:** API Gateway provides critical production features missing from a raw Uvicorn server:
    *   **Security:** Native integration with AWS Cognito or custom authorizers for JWT/OAuth2 validation.
    *   **Protection:** Rate limiting, throttling, and Web Application Firewall (WAF) integration to protect against abuse and DDoS attacks.
    *   **Caching:** Optional caching layer to reduce load on the underlying services for read-heavy operations.

---

## Documentación Relacionada
* [Diseño de Workflows (workflow-design.md)](workflow-design.md)
* [Preparación de Entrevistas (interview-prep.md)](interview-prep.md)
