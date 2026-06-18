# Workflow Coding Standard — Ato3000

> **Este documento es de lectura obligatoria antes de crear cualquier workflow nuevo.**
> Su objetivo es garantizar que todos los grafos del sistema sean consistentes en manejo de errores, auditoría, estructura de estado y patrones de enrutamiento.

**Documentos relacionados que debés leer junto a este:**
- [`README.md`](../../README.md) — Arquitectura general, workflows existentes y guía para agentes de IA.
- [`workflow-design.md`](workflow-design.md) — Proceso de 12 pasos para diseñar un workflow nuevo.
- [`architecture.md`](../core/architecture.md) — Capas del sistema y reglas de dependencia.
- [`code-walkthrough.md`](../learning/code-walkthrough.md) — Simulación paso a paso del estado y los agentes.

**Implementaciones de referencia (leer antes de codear):**
- [`app/workflows/03_supervisor_multiagent/`](../../app/workflows/03_supervisor_multiagent/) — El workflow más completo. Tiene `@audit_node`, `try/except`, HITL y supervisor.
- [`app/workflows/04_holistic_insight/`](../../app/workflows/04_holistic_insight/) — Ejemplo de separación determinista/LLM y loop de validación.

---

## 1. Estructura de Carpeta Obligatoria

Cada workflow vive en su propia carpeta dentro de `app/workflows/`:

```
app/workflows/
  04_stats_insight/
    __init__.py
    state.py       ← TypedDict del estado. Solo tipos. Sin lógica.
    nodes.py       ← Nodos deterministas y funciones de enrutamiento. Sin LLM.
    agents.py      ← Nodos que usan LLM. Siempre con @audit_node.
    prompts.py     ← Schemas Pydantic de output + constantes de prompts del sistema.
    graph.py       ← Función build_*_graph() que ensambla nodos y aristas.
    README.md      ← Documentación del flujo: objetivo, nodos, ejemplos.
```

**Regla:** Si un nodo llama a un LLM → va en `agents.py`. Si es puramente Python → va en `nodes.py`.

---

## 2. El Estado (`state.py`)

### 2.1 Siempre hereda de `BaseWorkflowState`

```python
from app.workflows.shared.base_state import BaseWorkflowState

class MyWorkflowState(BaseWorkflowState):
    # ... campos propios
```

`BaseWorkflowState` ya incluye `run_id`, `correlation_id`, `workflow_type`, `input`, `errors` (con reducer), `audit_events` (con reducer), `status` y `metadata`.

### 2.2 Usa reductores para campos que se acumulan

Si un campo crece a lo largo del grafo (varios nodos agregan valores), usa `Annotated` con `operator.add`:

```python
import operator
from typing import Annotated

class MyState(BaseWorkflowState):
    # MAL: se sobreescribe en cada nodo
    completed_agents: list[str]

    # BIEN: acumula entre nodos
    completed_agents: Annotated[list[str], operator.add]
    validation_errors: Annotated[list[str], operator.add]
```

### 2.3 Campos opcionales siempre con `| None`

Los campos que se populan durante el grafo deben arrancar como `None`:

```python
class MyState(BaseWorkflowState):
    emotional_pattern: str | None
    final_message: str | None
    risk_level: str | None  # o usar Literal["low", "medium", "high"] | None
```

---

## 3. Auditoría (`@audit_node`)

### 3.1 OBLIGATORIO en todos los nodos de `agents.py`

Todo nodo que uses en el grafo y que contenga lógica de negocio o llamadas externas **debe** estar decorado con `@audit_node`:

```python
from app.observability.audit import AuditLogger, audit_node

def make_my_node(llm_gateway: LLMGateway, audit: AuditLogger):
    @audit_node("my_node", audit)   # ← OBLIGATORIO
    async def my_node(state: MyState) -> dict:
        ...
    return my_node
```

El decorador emite automáticamente:
- `NODE_STARTED` antes de ejecutar la función.
- `NODE_COMPLETED` (con `duration_ms` y `metadata` de campos clave) si termina bien.
- `NODE_FAILED` (con el mensaje de error) si lanza una excepción no capturada.

### 3.2 Los nodos en `nodes.py` también deben ser auditados si son síncronos importantes

Para nodos deterministas críticos (ej. `validate_input`), el decorador `@audit_node` también aplica aunque no usen LLM:

```python
from app.observability.audit import AuditLogger, audit_node

def make_validate_input_node(audit: AuditLogger):
    @audit_node("validate_input", audit)
    async def validate_input(state: MyState) -> dict:
        ...
    return validate_input
```

Para funciones de **enrutamiento puro** (`route_after_*`), NO se usa `@audit_node` porque son funciones puras de Python que no tienen efectos secundarios.

---

## 4. Manejo de Errores (`try/except`)

### 4.1 REGLA FUNDAMENTAL

> **Un nodo NUNCA debe dejar que una excepción burbujee hacia LangGraph.** Si algo falla, el nodo captura el error y lo inyecta en el estado global a través de la clave `errors`.

### 4.2 Estructura mínima obligatoria para nodos con llamadas externas

```python
@audit_node("my_node", audit)
async def my_node(state: MyState) -> dict:
    # Validación de precondiciones (sin try/except, fallo rápido)
    required_field = state.get("required_field")
    if not required_field:
        return {
            "errors": [{"code": "MISSING_REQUIRED_FIELD", "message": "..."}]
        }

    # Lógica que puede fallar → SIEMPRE con try/except
    try:
        result = await some_external_call(required_field)
        return {
            "output_field": result,
            "completed_agents": ["my_node"],
            "current_agent": "my_node",
        }
    except SomeSpecificException as e:
        return {"errors": [{"code": "SPECIFIC_ERROR_CODE", "message": str(e)}]}
    except Exception as e:
        return {"errors": [{"code": "MY_NODE_UNEXPECTED_ERROR", "message": str(e)}]}
```

### 4.3 Cómo el Supervisor o el enrutador corta la ejecución al detectar errores

En el enrutador del grafo, la **primera condición** siempre debe ser verificar `errors`:

```python
def route_after_something(state: MyState) -> str:
    # Siempre primero
    if state.get("errors"):
        return "error"
    # ... resto de la lógica
```

Y en `graph.py`, mapear `"error"` hacia `END`:

```python
workflow.add_conditional_edges(
    "supervisor",
    route_fn,
    {
        "error": END,
        # ... otros nodos
    },
)
```

### 4.4 Códigos de error estandarizados

Usa códigos en `SCREAMING_SNAKE_CASE` descriptivos del nodo y la causa:

| Patrón | Ejemplo |
|---|---|
| `MISSING_*` | `MISSING_CUSTOMER_ID` |
| `*_NOT_FOUND` | `CUSTOMER_NOT_FOUND` |
| `*_FAILED` | `LLM_EXTRACTION_FAILED`, `SUMMARY_GENERATION_FAILED` |
| `*_ERROR` | `RISK_SERVICE_ERROR`, `COMPLIANCE_CHECK_ERROR` |
| `*_TIMEOUT` | `RISK_SERVICE_TIMEOUT` |
| `UNSUPPORTED_*` | `UNSUPPORTED_METRIC` |
| `FORBIDDEN_*` | `FORBIDDEN_CONTEXT_KEY` |

---

## 5. Retorno de los Nodos

### 5.1 Siempre retornar un diccionario PARCIAL

Un nodo solo retorna las claves que modificó. LangGraph se encarga de fusionar con el estado global:

```python
# MAL: retornar el estado completo
return {**state, "new_field": value}

# BIEN: solo las claves que cambiaron
return {"new_field": value, "completed_agents": ["my_node"]}
```

### 5.2 Siempre incluir `completed_agents` y `current_agent` en el retorno exitoso

```python
return {
    "my_output": result,
    "completed_agents": ["my_node_name"],  # para que el supervisor sepa que terminó
    "current_agent": "my_node_name",       # para trazabilidad en logs
}
```

**Excepción:** Los nodos de fallback o mensajes de datos insuficientes no necesitan `completed_agents` si son nodos terminales (van directo a `END`).

---

## 6. Nodos con LLM (`agents.py`)

### 6.1 Siempre usar el patrón factory (closure)

```python
def make_my_llm_node(llm_gateway: LLMGateway, audit: AuditLogger):
    """Docstring describiendo qué hace este nodo."""

    @audit_node("my_llm_node", audit)
    async def my_llm_node(state: MyState) -> dict:
        ...

    return my_llm_node  # ← retorna la función, no la llama
```

Esto permite inyectar dependencias (LLM, repositorios, servicios) sin variables globales.

### 6.2 Para output estructurado, usa `llm_gateway.structured_output()`

```python
from .prompts import MyOutputSchema

result: MyOutputSchema = await llm_gateway.structured_output(
    prompt=user_prompt,
    schema=MyOutputSchema,
)
```

Para texto libre, usa `llm_gateway.generate_text()`.

### 6.3 Trackear el contador de llamadas LLM

```python
return {
    "my_output": result.field,
    "llm_calls": state.get("llm_calls", 0) + 1,  # ← siempre incrementar
    "completed_agents": ["my_llm_node"],
    "current_agent": "my_llm_node",
}
```

Esto permite al enrutador cortar loops de reintentos cuando `llm_calls >= N`.

---

## 7. Enrutamiento Condicional (`nodes.py`)

### 7.1 Los enrutadores son funciones puras

No usan `@audit_node`, no tienen efectos secundarios, no llaman al LLM. Solo leen el estado y retornan un string:

```python
def route_after_validation(state: MyState) -> str:
    if state.get("errors"):
        return "error"
    if state["validation_passed"]:
        return "finalize"
    if state.get("llm_calls", 0) >= 3:
        return "fallback"
    return "rewrite"
```

### 7.2 La primera condición es siempre `errors`

Ver sección 4.3.

---

## 8. El Grafo (`graph.py`)

### 8.1 Función `build_*_graph()` como factory

```python
def build_my_workflow_graph(
    llm_gateway: LLMGateway,
    audit: AuditLogger,
    checkpointer=None,       # ← solo si el workflow tiene HITL
) -> CompiledStateGraph:
    workflow = StateGraph(MyWorkflowState)

    # 1. Registrar nodos
    workflow.add_node("my_node", make_my_node(llm_gateway, audit))
    # ...

    # 2. Definir aristas
    workflow.add_edge(START, "first_node")
    # ...

    # 3. Compilar
    return workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_review_agent"],  # ← solo si hay HITL
    )
```

### 8.2 Registrar en `WorkflowRegistry`

Siempre agregar el nuevo `workflow_type` en `app/application/workflow_registry.py`:

```python
if workflow_type == "my_new_workflow":
    module = importlib.import_module("app.workflows.04_my_new_workflow.graph")
    return module.build_my_workflow_graph(
        llm_gateway=self.llm_gateway,
        audit=self.audit_logger,
    )
```

---

## 9. Los Prompts (`prompts.py`)

### 9.1 Schemas Pydantic para output estructurado

```python
from pydantic import BaseModel
from typing import Literal

class MyLLMOutput(BaseModel):
    field_one: str
    field_two: Literal["option_a", "option_b"]
```

### 9.2 Prompts del sistema como constantes de módulo

```python
MY_SYSTEM_PROMPT = """
You are...
"""
```

Nunca hardcodear el prompt adentro de la función del nodo. Siempre importar desde `prompts.py`.

---

## 10. Checklist Pre-Merge

Antes de considerar un workflow terminado, verificar:

- [ ] **Estado:** hereda de `BaseWorkflowState`, usa `operator.add` donde corresponde, todos los campos opcionales tienen `| None`.
- [ ] **Auditoría:** todos los nodos en `agents.py` tienen `@audit_node`. Nodos deterministas críticos también.
- [ ] **Try/Except:** todos los nodos con llamadas externas (LLM, DB, APIs) tienen `try/except` que retorna `{"errors": [...]}`.
- [ ] **Errores:** el enrutador verifica `state.get("errors")` como primera condición.
- [ ] **Retornos parciales:** ningún nodo retorna `{**state, ...}`.
- [ ] **`completed_agents`:** todos los nodos exitosos incluyen `"completed_agents": ["nombre_nodo"]`.
- [ ] **`llm_calls`:** todos los nodos con LLM incrementan el contador.
- [ ] **Registry:** el nuevo `workflow_type` está registrado en `WorkflowRegistry`.
- [ ] **Postman:** hay al menos un ejemplo de request para cada caso de uso principal.
- [ ] **README:** la carpeta del workflow tiene un `README.md` con la descripción del grafo.

## Manejo de Errores y Logging

> [!CAUTION]
> **NUNCA DEBES** devolver excepciones crudas (`str(e)`) como parte del estado de un nodo. Esto expone la aplicación a fugas de datos (PII, tokens, SQL).
> 
> Lee el [Estándar de Logging y PII](./logging-and-pii-standard.md) para más detalles.

Todo nodo debe atrapar excepciones genéricas y sanitizarlas usando `sanitize_error_message`:

```python
from app.infrastructure.log_sanitizer import sanitize_error_message
import structlog

logger = structlog.get_logger("workflow_nodes")

def make_my_node(...):
    @audit_node("my_node", audit)
    async def my_node(state):
        try:
            # ...
        except Exception as e:
            logger.exception("node_failed", node="my_node")
            return {"errors": [{"node": "my_node", "error": sanitize_error_message(e)}]}
    return my_node
```
