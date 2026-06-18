# Ato3000 — Arquitectura

## 1. Estilo Arquitectónico

**Modular + Hexagonal Ligera + Orientado a Workflows**

La arquitectura no es un DDD (Diseño Guiado por el Dominio) completo. Toma prestado el principio hexagonal (puertos y adaptadores) para imponer una separación limpia entre:

- **Dominio principal (Core domain)**: Reglas de negocio puras, sin infraestructura.
- **Orquestación de workflows**: LangGraph, nodos, estado — sin infraestructura.
- **Capa de aplicación**: Casos de uso (por ejemplo, iniciar un workflow, consultar su estado).
- **Infraestructura**: Base de datos, cola, checkpointer, configuración.
- **Adaptadores**: Implementaciones concretas de puertos (PostgreSQL, Lambda falsa, OpenAI).

El objetivo es que cada capa pueda probarse de manera aislada y reemplazarse sin afectar a las demás capas.

---

## 2. Mapa de Capas (Infraestructura Contenedorizada)

```
┌────────────────────────────────────────────────────────────────────────┐
│                      Orquestación de Docker Compose                    │
│                                                                        │
│  ┌──────────────────────────────┐       ┌───────────────────────────┐  │
│  │         Servicio api         │       │      Servicio worker      │  │
│  │  FastAPI (Contenedor Uvicorn)│       │ Contenedor WorkflowWorker │  │
│  │          (app/api/)          │       │       (app/workers/)      │  │
│  └──────────────┬───────────────┘       └─────────────┬─────────────┘  │
│                 │ Llamadas HTTP                       │ despacha       │
│                 ▼                                     ▼                │
│  ┌──────────────────────────────┐       ┌───────────────────────────┐  │
│  │      Capa de Aplicación      │       │ Orquestador de LangGraph  │  │
│  │  Runner, Registry, Comandos  │       │  StateGraph, estado, nodos│  │
│  │      (app/application/)      │       │      (app/workflows/)     │  │
│  └──────────────┬───────────────┘       └─────────────┬─────────────┘  │
│                 │ lectura/escritura                   │ lectura/escritura│
│                 ▼                                     ▼                │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                     Servicio db (PostgreSQL)                     │  │
│  │             • workflow_runs    • audit_events                    │  │
│  │             • workflow_jobs    • Checkpointer PostgresSaver      │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────┐
│                        Sistema de Puertos y Adaptadores                │
│                                                                        │
│                            Puertos / Herramientas                      │
│             CustomerRepository, RiskScoringService, etc.               │
│                        (app/ports/ + app/tools/)                       │
│                                   │                                    │
│                                   ▼ implementado por                   │
│    • PostgreSQLCustomerRepo (Postgres DB)                              │
│    • FakeLambdaRiskService (Simulación de AWS local)                   │
│    • OpenAILLMGateway (Interfaz de LLM)                                │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Responsabilidades de las Capas

### `app/api/`
- Únicamente puntos de entrada HTTP.
- Valida las solicitudes entrantes utilizando esquemas de Pydantic.
- Delega de manera inmediata en la capa de Aplicación.
- **No** realiza llamadas a LangGraph, a la base de datos ni a las herramientas directamente.
- Retorna respuestas estructuradas bajo contratos JSON definidos.

### `app/application/`
- **WorkflowRunner**: Acepta un `RunWorkflowCommand`, crea un registro de `WorkflowRun` y encola la tarea en la base de datos.
- **WorkflowRegistry**: Mapea cadenas de texto `workflow_type` con sus funciones fábrica de grafos correspondientes.
- **Commands**: Modelos simples de Pydantic que representan intenciones de aplicación (no esquemas HTTP directos).
- **No** conoce detalles técnicos de HTTP ni infraestructura.

### `app/workflows/`
- Contiene todas las definiciones de grafos de LangGraph, estados, nodos y lógica de enrutamiento.
- Cada workflow es un subdirectorio autocontenido con sus propios archivos `graph.py`, `state.py` y `nodes.py`.
- `graph.py` conecta los nodos y bordes. **No** contiene lógica de negocio.
- Los nodos llaman a servicios de dominio o herramientas a través de dependencias inyectadas — jamás importan infraestructura directamente.
- **LangGraph vive aquí. Únicamente aquí.**

### `app/domain/`
- Código de Python puro: Entidades, objetos de valor (value objects), políticas y servicios de dominio.
- Cero dependencias de infraestructura.
- Ejemplo: `CreditPolicy.evaluate(customer, risk_score) -> PolicyResult`
- Completamente ejecutable en pruebas unitarias sin necesidad de mocks complejos.

### `app/ports/`
- Interfaces abstractas (Python `Protocol` o `ABC`).
- Ejemplos: `CustomerRepository`, `RiskScoringService`, `ComplianceService`, `LLMGateway`.
- Estos representan los contratos para aplicar inversión de dependencias.

### `app/adapters/`
- Implementaciones concretas de los puertos.
- `adapters/db/`: Implementaciones de PostgreSQL/SQLAlchemy.
- `adapters/aws/`: Adaptador de Lambda Falsa (y futuro cliente de Lambda real de AWS).
- `adapters/llm/`: OpenAI u otras implementaciones de modelos.
- `adapters/fake/`: Implementaciones stub simplificadas para pruebas.

### `app/tools/`
- Definiciones de `Tool` de LangChain/LangGraph que envuelven puertos y servicios.
- Las herramientas son el puente entre el sistema de llamada a herramientas de los agentes de LangGraph y la interfaz limpia de puertos.
- Ejemplo: `CustomerLookupTool` invoca a `CustomerRepository.get_by_id()`.
- Las herramientas **no** contienen lógica de negocio.

### `app/infrastructure/`
- Configuración de conexión a base de datos, SQLAlchemy engine y sesiones (PostgreSQL).
- Implementación de la cola de tareas (tabla workflow_jobs, lógica de sondeo en PostgreSQL).
- Configuración del checkpointer (LangGraph PostgresSaver).
- Configuración de logs estructurados.
- Carga de configuraciones (variables de entorno → objeto de ajustes settings).

### `app/workers/`
- `WorkflowWorker`: Realiza sondeos (polling) en la cola de tareas, reclama tareas pendientes y ejecuta LangGraph.
- Gestiona los reintentos a nivel de trabajo (job).
- Persiste el estado final de las ejecuciones.

### `app/observability/`
- `audit.py`: Escribe registros estructurados de `WorkflowEvent` en la base de datos.
- `metrics.py`: Contadores y temporizadores simples (compatibles con Prometheus o en memoria para el laboratorio).
- `tracing.py`: Contexto de identificadores de correlación (correlation ID) para logs estructurados correlacionados.

---

## 4. Reglas de Dependencia

```
api           → application
application   → ports, domain, infrastructure (interfaces de repositorios)
workflows     → ports, domain, tools (vía inyección)
domain        → nada externo
ports         → domain (tipos únicamente)
adapters      → ports, infrastructure
tools         → ports
workers       → application, infrastructure, workflows
observability → infrastructure (escritura en DB), domain (tipos)
```

**Dependencias prohibidas:**
- `workflows/` NO debe importar nada de `adapters/` directamente.
- `domain/` NO debe importar nada de `infrastructure/`, `adapters/` ni `workflows/`.
- Los nodos (`nodes`) NO deben importar sesiones de SQLAlchemy ni hacer llamadas HTTP de infraestructura de manera directa.

---

## 5. ¿Dónde Vive Cada Componente?

| Componente | Ubicación |
|---|---|
| LangGraph StateGraph | `app/workflows/*/graph.py` |
| LangGraph State (TypedDict) | `app/workflows/*/state.py` |
| LangGraph Nodes (Nodos) | `app/workflows/*/nodes.py` |
| Llamadas a LLM de LangChain | `app/adapters/llm/` + invocado desde nodos vía puerto |
| Salida estructurada de LLM | `app/workflows/*/nodes.py` (usando LangChain invoke) |
| Políticas / reglas de negocio | `app/domain/*/policies.py` |
| Acceso a base de datos (repositorio) | `app/adapters/db/` |
| AWS Lambda Falsa | `app/adapters/aws/fake_lambda.py` |
| Herramientas (Tool-calling de LangGraph) | `app/tools/` |
| Checkpointing | `app/infrastructure/checkpointer.py` |
| Pausa de intervención humana (HITL) | `app/workflows/shared/routing.py` + nodo HITL |
| Eventos de auditoría | `app/observability/audit.py` |
| Cola (tabla de trabajos) | `app/infrastructure/queue.py` |
| Bucle de sondeo del worker | `app/workers/workflow_worker.py` |
| Endpoints HTTP | `app/api/routes.py` |

---

## 6. Conexión de API, Worker, Cola y Workflows

### Ruta Síncrona (Fase 1)
```
POST /workflow-runs
  → WorkflowRunner.run_sync(command)
  → construye LangGraph, invoca el grafo
  → retorna el resultado final directamente
```

### Ruta Asíncrona (Fase 3+)
```
POST /workflow-runs
  → WorkflowRunner.enqueue(command)
  → inserta un registro WorkflowJob en la tabla workflow_jobs
  → retorna { run_id, status: "queued" } de inmediato

[Bucle de sondeo del worker]
  → obtiene el siguiente trabajo pendiente de la cola
  → construye el LangGraph desde el WorkflowRegistry
  → invoca el grafo configurando el checkpointer PostgresSaver
  → escribe los eventos de auditoría correspondientes
  → actualiza el estado final en WorkflowRun

GET /workflow-runs/{run_id}
  → lee el estado del WorkflowRun desde la base de datos

POST /workflow-runs/{run_id}/resume
  → actualiza el WorkflowRun con la decisión tomada por el humano
  → reencola el trabajo para reanudar el grafo desde el checkpoint
```

---

## 7. Checkpointing y Reanudación

El checkpointer de LangGraph persiste el estado completo después de la ejecución de cada nodo del grafo. Utilizamos `PostgresSaver` respaldado por nuestra base de datos PostgreSQL ejecutándose en el contenedor del servicio `db`. El `thread_id` utilizado para el checkpoint equivale al `run_id` del workflow. Cuando se produce una pausa de HITL:

1. El grafo emite un evento `HumanReviewRequired` y el nodo retorna un código de enrutamiento condicional especial.
2. El ejecutor (runner) actualiza el estado a `WorkflowRun.status = waiting_for_human_review`.
3. El checkpoint se guarda con el estado actual del grafo de forma persistente en PostgreSQL.
4. Cuando se invoca `POST /workflow-runs/{run_id}/resume`, el worker vuelve a invocar el grafo utilizando el mismo `thread_id`, inyectando la decisión del analista humano en el estado.
5. El grafo se reanuda de manera transparente desde el checkpoint persistido.

---

## 8. Límites de los Modelos de Lenguaje (LLM)

El LLM se trata estrictamente como una **herramienta de análisis y generación de textos**. Nunca:
- Lee de la base de datos o escribe en ella directamente.
- Llama a APIs externas de infraestructura.
- Toma decisiones operativas que evadan las políticas o reglas deterministas del negocio.

Los datos generados por el LLM siempre:
1. Se validan frente a un esquema robusto de Pydantic.
2. Se transmiten a un nodo determinista o función de política pura para la toma de decisiones definitivas.
3. Se registran de forma auditable como eventos de llamadas de herramientas.

---

## 9. Arquitectura de Pruebas (Testing)

```
Pruebas Unitarias:     domain/policies, domain/entities, tools (con adaptadores mock) - corre en contenedor
Integración:           adapters (PostgreSQL), comportamiento de Lambda falsa, nodos - corre en contenedor
Extremo a Extremo (E2E): invocación completa del workflow vía WorkflowRunner - corre en contenedor
Pruebas de API:        FastAPI TestClient - corre en contenedor
```

Ninguna prueba realiza llamadas reales a APIs de LLM comerciales (los adaptadores siempre se reemplazan con fakes deterministas en la suite de pruebas). El conjunto de pruebas se ejecuta por completo dentro del contenedor `api` contra la base de datos PostgreSQL de desarrollo y pruebas.
