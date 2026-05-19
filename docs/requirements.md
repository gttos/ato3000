# Ato3000 — Requisitos

## 1. Objetivo del Proyecto

**Ato3000** es un laboratorio de ingeniería personal para aprender y practicar el diseño y la implementación de **workflows agénticos, con estado (stateful) y observables** utilizando herramientas nativas de Python.

El contexto profesional objetivo es prepararse para un rol de ingeniería backend/IA que trabaje con **LangGraph + LangChain + AWS Lambdas**, reemplazando o superando plataformas de automatización como n8n con sistemas de workflow programáticos, testeables y auditables.

El proyecto **no** es un sistema de producción. Es una plataforma de aprendizaje seria y estructurada diseñada para producir artefactos de ingeniería reales: código tipado, módulos testeados, decisiones documentadas y opciones de arquitectura defendibles.

---

## 2. Alcance

### En alcance (In scope)

- Un **monorepo unificado** que contiene tres workflows incrementales que comparten una arquitectura común, completamente contenedorizados usando Docker.
- Una **capa HTTP de FastAPI** ejecutándose en un contenedor Docker para activar y consultar ejecuciones de workflows.
- Una **capa de orquestación de LangGraph** con estado tipado, nodos, enrutamiento condicional y checkpointing.
- **Nodos de LLM** (a través de LangChain) para clasificación de intención, extracción de entidades y resumen.
- **Nodos deterministas** para validación de datos, evaluación de políticas y controles de cumplimiento (compliance).
- **Sistema de herramientas (tools)**: herramientas controladas utilizables por agentes de LangGraph (búsqueda de clientes, puntuación de riesgo, cumplimiento, auditoría).
- **Adaptador de Lambda Falsa (Fake Lambda)**: una función de Python local que simula una integración con AWS Lambda (para puntuación de riesgo).
- **Base de datos local**: PostgreSQL ejecutándose en un contenedor Docker para desarrollo y pruebas.
- **Cola/Worker local**: ejecutándose en un contenedor de Docker dedicado para el worker, utilizando una tabla `workflow_jobs` respaldada por la base de datos en PostgreSQL para la ejecución asíncrona de workflows.
- **Checkpointing**: persistencia y reanudación del estado del workflow utilizando el checkpointer persistente de LangGraph (`PostgresSaver` en Docker).
- **Intervención Humana (Human-in-the-loop - HITL)**: pausar un workflow en espera de la aprobación humana, reanudarlo a través de la API.
- **Registro de auditoría (Audit trail)**: registro de eventos estructurado y consultable para cada ejecución de workflow.
- **Pruebas (Tests)**: pruebas unitarias, de integración y de extremo a extremo (E2E) ejecutándose dentro de contenedores Docker utilizando pytest.
- **Observabilidad**: registro estructurado, métricas básicas, historial de eventos por ejecución.

### Fuera de alcance (inicialmente)

- Infraestructura real de AWS (Lambda, SQS, Step Functions, DynamoDB).
- Bases de datos vectoriales o pipelines de RAG.
- Ajuste fino (fine-tuning) o entrenamiento de modelos.
- Interfaz de usuario visual o dashboard.
- Sistemas multi-inquilino (multi-tenant) o de autenticación.
- Más de 3 workflows en la versión inicial.
- Kubernetes u orquestación de contenedores más allá de Docker Compose para desarrollo local.
- Endurecimiento para producción (rate limiting, disyuntores/circuit breakers, autenticación completa).

---

## 3. Lo que Queremos Aprender

| Concepto | Cubierto en |
|---|---|
| StateGraph, Estado, Nodos, Bordes (Edges) | Workflow 01 |
| Enrutamiento condicional en LangGraph | Workflow 01 |
| Estado tipado con Pydantic | Todos los workflows |
| Herramientas y patrones de llamada a herramientas | Workflow 02 |
| Patrón Adaptador para DB/Lambda/LLM | Workflow 02 |
| Patrones Repositorio + Puerto (Repository + Port) | Workflow 02 |
| Patrón Política (Policy) para reglas de negocio | Workflow 02 |
| Registro de auditoría y abastecimiento de eventos (event sourcing) | Workflow 02 |
| Reintentos y manejo de errores en nodos | Workflow 02 |
| Ejecución asíncrona a través de cola + worker | Fase 3 |
| Checkpointing en LangGraph | Fase 4 |
| Intervención humana (HITL) y reanudación | Fase 4 |
| Patrones multi-agente supervisores | Workflow 03 |
| Salida estructurada de LLM + validación | Todos los workflows |
| Registro (logging) estructurado y observable | Fase 6 |
| Pruebas de nodos, políticas y herramientas | Todas las fases |

---

## 4. Workflows

### Workflow 01: Workflow Básico con Estado (`01_basic_stateful`)

- **Caso**: Procesar una solicitud de cliente simple ("Quiero revisar mi línea de crédito").
- **Objetivo**: Aprender StateGraph, estado tipado, nodos, bordes (edges), enrutamiento condicional.
- **Uso de LLM**: Clasificación de intención, extracción de entidades, generación de respuestas.
- **Infraestructura**: Ninguna (datos predefinidos, sin base de datos).

### Workflow 02: Herramientas + DB + Lambda Falsa (`02_tools_and_lambdas`)

- **Caso**: Procesar una solicitud financiera utilizando datos reales de clientes.
- **Objetivo**: Combinar nodos de LLM, nodos deterministas, herramientas, adaptadores, políticas.
- **Infraestructura**: PostgreSQL, Lambda falsa, registro de auditoría.
- **Traspaso humano (Human handoff)**: Si el `risk_score > 80`.

### Workflow 03: Supervisor + Subagentes (`03_supervisor_multiagent`)

- **Caso**: Analizar una solicitud de producto financiero utilizando agentes/componentes especializados.
- **Objetivo**: Practicar la orquestación multi-agente con límites claros entre el LLM y la lógica determinista.
- **Agentes**: Supervisor, agente de documentos (document_agent), agente de riesgo (risk_agent), agente de cumplimiento (compliance_agent), agente de resumen (summary_agent).

---

## 5. Restricciones Técnicas

- Python 3.12+ (ejecutándose exclusivamente en entornos contenedorizados)
- Docker y Docker Compose para la orquestación de la infraestructura local
- FastAPI (capaz de asincronía, Pydantic v2)
- LangGraph 0.2+ (StateGraph, checkpointing, HITL)
- LangChain (abstracción de LLM, salida estructurada)
- PostgreSQL (ejecutándose localmente a través de Docker para almacenamiento persistente, cola y checkpointing)
- pytest para todas las pruebas ejecutándose dentro de contenedores
- Pydantic v2 para todos los esquemas y estados
- Sin claves API codificadas (hardcoded) — variables de entorno a través de `.env` y paso de entornos/secretos de Docker
- Sin mezclar infraestructura con lógica de dominio
- Sin acceso directo a la base de datos dentro de los nodos del grafo de LangGraph

---

## 6. Decisiones Principales (Resumen)

| Decisión | Elección | Rationale (Justificación) |
|---|---|---|
| Orquestación | LangGraph | Python nativo, grafos con estado, checkpointing, soporte HITL |
| Abstracción de LLM | LangChain | Salida estructurada, reintentos, agnóstico del modelo |
| Modelado de Estado | Pydantic TypedDict | Tipado seguro, serializable, compatible con LangGraph |
| Cola | Tabla `workflow_jobs` respaldada por DB | Inspeccionable, determinista, sin dependencias externas, ejecutándose en el contenedor PostgreSQL |
| Checkpointer | PostgreSQL (`PostgresSaver` en Docker) | Checkpointer persistente local que refleja el comportamiento de Postgres en producción y maneja la concurrencia perfectamente |
| Base de Datos (DB) | PostgreSQL en Docker | Configuración de base de datos de grado de producción localmente a través de Docker Compose |
| Lambda Falsa | Adaptador local de Python detrás de puerto/interfaz | Testeable, intercambiable por una Lambda real |
| Arquitectura | Modular / Hexagonal ligera | Separación clara, no sobre-diseñada |
| Contenedorización | Docker + Docker Compose | Replicación limpia del entorno, facilidad de ejecución para API, Worker y DB |

---

## 7. Criterios de Éxito

Después de completar todas las fases, el ingeniero debería ser capaz de:

1. Describir e implementar un workflow con estado de LangGraph desde cero.
2. Separar claramente la lógica de LLM, la lógica determinista, las herramientas y la infraestructura.
3. Agregar una integración de Lambda falsa detrás de un puerto/interfaz.
4. Pausar un workflow para revisión humana y reanudarlo a través de la API.
5. Escribir pruebas unitarias para nodos, políticas y herramientas de forma independiente.
6. Leer el registro de auditoría de cualquier ejecución de workflow.
7. Explicar todas las decisiones arquitectónicas con sus ventajas y desventajas.
8. Defender este diseño en una entrevista técnica.
