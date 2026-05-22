# Guía de Diseño de Workflows (Workflow Design Blueprint)

Esta guía detalla los 12 pasos esenciales para diseñar e implementar un nuevo workflow desde cero en el proyecto Ato3000, utilizando LangGraph y siguiendo la arquitectura Hexagonal Ligera.

Esta guía responde a la pregunta: **"¿Cómo añado el workflow 04?"**

---

### Step 1: Define the business case
Antes de escribir cualquier código, define claramente el propósito del workflow:
- **¿Qué desencadena el workflow?** (ej. Una petición HTTP POST con el ID de cliente y una solicitud de servicio).
- **¿Cuál es el resultado esperado?** (ej. Una decisión aprobada/rechazada guardada en la base de datos y notificada al cliente).
- **¿Qué decisiones se toman?** (ej. Evaluación de fraude, validación de reglas de negocio).
- **¿Qué humanos necesitan estar involucrados?** (ej. Si el monto supera $10,000, requiere revisión manual de un supervisor).

### Step 2: Design the state
Define los datos que fluirán a través del workflow.
- **¿Qué datos fluyen?** Información del cliente, historial de mensajes, resultados de validaciones.
- **¿Qué campos son de solo adición (append-only/list)?** El historial de mensajes con el LLM, registros de auditoría intermedios.
- **¿Qué campos se establecen una sola vez (set-once)?** El ID del cliente original, la solicitud inicial.
- **¿Qué señales de enrutamiento necesitas?** Banderas booleanas (ej. `requires_human_review`, `is_approved`) o campos de estado (ej. `status: "pending" | "approved" | "rejected"`).

### Step 3: Identify nodes
Desglosa el proceso en pasos individuales y clasifícalos:
- **¿Para cada paso: es una llamada al LLM o lógica determinista?**
- **Regla:** Si el paso tiene una respuesta determinista (ej. consultar un saldo, aplicar una regla matemática o verificar una base de datos), **no es una llamada al LLM**. Debe ser código puro en Python.
- **Regla:** Si el paso requiere comprensión del lenguaje, extracción de entidades de un texto no estructurado, o generación de respuestas naturales, **es una llamada al LLM**.

### Step 4: Design the graph
Visualiza y estructura el flujo:
- **Dibuja el grafo de nodos en papel primero.** Esto ayuda a identificar ciclos innecesarios o caminos sin salida.
- **Identifica todas las aristas condicionales (conditional edges).** ¿Dónde diverge el flujo según una decisión previa?
- **Identifica puntos de pausa (HITL pause points).** ¿En qué nodos el workflow debe detenerse y esperar entrada externa?
- **Identifica puntos de reintento.** Si una API externa falla, ¿el grafo debe reintentar o enrutar a un nodo de error?

### Step 5: Identify ports needed
Determina las dependencias de infraestructura:
- **¿Qué fuentes de datos externas necesita este workflow?** (ej. `CustomerRepository` para leer datos del cliente).
- **¿Qué escribe o modifica?** (ej. Actualizar un estado en la base de datos).
- **¿Qué Lambdas/servicios llama?** (ej. Un servicio de validación de identidad de terceros, abstraído a través de un puerto `IdentityVerificationService`).

### Step 6: Write the state TypedDict
Traduce el diseño del estado del Paso 2 a un `TypedDict` de Python. Aquí es crucial usar `Annotated` para los campos que deben acumularse.

```python
import operator
from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from pydantic import BaseModel

class VerificationResult(BaseModel):
    is_valid: bool
    reason: str | None = None

class NewWorkflowState(TypedDict):
    customer_id: str
    request_text: str

    # operator.add ensures messages from different nodes are appended, not overwritten
    messages: Annotated[list[BaseMessage], operator.add]

    # State flags for routing
    verification_result: VerificationResult | None
    requires_human_review: bool
```

### Step 7: Write node factories (with dependency injection)
Crea funciones de fábrica para tus nodos. Esto permite inyectar dependencias (puertos, gateways) en lugar de instanciarlas directamente dentro del nodo, manteniendo la arquitectura limpia y facilitando el testing.

```python
from app.workflows.new_workflow.state import NewWorkflowState
from app.ports.identity_service import IdentityVerificationService
from app.ports.llm_gateway import LLMGateway

def make_verification_node(identity_service: IdentityVerificationService):
    def verify_identity(state: NewWorkflowState) -> dict:
        """Deterministic node using an injected port."""
        customer_id = state["customer_id"]
        # Call external service via the port abstraction
        is_valid = identity_service.verify(customer_id)

        result = VerificationResult(
            is_valid=is_valid,
            reason="Verified successfully" if is_valid else "Identity check failed"
        )

        # Return only the state updates
        return {"verification_result": result}

    return verify_identity

def make_llm_analyzer_node(llm_gateway: LLMGateway):
    def analyze_request(state: NewWorkflowState) -> dict:
        """LLM node using an injected gateway."""
        # Logic to call LLM via gateway...
        return {"requires_human_review": True} # Example output

    return analyze_request
```

### Step 8: Wire the graph
Construye el `StateGraph`, añade los nodos (utilizando las factorías instanciadas con sus dependencias reales o falsas), define el enrutamiento condicional y compila el grafo. Aquí se definen los puntos de interrupción para la intervención humana (HITL).

```python
from langgraph.graph import StateGraph, START, END

def build_new_workflow_graph(
    identity_service: IdentityVerificationService,
    llm_gateway: LLMGateway
):
    workflow = StateGraph(NewWorkflowState)

    # 1. Add nodes using factories
    workflow.add_node("verify", make_verification_node(identity_service))
    workflow.add_node("analyze", make_llm_analyzer_node(llm_gateway))
    workflow.add_node("human_review", human_review_placeholder_node) # Needs definition

    # 2. Define edges and routing
    workflow.add_edge(START, "verify")

    def route_after_verification(state: NewWorkflowState) -> str:
        if state["verification_result"] and state["verification_result"].is_valid:
            return "analyze"
        return END

    workflow.add_conditional_edges("verify", route_after_verification)

    def route_after_analysis(state: NewWorkflowState) -> str:
        if state.get("requires_human_review"):
            return "human_review"
        return END

    workflow.add_conditional_edges("analyze", route_after_analysis)
    workflow.add_edge("human_review", END)

    # 3. Compile the graph with breakpoints (interrupt_before)
    # The workflow will pause BEFORE executing the 'human_review' node.
    app = workflow.compile(interrupt_before=["human_review"])

    return app
```

### Step 9: Write unit tests for each node
Escribe pruebas unitarias aisladas para cada función de nodo generada por tus factorías. Puesto que inyectaste dependencias en el Paso 7, puedes pasar fácilmente implementaciones mockeadas (falsas) de tus servicios o del LLM, sin necesidad de conectarte a bases de datos o APIs de OpenAI reales.

### Step 10: Write E2E test
Crea una prueba integral (End-to-End) que ejecute el workflow completo de principio a fin, incluyendo posibles pausas y reanudaciones. Esta prueba asegurará que el estado se transfiere correctamente entre nodos, que las aristas condicionales funcionan y que el checkpointer guarda y recupera el estado adecuadamente.

### Step 11: Register in WorkflowRegistry
Para que tu nuevo workflow pueda ser invocado a través de la API o la CLI, debes registrar su factoría de compilación (la función `build_new_workflow_graph`) en el `WorkflowRegistry` centralizado (usualmente en `app/application/workflow_registry.py`), asignándole un identificador único (ej. `new_workflow_04`).

### Step 12: Seed any required test data
Si tu workflow asume la existencia de datos preexistentes en la base de datos (por ejemplo, perfiles de clientes específicos o reglas de configuración), actualiza los scripts de inicialización (`scripts/seed_db.py`) o los fixtures de tus tests para que esos datos estén presentes antes de ejecutar el flujo.

---

## Documentación Relacionada
* [Notas de Producción (production-notes.md)](production-notes.md)
* [Preparación de Entrevistas (interview-prep.md)](interview-prep.md)
