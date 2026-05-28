# Anatomía de los Workflows: Walkthrough de Código

Este documento es una disección del código detrás de los workflows de Ato3000. Mientras que los otros documentos te explican *qué* es la arquitectura, este documento te explica *cómo* funciona línea por línea, con especial énfasis en el orquestador multi-agente (`agents.py` y `nodes.py`).

---

## 1. El Ciclo de Vida General (De la API a la Base de Datos)

Todo comienza cuando el usuario llama a la API. El `WorkflowRunner` (en `app/application/workflow_runner.py`) hace la "magia" de unir el mundo web (FastAPI) con el mundo de LangGraph.

1. **Construcción del Estado**: LangGraph no recibe un JSON crudo, recibe un diccionario que cumple con la definición de tu `TypedDict` (ej. `BaseWorkflowState`). El runner inyecta el `run_id`, el `workflow_type`, y el payload del usuario dentro de la clave `input`.
2. **Invocación**: El runner llama a `graph.ainvoke(initial_state, config)`. Aquí el control pasa a LangGraph.
3. **Ejecución del Grafo**: LangGraph revisa qué nodo es el `START`, ejecuta esa función de Python, recibe un *diccionario parcial*, lo fusiona con el estado global, y evalúa las aristas condicionales para saber a qué nodo ir después.
4. **Auditoría (El Decorador)**: En Ato3000, no queremos escribir `logger.info()` en cada línea. Por eso se creó el decorador `@audit_node("nombre", audit_logger)`. Este decorador envuelve el nodo:
   - Antes de ejecutar la función, emite un evento `NODE_STARTED` a la DB.
   - Si la función termina bien, emite `NODE_COMPLETED` y extrae variables clave (ej. `risk_score`) del resultado devuelto para guardarlo en la columna `metadata`.
   - Si falla, emite `NODE_FAILED`.

---

## 2. Disección de Flow 03: Supervisor Multi-Agent

Este es el flujo más complejo e interesante. En `app/workflows/03_supervisor_multiagent/`, en lugar de un camino lineal, tenemos un **agente supervisor** que toma decisiones y varios sub-agentes especialistas.

### A. El Agente de Extracción de Documentos (`make_document_agent`)

Este nodo es puramente de Inteligencia Artificial. Su objetivo es leer texto no estructurado y devolver JSON validado.

```python
@audit_node("document_agent", audit)
async def document_agent(state: SupervisorWorkflowState) -> dict:
    # 1. Leemos la petición del usuario desde el estado
    raw_request = state.get("input", {}).get("raw_request")

    # 2. Llamamos al LLM forzando una estructura Pydantic
    result: FinancialRequestExtraction = await llm_gateway.structured_output(
        prompt=raw_request, schema=FinancialRequestExtraction
    )
    
    # 3. Retornamos SOLO lo que cambió (LangGraph hace la fusión)
    return {
        "extracted_product_type": result.product_type,
        "extracted_customer_id": result.customer_id,
        "document_confidence": result.confidence,
        "completed_agents": ["document_agent"], # <-- IMPORTANTE: Reducer en acción
        "current_agent": "document_agent",
    }
```
**El Secreto de `completed_agents`**: En el `TypedDict` del estado, esta variable está declarada como `Annotated[list[str], operator.add]`. Esto significa que cuando devolvemos `["document_agent"]`, LangGraph **no borra** la lista anterior, sino que hace un `.append()` silencioso. Esto es vital para que el supervisor sepa qué agentes ya terminaron su trabajo.

### B. El Agente de Riesgo: Un Híbrido (`make_risk_agent`)

Este nodo demuestra por qué separamos la lógica de negocio del LLM.

```python
@audit_node("risk_agent", audit)
async def risk_agent(state: SupervisorWorkflowState) -> dict:
    customer = Customer(**state.get("customer"))

    # 1. Determinismo Puro (Lógica de Negocio Segura)
    risk_result = risk_service.calculate(customer)

    # 2. IA para Explicabilidad
    explanation_prompt = f"Explain the risk factors... Score: {risk_result.risk_score}"
    explanation = await llm_gateway.generate_text(explanation_prompt)

    # 3. Retorno
    return {
        "risk_score": risk_result.risk_score,
        "risk_label": risk_result.risk_label,
        "risk_explanation": explanation,
        "completed_agents": ["risk_agent"],
    }
```
No le pedimos al LLM "calcula el riesgo", porque el LLM se equivoca sumando o aplicando reglas estrictas. Usamos Python puro (`risk_service`) para el cálculo matemático, y luego usamos al LLM solo para generar un párrafo bonito (`explanation`) que el humano pueda leer.

### C. El Cerebro: El Enrutador (`supervisor_route` en `nodes.py`)

A diferencia de los frameworks como AutoGen donde los agentes "hablan" libremente entre ellos hasta perder el control, aquí el Supervisor es **completamente determinista**. Es una función Python pura que decide el futuro del grafo.

```python
def supervisor_route(state: SupervisorWorkflowState) -> str:
    completed = set(state.get("completed_agents", []))
    
    # 1. ¿Falló algo? Cortar ejecución.
    if state.get("errors"):
        return "error"

    # 2. ¿La IA extrajo mal los datos? Exigir revisión humana de inmediato.
    if state.get("document_ambiguous") and "human_review_agent" not in completed:
        return "human_review_agent"

    # 3. Forzar el orden de los sub-agentes secuencialmente
    if "risk_agent" not in completed:
        return "risk_agent"

    # 4. Regla de Negocio: Si el score es malo, intervenir humanamente.
    if state.get("risk_score") > 80 and "human_review_agent" not in completed:
        return "human_review_agent"

    # 5. Si pasamos todos los filtros, generar el resumen final.
    return "summary_agent"
```
**Consecuencias en la Base de Datos**: Como este enrutador controla el flujo, verás en la base de datos (tabla `workflow_events`) que los nodos se ejecutan en diferentes órdenes dependiendo de si el `risk_score` superó los 80 o si el documento original era ambiguo.

### D. La Magia de la Pausa (HITL): `make_human_review_agent`

Este nodo engaña a primera vista, parece que no hace nada:

```python
@audit_node("human_review_agent", audit)
async def human_review_agent(state: SupervisorWorkflowState) -> dict:
    human_decision = state.get("human_decision")

    # Si hay decisión, significa que acabamos de reanudar el flujo.
    if human_decision is not None:
        return {"final_decision": "approved" if human_decision["approved"] else "rejected"}

    # Si NO hay decisión, significa que apenas llegamos aquí.
    # No hacemos nada.
    return {"current_agent": "human_review_agent"}
```

**¿Cómo funciona realmente el proceso de pausa?**
1. En `graph.py` compilamos el grafo diciendo: `interrupt_before=["human_review_agent"]`.
2. El grafo avanza, el supervisor dice "ve al human_review_agent".
3. **PERO**, antes de entrar a ejecutar la función de arriba, LangGraph dice "¡Alto!". Serializa todo el estado en un JSON binario y lo guarda en la tabla del checkpointer de PostgreSQL (`checkpoints` y `checkpoint_writes`), asociado al `run_id`.
4. El hilo de Python **se muere** de forma segura. El status pasa a `waiting_for_human_review`.
5. Horas después, un analista de soporte aprueba en el frontend. La API recibe un POST a `/resume` con `{ "approved": true }`.
6. El `WorkflowRunner` toma ese payload, carga el checkpointer y usa `graph.aupdate_state()` inyectando `{ "human_decision": { "approved": true } }` directo en la memoria del grafo.
7. Luego llama a `graph.ainvoke(None, config)`. Al pasar `None`, LangGraph sabe que no empieza de cero. Carga la foto antigua, ve que estaba parado en `human_review_agent`, y ahora sí, ejecuta la función de arriba.
8. Esta segunda vez, la función revisa `state.get("human_decision")`, y como ahora sí existe, la procesa y el flujo continúa hasta el `END`.

---

## 3. Simulación Paso a Paso: Evolución Detallada del Estado

Para ayudarte a visualizar cómo se destraba cada pieza y cómo se modifica el grafo en memoria a lo largo del tiempo, aquí tienes una simulación paso a paso de una ejecución exitosa.

### Paso 1: Inicio del Grafo (`START`)

El cliente llama a la API enviando un texto libre (`raw_request`). `WorkflowRunner` inicia el flujo.

* **Estado Inicial en `START`:**
```json
{
  "raw_request": "Quiero solicitar un préstamo comercial de $50,000 para el cliente C-9999",
  "extracted_product_type": null,
  "extracted_amount": null,
  "extracted_customer_id": null,
  "document_confidence": null,
  "document_ambiguous": false,
  "customer": null,
  "risk_score": null,
  "risk_label": null,
  "risk_explanation": null,
  "compliance_passed": null,
  "compliance_blocking_rules": [],
  "current_agent": null,
  "next_agent": null,
  "completed_agents": [],
  "human_decision": null,
  "routing_signal": null,
  "final_summary": null,
  "final_decision": null,
  "errors": []
}
```

---

### Paso 2: Ejecución de `document_agent`

Este nodo toma `raw_request`, llama al LLM forzando la estructura JSON, y retorna un diccionario parcial.

* **Retorno del Nodo (`document_agent`):**
```python
{
    "raw_request": "Quiero solicitar un préstamo comercial de $50,000 para el cliente C-9999",
    "extracted_product_type": "loan",
    "extracted_amount": 50000.0,
    "extracted_customer_id": "C-9999",
    "document_confidence": 0.95,
    "document_ambiguous": false,
    "completed_agents": ["document_agent"],
    "current_agent": "document_agent"
}
```
* **Estado en Memoria Combinado por LangGraph:**
  * Las claves directas se sobreescriben con los nuevos valores.
  * La lista `completed_agents` usa el reductor `operator.add`, por lo que se convierte en `["document_agent"]`.

---

### Paso 3: Ejecución de `load_customer`

El grafo tiene una arista directa de `document_agent` a `load_customer`. Este nodo toma `extracted_customer_id` ("C-9999"), busca en la base de datos, y guarda los datos cargados.

* **Retorno del Nodo (`load_customer`):**
```python
{
    "customer": {
        "customer_id": "C-9999",
        "name": "Acme Corp",
        "country": "AR",
        "credit_score": 750,
        "is_active": true
    },
    "completed_agents": ["load_customer"],
    "current_agent": "load_customer"
}
```
* **Estado en Memoria Combinado por LangGraph:**
  * `customer` ahora tiene los datos del cliente.
  * `completed_agents` se combina (`["document_agent"] + ["load_customer"]`) dando como resultado: `["document_agent", "load_customer"]`.

---

### Paso 4: Llegada al Enrutador del `supervisor`

El nodo `load_customer` tiene una arista directa hacia `supervisor`. El supervisor es evaluado llamando a la función condicional `supervisor_route(state)`.

1. `supervisor_route` extrae `completed = {"document_agent", "load_customer"}`.
2. Compara las condiciones del enrutador:
   - ¿`errors` está presente? No.
   - ¿`document_ambiguous` es `True`? No, es `false` (confianza fue 0.95).
   - ¿`risk_agent` está en `completed`? **No**.
3. **Decisión del Supervisor**: Retorna `"risk_agent"`. El grafo redirige el flujo hacia el nodo `risk_agent`.

---

### Paso 5: Ejecución de `risk_agent`

El agente de riesgo toma la información de `customer` en el estado, realiza el cálculo de negocio determinista y genera una explicación con el LLM.

* **Retorno del Nodo (`risk_agent`):**
```python
{
    "risk_score": 45,
    "risk_label": "medium",
    "risk_explanation": "El score crediticio del cliente es excelente (750), resultando en un riesgo medio-bajo de impago.",
    "completed_agents": ["risk_agent"],
    "current_agent": "risk_agent"
}
```
* **Estado en Memoria Combinado por LangGraph:**
  * `risk_score` ahora es `45`.
  * `completed_agents` acumula: `["document_agent", "load_customer", "risk_agent"]`.

El flujo tiene una arista directa que vuelve a `supervisor` para ser evaluado nuevamente.

---

### Paso 6: Nueva evaluación del `supervisor`

La función `supervisor_route(state)` corre con el nuevo estado:
1. `completed = {"document_agent", "load_customer", "risk_agent"}`.
2. Evaluación paso a paso de las condiciones:
   - ¿`risk_agent` en `completed`? Sí, ya terminó.
   - ¿`compliance_agent` en `completed`? **No**.
3. **Decisión del Supervisor**: Retorna `"compliance_agent"`. El grafo avanza a `compliance_agent`.

---

### Paso 7: Ejecución de `compliance_agent`

Este nodo evalúa las reglas deterministas de cumplimiento utilizando `customer` y el `risk_score` (45) que se guardó en el estado en el Paso 5.

* **Retorno del Nodo (`compliance_agent`):**
```python
{
    "compliance_passed": true,
    "compliance_blocking_rules": [],
    "completed_agents": ["compliance_agent"],
    "current_agent": "compliance_agent"
}
```
* **Estado en Memoria Combinado por LangGraph:**
  * `compliance_passed` se actualiza a `true`.
  * `completed_agents` acumula: `["document_agent", "load_customer", "risk_agent", "compliance_agent"]`.

El flujo vuelve automáticamente a `supervisor`.

---

### Paso 8: Evaluación final del `supervisor` (Camino Estándar)

La función `supervisor_route(state)` corre con:
1. `completed = {"document_agent", "load_customer", "risk_agent", "compliance_agent"}`.
2. Evaluación paso a paso de las condiciones:
   - ¿`risk_agent` en `completed`? Sí.
   - ¿`compliance_agent` en `completed`? Sí.
   - ¿El `risk_score` es mayor a 80? No (es 45).
3. Como todas las piezas y validaciones previas están completadas, el supervisor decide avanzar al paso final.
4. **Decisión del Supervisor**: Retorna `"summary_agent"`. El grafo avanza a `summary_agent`.

---

### Paso 9: Ejecución de `summary_agent` y Fin del Grafo

El agente final resume todo el proceso y consolida la decisión.

* **Retorno del Nodo (`summary_agent`):**
```python
{
    "final_summary": "Solicitud de préstamo aprobada con éxito. El cliente presenta un puntaje crediticio de 750 con riesgo medio (45) y cumple con todas las políticas de cumplimiento vigentes.",
    "final_decision": "approved",
    "completed_agents": ["summary_agent"],
    "current_agent": "summary_agent"
}
```
* **Estado Final (Guardado en Checkpoint y retornado al cliente):**
  * `completed_agents` finaliza con: `["document_agent", "load_customer", "risk_agent", "compliance_agent", "summary_agent"]`.
  * El grafo llega a la arista `summary_agent` -> `END` y la ejecución finaliza de manera limpia.

---

## 4. ¿Qué pasa si hay un caso especial (Trabas y Destrabas)?

### Caso A: El documento es ambiguo (`document_confidence < 0.7`)
1. El `document_agent` evalúa el texto y retorna `"document_ambiguous": true`.
2. Al llegar a `load_customer`, este nodo detecta la ambigüedad y pre-configura la decisión como `"final_decision": "referred"`.
3. Al llegar a `supervisor`, `supervisor_route` evalúa la regla:
   ```python
   if document_ambiguous and "document_agent" in completed and "human_review_agent" not in completed:
       return "human_review_agent"
   ```
4. El supervisor decide ir inmediatamente a `"human_review_agent"`, **salteándose** por el momento a `risk_agent` y `compliance_agent`.
5. Al intentar entrar a `human_review_agent`, LangGraph detiene el flujo porque está configurado con `interrupt_before=["human_review_agent"]`.
6. **Destrabe**: Cuando el humano aprueba en el panel y envía el POST de reanudación, el backend actualiza el estado inyectando `human_decision`. Al reanudarse, la función `human_review_agent` procesa la decisión del analista y retorna `"completed_agents": ["human_review_agent"]`. El flujo vuelve al supervisor, y al estar `human_review_agent` en la lista de completados, se desbloquea el enrutamiento directo a `summary_agent`, finalizando la tarea.

### Caso B: El score de riesgo es demasiado alto (`risk_score > 80`)
1. El flujo corre con normalidad hasta el `risk_agent`.
2. El `risk_agent` calcula un `risk_score` de **85**.
3. El flujo vuelve al supervisor. Como `"compliance_agent"` no ha corrido, se ejecuta primero `"compliance_agent"`.
4. Tras correr `"compliance_agent"`, el flujo vuelve al supervisor. Ahora `completed` tiene a `compliance_agent`, pero el supervisor ve:
   ```python
   if risk_score > 80 and "human_review_agent" not in completed:
       return "human_review_agent"
   ```
5. El supervisor desvía el flujo a `"human_review_agent"`, pausando el sistema.
6. **Destrabe**: El humano interactúa, reanuda el flujo, y `human_review_agent` se marca en `completed_agents`, permitiendo al supervisor enviar finalmente todo al `summary_agent` para el cierre formal.

