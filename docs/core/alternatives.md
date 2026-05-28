# Ato3000 — Alternativas y Decisiones

Cada decisión a continuación sigue el formato estructurado:

```
Decisión:
Opción elegida:
Por qué:
Alternativas consideradas:
Ventajas y desventajas (Trade-offs):
Notas de producción:
```

---

## Decisión 1: Motor de Orquestación

**Decisión:** Qué motor utilizar para la orquestación de workflows con estado.

**Opción elegida:** LangGraph (StateGraph)

**Por qué:**
- Python nativo, sin necesidad de aprender un lenguaje de definición basado en YAML o DSL.
- Soporte de primer nivel para estado tipado, enrutamiento condicional y checkpointing.
- Intervención humana (Human-in-the-loop) integrada nativamente en el framework.
- Diseñado explícitamente para workflows agénticos con combinación de nodos de LLM y deterministas.
- Utilizado en producción por empresas líderes en la construcción de workflows impulsados por LLM.

**Alternativas consideradas:**
- **AWS Step Functions**: grado de producción, pero requiere AWS, definiciones complejas en YAML/JSON y es más difícil de probar localmente.
- **Prefect / Airflow**: excelente para pipelines de datos tradicionales, pero no diseñado para patrones agénticos de LLM ni estados interactivos o pausas arbitrarias de ejecución.
- **Temporal**: extremadamente robusto y potente, pero con una sobrecarga operativa y de infraestructura demasiado pesada para un laboratorio personal.
- **Máquina de estados personalizada**: posible de implementar, pero significaría reinventar la rueda y desenfocarse del objetivo principal de aprendizaje.

**Ventajas y desventajas (Trade-offs):**
- LangGraph es menos maduro que Prefect o Temporal para la orquestación pura de workflows generales de TI.
- La depuración de grafos de LangGraph requiere comprender en profundidad sus patrones de ejecución y reducers.

**Notas de producción:** Step Functions o Temporal serian reemplazos viables en entornos corporativos masivos. La arquitectura de LangGraph mapea limpiamente a los estados y transiciones de Step Functions.

---

## Decisión 2: Implementación de la Cola de Trabajo

**Decisión:** Cómo implementar la ejecución de workflows asíncronos sin introducir dependencias de infraestructura externas.

**Opción elegida:** Tabla `workflow_jobs` respaldada por la base de datos PostgreSQL.

**Por qué:**
- Altamente inspeccionable en cualquier momento mediante consultas estándar de SQL.
- Comportamiento determinista en las pruebas.
- Sin infraestructura adicional de colas (evitamos agregar Redis, RabbitMQ o Celery en el laboratorio).
- Más cercana a una cola real de producción que una cola simple en memoria.
- Fácil de añadir conteo de reintentos, tiempos de visibilidad (visibility timeouts) y estados de control.

**Alternativas consideradas:**
- **Cola en memoria (asyncio.Queue)**: simple, pero todos los trabajos se pierden al reiniciar el proceso del servidor y no puede inspeccionarse externamente.
- **Redis + Celery**: más potente pero introduce dependencias externas complejas para un laboratorio local.
- **AWS SQS**: grado de producción, pero requiere credenciales de AWS y conexión a internet constante.
- **RQ (Redis Queue)**: más limpio que Celery pero requiere de todas formas un servidor de Redis corriendo.

**Ventajas y desventajas (Trade-offs):**
- Basada en sondeo (polling), no en notificaciones push instantáneas, lo que introduce un pequeño retraso de latencia entre el encolamiento y la ejecución.
- Menos rendimiento de rendimiento puro que Redis en escenarios de altísimo rendimiento.
- Requiere un manejo cuidadoso de workers concurrentes mediante bloqueos a nivel de fila.

**Notas de producción:** Reemplazar por AWS SQS, EventBridge Pipes o Redis + Celery dependiendo de la infraestructura y el volumen del entorno de producción final.

---

## Decisión 3: Checkpointer

**Decisión:** Dónde persistir el estado de ejecución de los workflows de LangGraph para admitir pausas y reanudaciones (HITL).

**Opción elegida:** `PostgresSaver` de LangGraph (dentro de Docker Compose).

**Por qué:**
- Refleja el entorno de producción de la manera más realista posible.
- El checkpointer de PostgreSQL (`PostgresSaver`) maneja a la perfección la concurrencia de múltiples workers, bloqueos y entornos distribuidos.

**Alternativas consideradas:**
- **MemorySaver únicamente**: los checkpoints se pierden al reiniciar el proceso, inútil para flujos HITL reales que requieren persistencia prolongada.
- **Checkpointer personalizado sobre Redis**: añade dependencia de Redis y aumenta innecesariamente la complejidad.

**Ventajas y desventajas (Trade-offs):**
- Requiere tener PostgreSQL en ejecución para todas las ejecuciones (gestionado limpiamente mediante Docker Compose).

**Notas de producción:** En entornos de producción reales, `PostgresSaver` (RDS Postgres) es el estándar de facto. Alternativamente, se puede escribir un checkpointer personalizado para DynamoDB si la arquitectura es serverless nativa.

---

## Decisión 4: Base de Datos Local

**Decisión:** Qué base de datos utilizar para almacenar los datos de clientes, ejecuciones de workflows y eventos de auditoría.

**Opción elegida:** PostgreSQL ejecutándose en un contenedor Docker (SQLAlchemy ORM).

**Por qué:**
- Capacidad local de grado de producción: bloqueos a nivel de fila, aislamiento correcto de transacciones y accesos concurrentes reales.
- Gestionado completamente vía Docker Compose, requiriendo cero instalaciones manuales de PostgreSQL en el sistema anfitrión.
- SQLAlchemy ORM se mapea de forma nativa y limpia a PostgreSQL.

**Alternativas consideradas:**
- **Base de datos local basada en archivos (como SQLite)**: carece de bloqueos a nivel de fila apropiados para workers concurrentes, lo que provocaría errores de base de datos bloqueada y condiciones de carrera.
- **Base de datos de archivos local -> Migración a PostgreSQL posterior**: provoca la escritura de consultas y patrones específicos que se rompen al migrar. Adoptar PostgreSQL en Docker Compose desde el primer día garantiza compatibilidad total y comportamientos exactos de producción.
- **LocalStack DynamoDB**: añade sobrecarga de uso de AWS CLI/SDK innecesaria para la interacción con la base de datos local.

**Ventajas y desventajas (Trade-offs):**
- Requiere ejecutar un contenedor Docker de Postgres (administrado automáticamente por Docker Compose).

**Notas de producción:** Utilizar PostgreSQL (Amazon RDS o Aurora) para todos los metadatos, trabajos de la cola, checkpointing y logs de auditoría.

---

## Decisión 5: FastAPI Síncrono vs Worker Asíncrono

**Decisión:** Cómo manejar la ejecución de workflows en relación con la petición HTTP recibida.

**Opción elegida:** Asíncrono por defecto — la solicitud HTTP simplemente encola un trabajo (job), y el worker lo ejecuta de manera independiente.

**Por qué:**
- Los workflows pueden tardar segundos o minutos; bloquear la respuesta HTTP de la API es inaceptable.
- Sigue patrones de producción recomendados (separación de API y Worker).
- Permite al ingeniero aprender a estructurar patrones de ejecución asíncronos reales.
- La Fase 1 puede usar un corredor síncrono para simplicidad pedagógica inicial, y luego graduarse a asíncrono.

**Alternativas consideradas:**
- **Ejecución síncrona/bloqueante por request**: simple pero no escala, mala experiencia de usuario (UX) para workflows largos.
- **BackgroundTasks de FastAPI**: mejor que bloquear la respuesta, pero carece de persistencia (si el servidor se cae, el trabajo se pierde).
- **Celery**: worker asíncrono de grado de producción, pero demasiado pesado y complejo de configurar para este laboratorio.

**Ventajas y desventajas (Trade-offs):**
- La Fase 1 comienza síncrona por simplicidad inicial, y luego transiciona a asíncrona en la Fase 3.
- La API siempre retorna `{ status: "queued" }` en modo asíncrono, requiriendo que el cliente haga sondeo (polling) o escuche eventos para obtener el resultado.

**Notas de producción:** En AWS, este patrón se mapea directamente a: API Gateway → SQS → Lambda o Worker en ECS Fargate.

---

## Decisión 6: Estilo Arquitectónico

**Decisión:** Qué patrón de arquitectura aplicar en el repositorio.

**Opción elegida:** Modular + Hexagonal Ligera (Puertos y Adaptadores) + Orientado a Workflows

**Por qué:**
- Separación clara de LangGraph (orquestación) de la lógica de negocio pura (dominio) y de la infraestructura (base de datos, adaptadores).
- Los puertos permiten intercambiar adaptadores fácilmente (por ejemplo, intercambiar la Lambda falsa por una llamada real a AWS Lambda).
- La agrupación orientada a workflows (un directorio estructurado por cada workflow) mantiene cada caso de uso autocontenido.
- No sobrediseñado: sin raíces de agregados (aggregate roots) ni abastecimiento de eventos (event sourcing) complejos a nivel de dominio, solo registro de auditoría estructurado.

**Alternativas consideradas:**
- **DDD completo**: más riguroso, pero con una sobrecarga innecesaria para un laboratorio de 3 workflows.
- **Estructura plana**: todo en una carpeta básica. Imposible de mantener o razonar a medida que el proyecto crece.
- **MVC tradicional por capas**: clásico pero no se adapta bien a los patrones de workflows orientados a estado y agénticos.

**Ventajas y desventajas (Trade-offs):**
- Requiere más archivos y directorios iniciales que una estructura de archivos plana.
- Mayor sobrecarga cognitiva al principio.
- Se amortiza inmediatamente al escribir pruebas unitarias independientes para nodos y políticas.

**Notas de producción:** Esta estructura se mapea perfectamente a un microservicio de producción maduro y robusto en Python.

---

## Decisión 7: Lambda Falsa vs Lambda Real

**Decisión:** Cómo simular la integración con AWS Lambda de manera local en desarrollo.

**Opción elegida:** Adaptador local de Python detrás de un puerto `RiskScoringService`.

**Por qué:**
- El workflow interactúa con la interfaz del puerto, no con la Lambda directamente (inversión de dependencias).
- El adaptador falso simula escenarios reales: éxito, tiempo de espera agotado (timeout), errores de servicio y respuestas inválidas.
- Permite cambiar al adaptador de la Lambda real sin tocar una sola línea de código del workflow o del dominio.
- No se necesitan credenciales de AWS en el desarrollo local cotidiano.

**Alternativas consideradas:**
- **LocalStack**: simula APIs de AWS localmente. Más realista pero añade complejidad innecesaria a la infraestructura local del laboratorio.
- **AWS SAM Local**: permite ejecutar Lambdas reales localmente pero requiere definir plantillas de SAM y recursos locales pesados.
- **Mock HTTP directo**: simple, pero representa menos los patrones reales asíncronos y robustos de integración de puertos.

**Ventajas y desventajas (Trade-offs):**
- El adaptador falso no simula arranques en frío (cold starts), configuraciones de red VPC o políticas de IAM.
- Es completamente suficiente para aprender y validar el patrón de diseño de integración.

**Notas de producción:** Reemplazar `FakeLambdaRiskScoringService` por un `BotoRiskScoringService` que invoca la función de AWS Lambda real a través de la librería `boto3.invoke()`.

---

## Decisión 8: Framework de LLM

**Decisión:** Cómo abstraer y estructurar las llamadas a los modelos de lenguaje (LLM).

**Opción elegida:** LangChain con salida estructurada (`.with_structured_output()`)

**Por qué:**
- Las abstracciones `ChatOpenAI` de LangChain (y otros proveedores) se integran nativa y perfectamente con LangGraph.
- La salida estructurada combinada con la validación de esquemas de Pydantic es una característica integrada de primer nivel.
- Lógica de reintentos robusta e integrada mediante `.with_retry()`.
- Facilidad extrema para cambiar el proveedor del modelo de lenguaje de base (OpenAI, Anthropic, Ollama local, etc.).

**Alternativas consideradas:**
- **OpenAI SDK directo**: más ligero, pero carece de gestores integrados para reintentos automáticos, conversión directa a esquemas estructurados y soporte multiproveedor.
- **Llamadas HTTP puras**: demasiado bajo nivel y propensas a errores para este laboratorio.
- **Librería Instructor**: excelente salida estructurada, pero añade otra dependencia de terceros cuando LangChain ya tiene soporte maduro incorporado.

**Ventajas y desventajas (Trade-offs):**
- LangChain introduce cierta sobrecarga de abstracción adicional.
- LangGraph + LangChain es el ecosistema canónico diseñado por el mismo equipo de desarrollo para este tipo de workflows.

**Notas de producción:** Utilizar `ChatOpenAI` parametrizando la clave, el modelo (`model`) y la temperatura mediante variables de entorno configurables. Jamás dejar claves hardcodeadas.

---

## Decisión 9: Agentes Multi-Agente vs Nodos Deterministas

**Decisión:** Cuándo utilizar agentes de LLM autónomos frente a nodos deterministas puros en el Workflow 03.

**Opción elegida:** Diseño híbrido — LLM para análisis/generación, y código determinista para reglas y decisiones finales.

**Por qué:**
- Los LLMs son inherentemente probabilísticos y no deterministas. Las decisiones de negocio críticas (cumplimiento normativo, umbrales de riesgo) deben ser 100% deterministas.
- Utilizar un agente de LLM para evaluar reglas fijas de cumplimiento es más lento, costoso y propenso a fallar.
- El diseño híbrido es mucho más realista y defendible en un entorno de producción regulado.

**Regla empírica aplicada:**
- `compliance_agent` → función de política pura de Python (determinista).
- `risk_agent` → cálculo determinista + explicación semántica generada por LLM.
- `summary_agent` → LLM puro (generación de resúmenes de análisis, no toma decisiones).
- `supervisor_agent` → lógica de enrutamiento y control de transiciones (bordes condicionales en código, no enrutamiento agéntico por LLM).
- `document_agent` → LLM especializado en la extracción estructurada de entidades a partir de textos.

**Ventajas y desventajas (Trade-offs):**
- Requiere un mayor diseño inicial para definir los límites precisos de cada "agente".
- Es infinitamente más testeable, rápido y predecible que un sistema donde "todo es un agente autónomo de LLM".

**Notas de producción:** En entornos reales de producción, este patrón de diseño reduce drásticamente los costos de la API del LLM y mejora los tiempos de respuesta del servicio.

---

## Decisión 10: Modelado del Estado

**Decisión:** Cómo modelar el estado dinámico del workflow dentro de LangGraph.

**Opción elegida:** Pydantic `BaseModel` envuelto o referenciado dentro de un `TypedDict` estándar de Python, utilizando `Annotated` con `operator.add` para campos de tipo lista que sean de solo adición (append-only).

**Por qué:**
- El componente `StateGraph` de LangGraph soporta nativa y preferentemente `TypedDict` en Python.
- Pydantic proporciona capacidades de validación estructurada en tiempo de ejecución y serialización sencilla.
- El patrón `Annotated[list, operator.add]` permite la ejecución paralela segura de múltiples nodos del grafo sin perder datos intermedios.
- Es completamente serializable, ideal para la persistencia del checkpointer.

**Alternativas consideradas:**
- **Diccionarios estándar (dict)**: sin seguridad de tipos ni validación automática.
- **Dataclass**: carece de validación en tiempo de ejecución y serialización robusta incorporada.
- **Clase Pydantic BaseModel como raíz de estado única**: LangGraph recomienda el patrón de TypedDict para permitir la flexibilidad de reducers individuales por campo.

**Ventajas y desventajas (Trade-offs):**
- TypedDict puede resultar un poco menos ergonómico que un modelo puro de Pydantic para objetos profundamente anidados.
- La estrategia de fusión mediante `Annotated` requiere aprender las reglas de comportamiento de reducers en LangGraph.

**Notas de producción:** Este es el patrón canónico y recomendado por LangGraph. Utilizarlo de manera consistente en todo el desarrollo.

---

## Decisión 11: Infraestructura de Desarrollo Local

**Decisión:** Cómo orquestar todos los subsistemas del laboratorio localmente (FastAPI, Worker, PostgreSQL, Checkpointer).

**Opción elegida:** Docker Compose (configuración multi-contenedor).

**Por qué:**
- Resuelve permanentemente el problema de "funciona en mi máquina" estandarizando el entorno de ejecución de Python (3.12-slim) y todas las librerías del sistema.
- Automatiza completamente la ejecución de los tres componentes esenciales (api, worker, database) con un único comando unificado: `docker-compose up --build`.
- Aísla la red interna de contenedores para que la API y el Worker se comuniquen de forma segura y fiable con la base de datos PostgreSQL.
- Simplifica la gestión de dependencias del sistema y facilita la inyección de configuraciones a través del archivo de variables de entorno `.env`.

**Alternativas consideradas:**
- **Procesos locales gestionados manualmente**: abrir múltiples terminales (`uvicorn app.main:app` en una, `python -m app.workers.workflow_worker` en otra, y tener que instalar y levantar PostgreSQL localmente en el sistema operativo host). Propenso a discrepancias de versiones de software, derivación de configuraciones (drift) y fricción al instalar motores de base de datos.
- **Gestores de procesos locales (Honcho, PM2)**: gestionan múltiples procesos con un comando pero no aíslan las dependencias del runtime del sistema ni gestionan el motor de base de datos (siguen requiriendo instalar PostgreSQL localmente).

**Ventajas y desventajas (Trade-offs):**
- Reconstruir contenedores puede añadir una pequeña sobrecarga de tiempo al realizar cambios rápidos de configuración del entorno (mitigado mediante el montaje de volúmenes para recarga en caliente de código fuente en desarrollo).
- Requiere tener el motor de Docker instalado y ejecutándose en el sistema operativo anfitrión.

**Notas de producción:** Las imágenes construidas localmente se pueden subir directamente a Amazon ECR y desplegar exactamente igual en producción mediante ECS Fargate o pods de Kubernetes (EKS).
