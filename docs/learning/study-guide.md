# Guía de Estudio de Ato3000: LangChain & LangGraph

Esta guía está diseñada para que aprendas, domines y puedas defender el proyecto Ato3000 en entrevistas técnicas o en tu trabajo diario. Aquí aprenderás cómo este repositorio implementa agentes utilizando las herramientas más modernas del ecosistema: **LangChain** y **LangGraph**.

---

## 1. Ruta de Estudio Recomendada

Si acabas de llegar al proyecto, sigue este orden exacto de lectura para entender el contexto completo:

1. **`README.md` (Raíz)**: Entiende qué hace el proyecto a nivel general, cómo instalarlo y arrancarlo con Docker.
2. **`docs/design.md`**: El documento más importante. Lee cómo se mapean los conceptos de negocio a código y cómo funciona la **Arquitectura Hexagonal** (Puertos y Adaptadores). 
3. **`docs/workflow-design.md`**: Una guía paso a paso de cómo crear un flujo de trabajo nuevo. Este es el lado "práctico" del diseño.
4. **Esta Guía (`docs/study-guide.md`)**: Aterriza los conceptos arquitectónicos a las herramientas específicas (LangChain y LangGraph).
5. **`docs/interview-prep.md`**: Úsalo para ponerte a prueba. Son preguntas comunes de entrevistas respondidas con el diseño de Ato3000.
6. **`docs/production-notes.md`**: ¿Cómo llevar esto a la vida real en AWS? (De Docker Compose a ECS/Lambda y SQS).

---

## 2. LangChain en Ato3000

Ato3000 **no usa LangChain como framework monolítico** (evita cadenas y dependencias rígidas), sino que lo usa como un *Gateway* estandarizado para interactuar con Modelos de Lenguaje (LLMs) y definir herramientas.

### 2.1 El Gateway de LLM (`adapters/llm/langchain_gateway.py`)
En arquitecturas hexagonales, no dependes directamente de OpenAI o Anthropic. Creas un puerto (`ports/llm_gateway.py`) y un adaptador. El adaptador `LangchainGateway` utiliza las clases base de LangChain (como `ChatOpenAI`) para hacer la llamada real.
* **Qué estudiar**: Busca en el código cómo el gateway utiliza el método `.with_structured_output(Schema)` de LangChain. Esto es crítico: obliga al LLM a devolver un JSON válido que coincida con un modelo Pydantic, en lugar de texto libre que luego hay que parsear manualmente.

### 2.2 Herramientas (Tools) (`app/tools/*_tool.py`)
En workflows como el `02_tools_and_lambdas`, el modelo necesita llamar APIs externas o bases de datos. 
* **Qué estudiar**: Revisa cómo se usa el decorador `@tool` de `langchain_core.tools`.
* **Cómo funciona aquí**: En lugar de que la herramienta contenga lógica de base de datos directa, nuestras herramientas de LangChain reciben los "puertos" inyectados (ej. `CustomerRepository`). Esto mantiene las herramientas agnósticas a la infraestructura subyacente y fáciles de testear unitariamente.

---

## 3. LangGraph en Ato3000

LangGraph es el corazón de la orquestación. Es una librería para construir aplicaciones estatales y multi-agente como grafos.

### 3.1 El Estado y `TypedDict`
Todo workflow tiene un estado. LangGraph se basa en un diccionario de tipos estáticos (`TypedDict`).
* **Qué estudiar**: Revisa `app/workflows/01_basic_stateful/state.py` o similares.
* **El patrón Reducer**: Presta atención a `Annotated[list, operator.add]`. LangGraph por defecto sobrescribe los valores del estado. Si usas el reductor `operator.add`, LangGraph hace `append` a la lista existente. Esto es vital para llevar el historial de mensajes o acumular errores sin perder información.

### 3.2 Nodos (`app/workflows/*/nodes.py` o `graph.py`)
Un nodo es solo una función en Python. 
* **Regla de oro de Ato3000**: Los nodos NUNCA modifican el estado de entrada. Siempre retornan un diccionario "parcial". LangGraph se encarga automáticamente de fusionar este diccionario parcial con el estado global subyacente.

### 3.3 Grafos y Enrutamiento (`StateGraph`)
* **Qué estudiar**: Mira cómo se llama a `workflow.add_node()` y `workflow.add_conditional_edges()`.
* Las aristas condicionales permiten flujos de decisión dinámicos (ej: si el LLM dice "Fraude", enrutar al nodo de "Rechazo", si no, enrutar a "Aprobación").

### 3.4 Persistencia (Checkpointing)
LangGraph permite "pausar" un workflow y "reanudarlo" días después, o recuperar su estado tras una caída del servidor.
* **Qué estudiar**: El uso de `PostgresSaver` en `infrastructure/checkpointer.py`.
* LangGraph guarda una foto (snapshot) del estado después de cada nodo utilizando una clave llamada `thread_id` (que en nuestro caso es igual al `run_id` del workflow).

### 3.5 Intervención Humana (Human-in-the-loop / HITL)
* **El concepto clave**: Revisa cómo se compila el grafo: `app = workflow.compile(interrupt_before=["human_review_node"])`.
* Al usar `interrupt_before`, el workflow ejecuta todo, guarda el estado en Postgres, y lanza una interrupción justo antes de ejecutar el nodo de revisión manual. El worker de Python queda libre. Cuando el humano aprueba vía API, el sistema recupera el estado desde la base de datos inyectando la nueva información y continúa donde lo dejó.

### 3.6 Supervisor Multi-Agente (`03_supervisor_multiagent`)
En flujos avanzados, no tienes un solo LLM, tienes varios (agente investigador, agente redactor, supervisor).
* **Qué estudiar**: Busca cómo un nodo actúa como "Router" o "Supervisor". Lee el estado, determina quién debe actuar (devolviendo el nombre del siguiente nodo) y transfiere el control. Es una máquina de estados finita gobernada por un LLM.

---

## 4. Ejercicios Prácticos para Dominar el Proyecto

Para poder defender este proyecto en una entrevista, debes ensuciarte las manos. Realiza estos ejercicios localmente:

1. **Modifica un Nodo Determinista**:
   Ve a un workflow existente y cambia la lógica de un nodo de negocio (ej. cambia un umbral de riesgo de > 80 a > 90). Ejecuta los tests unitarios para verificar tu cambio (`pytest tests/`).
2. **Añade un campo al Estado**:
   Añade un campo nuevo al `BaseWorkflowState` (ej. `ip_address: str`). Haz que el nodo inicial lo lea desde el `input` y lo asigne. Verifica en la base de datos (con un cliente PostgreSQL) que el checkpoint lo guarda correctamente.
3. **Pausa y Reanuda Manualmente (HITL)**:
   Arranca el proyecto con Docker Compose (`docker compose up`). Usa Postman para iniciar un workflow que termine en pausa (`waiting_for_human_review`). Revisa la tabla `workflow_jobs` o la base de datos de LangGraph para ver el estado guardado. Luego llama al endpoint `/resume` para ver cómo continúa el workflow.
4. **Falla y Observa**:
   Fuerza un error dentro de un nodo (ej. haz un `raise ValueError("Test error")`). Observa cómo el WorkflowRunner captura la excepción, actualiza el estado a `failed` y emite el evento correspondiente en la tabla `workflow_events` (Audit Trail).

¡Buena suerte en tu estudio! Con dominar la interacción entre los puertos/adaptadores y el checkpointer de LangGraph, tendrás el 90% del éxito garantizado.
