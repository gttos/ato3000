# Ato3000 — Contratos JSON

Todos los payloads de solicitud, respuesta y eventos del sistema.

---

## Contratos de la API

### POST /workflow-runs — Solicitud (Request)

```json
{
  "workflow_type": "credit_review",
  "input": {
    "customer_id": "C123",
    "message": "Necesito revisar si puedo ampliar mi línea de crédito"
  },
  "metadata": {
    "source": "api",
    "requested_by": "user_456",
    "priority": "normal"
  }
}
```

### POST /workflow-runs — Respuesta (Response) (202 Accepted)

```json
{
  "run_id": "run_7f3a2c1b-1234-5678-abcd-ef0123456789",
  "workflow_type": "credit_review",
  "status": "queued",
  "correlation_id": "corr_9f8e7d6c-abcd-1234-ef56-789012345678",
  "created_at": "2026-05-19T10:00:00Z",
  "links": {
    "self": "/workflow-runs/run_7f3a2c1b-1234-5678-abcd-ef0123456789",
    "events": "/workflow-runs/run_7f3a2c1b-1234-5678-abcd-ef0123456789/events"
  }
}
```

### GET /workflow-runs/{run_id} — Respuesta (Response)

```json
{
  "run_id": "run_7f3a2c1b-1234-5678-abcd-ef0123456789",
  "correlation_id": "corr_9f8e7d6c-abcd-1234-ef56-789012345678",
  "workflow_type": "credit_review",
  "status": "completed",
  "input": {
    "customer_id": "C123",
    "message": "Necesito revisar si puedo ampliar mi línea de crédito"
  },
  "result": {
    "decision": "approved",
    "risk_score": 42,
    "compliance_passed": true,
    "summary": "El cliente C123 presenta bajo riesgo. Ampliación de línea de crédito aprobada.",
    "recommended_limit": 15000
  },
  "errors": [],
  "created_at": "2026-05-19T10:00:00Z",
  "updated_at": "2026-05-19T10:00:05Z",
  "completed_at": "2026-05-19T10:00:05Z"
}
```

### GET /workflow-runs/{run_id}/events — Respuesta (Response)

```json
{
  "run_id": "run_7f3a2c1b",
  "total": 7,
  "events": [
    {
      "event_id": "evt_001",
      "run_id": "run_7f3a2c1b",
      "correlation_id": "corr_9f8e7d6c",
      "workflow_type": "credit_review",
      "event_type": "workflow.run.started",
      "node": null,
      "status": "success",
      "timestamp": "2026-05-19T10:00:00.123Z",
      "duration_ms": null,
      "metadata": {}
    },
    {
      "event_id": "evt_002",
      "event_type": "workflow.node.started",
      "node": "load_customer",
      "timestamp": "2026-05-19T10:00:00.200Z",
      "duration_ms": null,
      "metadata": {}
    },
    {
      "event_id": "evt_003",
      "event_type": "workflow.tool.called",
      "node": "load_customer",
      "timestamp": "2026-05-19T10:00:00.210Z",
      "duration_ms": 45,
      "metadata": {
        "tool": "CustomerLookupTool",
        "input": {"customer_id": "C123"},
        "output": {"customer_id": "C123", "name": "Ana García", "status": "active"}
      }
    },
    {
      "event_id": "evt_004",
      "event_type": "workflow.node.completed",
      "node": "load_customer",
      "status": "success",
      "timestamp": "2026-05-19T10:00:00.260Z",
      "duration_ms": 60,
      "metadata": {}
    },
    {
      "event_id": "evt_005",
      "event_type": "workflow.node.completed",
      "node": "calculate_risk_with_fake_lambda",
      "status": "success",
      "timestamp": "2026-05-19T10:00:01.100Z",
      "duration_ms": 840,
      "metadata": {"risk_score": 42, "risk_label": "low"}
    },
    {
      "event_id": "evt_006",
      "event_type": "workflow.node.completed",
      "node": "check_compliance_policy",
      "status": "success",
      "timestamp": "2026-05-19T10:00:01.150Z",
      "duration_ms": 50,
      "metadata": {"compliance_passed": true}
    },
    {
      "event_id": "evt_007",
      "event_type": "workflow.run.completed",
      "timestamp": "2026-05-19T10:00:05.300Z",
      "duration_ms": 5177,
      "metadata": {"decision": "approved"}
    }
  ]
}
```

### POST /workflow-runs/{run_id}/resume — Solicitud (Request)

```json
{
  "approved": true,
  "reviewer_id": "risk_analyst_1",
  "notes": "Revisado el historial de transacciones. Riesgo aceptable dado colateral.",
  "override_risk_score": null
}
```

### POST /workflow-runs/{run_id}/resume — Respuesta (Response)

```json
{
  "run_id": "run_7f3a2c1b",
  "status": "running",
  "message": "Workflow reanudado. La ejecución continuará de inmediato.",
  "resumed_at": "2026-05-19T10:05:00Z"
}
```

---

## Contratos de Eventos Internos

### workflow.human_review_required

```json
{
  "event_id": "evt_hitl_001",
  "event_type": "workflow.human_review_required",
  "run_id": "run_7f3a2c1b",
  "correlation_id": "corr_9f8e7d6c",
  "workflow_type": "credit_review",
  "node": "check_compliance_policy",
  "timestamp": "2026-05-19T10:00:02.000Z",
  "metadata": {
    "reason": "high_risk_customer",
    "required_role": "risk_analyst",
    "risk_score": 85,
    "customer_id": "C123",
    "resume_payload_schema": {
      "type": "object",
      "properties": {
        "approved": {"type": "boolean"},
        "reviewer_id": {"type": "string"},
        "notes": {"type": "string"}
      },
      "required": ["approved", "reviewer_id"]
    }
  }
}
```

---

## Modelo de Error

### WorkflowError (embebido en run.errors o event.metadata)

```json
{
  "code": "RISK_SERVICE_TIMEOUT",
  "message": "La Lambda de calificación de riesgo superó el límite de tiempo tras 3000ms",
  "node": "calculate_risk_with_fake_lambda",
  "retryable": true,
  "severity": "warning",
  "metadata": {
    "timeout_ms": 3000,
    "attempt": 2,
    "customer_id": "C123"
  }
}
```

### Referencia de Códigos de Error

| Código | Gravedad (Severity) | Reintentable | Nodo (Node) |
|---|---|---|---|
| `CUSTOMER_NOT_FOUND` | error | false | load_customer |
| `CUSTOMER_DATA_INVALID` | error | false | validate_customer_data |
| `RISK_SERVICE_TIMEOUT` | warning | true | calculate_risk |
| `RISK_SERVICE_ERROR` | error | true | calculate_risk |
| `RISK_INVALID_RESPONSE` | error | false | calculate_risk |
| `COMPLIANCE_POLICY_VIOLATION` | error | false | check_compliance |
| `LLM_INVALID_JSON` | warning | true | classify_intent |
| `LLM_TIMEOUT` | warning | true | cualquier nodo de LLM |
| `MISSING_REQUIRED_DATA` | error | false | validate_* |
| `DUPLICATE_JOB` | info | false | worker |
| `WORKFLOW_TYPE_NOT_FOUND` | error | false | runner |

---

## Contratos de la Lambda Falsa (Fake Lambda)

### Entrada a RiskScoringService.calculate()

```json
{
  "customer_id": "C123",
  "customer_name": "Ana García",
  "monthly_income": 5000,
  "current_debt": 1500,
  "credit_history_months": 36,
  "missed_payments_last_12m": 0
}
```

### Salida de RiskScoringService.calculate()

```json
{
  "customer_id": "C123",
  "risk_score": 42,
  "risk_label": "low",
  "factors": [
    {"factor": "debt_ratio", "value": 0.30, "contribution": "positive"},
    {"factor": "credit_history", "value": 36, "contribution": "positive"},
    {"factor": "missed_payments", "value": 0, "contribution": "positive"}
  ],
  "computed_at": "2026-05-19T10:00:01.000Z"
}
```

---

## Contrato de la CLI (Línea de Comandos)

```bash
# Ejecutar un workflow síncronamente (para desarrollo/pruebas)
python -m app.cli run-workflow \
  --type basic_stateful \
  --input '{"message": "Quiero revisar mi línea de crédito"}' \
  --sync

# Comprobar el estado de una ejecución
python -m app.cli get-run run_7f3a2c1b

# Reanudar un workflow pausado por intervención humana
python -m app.cli resume-run run_7f3a2c1b \
  --payload '{"approved": true, "reviewer_id": "analyst_1", "notes": "OK"}'

# Listar ejecuciones recientes
python -m app.cli list-runs --status waiting_for_human_review --limit 10
```
