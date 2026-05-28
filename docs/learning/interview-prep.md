# Preparación de Entrevistas (Interview Prep)

Este documento es una lista de autoevaluación que contiene preguntas comunes en entrevistas técnicas para roles de ingeniería de backend e IA, enfocadas en arquitecturas agénticas y orquestación con LangGraph y AWS. Cada pregunta incluye una respuesta modelo detallada basada en las decisiones de diseño implementadas en Ato3000.

---

## 1. LangGraph Internals

### P1: "¿Qué es un StateGraph y cómo se fusiona (merge) el estado entre nodos?"
**Respuesta:**
Un `StateGraph` es el componente principal de LangGraph que modela un workflow como un grafo dirigido donde los nodos son funciones de cómputo y las aristas definen el flujo de ejecución. El estado es un objeto central (típicamente un `TypedDict` o un modelo Pydantic) que se pasa de nodo a nodo.

La "fusión" o *merge* del estado no ocurre reemplazando el objeto completo en cada paso. Por defecto, LangGraph requiere que los nodos devuelvan solo un diccionario con las *actualizaciones* que desean aplicar. Si un campo en el `TypedDict` es un valor escalar estándar (ej. un string), la actualización reemplaza el valor anterior. Sin embargo, si un campo está decorado con `Annotated[list, operator.add]` (el patrón de "reducer"), LangGraph, bajo el capó, no sobreescribe la lista anterior, sino que concatena (append) los nuevos elementos a la lista existente. Esto es crucial en flujos paralelos o concurrentes para evitar la pérdida de datos y condiciones de carrera en el estado interno del workflow.

### P2: "¿Cómo funciona el checkpointing en LangGraph a nivel interno?"
**Respuesta:**
El checkpointing en LangGraph guarda una instantánea del estado completo del workflow en un medio persistente después de la ejecución de cada "super-step" (cada vez que un grupo de nodos termina antes de enrutar al siguiente conjunto). Esto se logra mediante clases que heredan de `BaseCheckpointSaver`, como `PostgresSaver`.

Internamente, el checkpointer utiliza dos claves primarias compuestas: un `thread_id` (que identifica una ejecución completa y única del workflow, como un run_id) y un `checkpoint_id` (que identifica un punto temporal específico dentro de ese hilo). Cada vez que LangGraph avanza un paso, escribe un nuevo registro en la base de datos que contiene una versión serializada (normalmente en JSON o binario) del estado actualizado y un puntero al paso anterior. Cuando se reanuda un flujo, LangGraph consulta la base de datos por el último `checkpoint_id` asociado a un `thread_id` dado, deserializa el estado, rehidrata su `StateGraph` interno y retoma la ejecución exactamente donde se detuvo.

### P3: "¿Cómo implementas la intervención humana (Human-in-the-loop, HITL) en LangGraph?"
**Respuesta:**
Implemento HITL utilizando el soporte nativo de LangGraph de "puntos de interrupción" o breakpoints. Durante el paso de compilación del grafo (`workflow.compile()`), se le pasa un checkpointer (ej. `PostgresSaver`) y se utilizan los argumentos `interrupt_before=["nombre_del_nodo"]` o `interrupt_after=["nombre_del_nodo"]`.

Cuando la ejecución alcanza un nodo configurado con `interrupt_before`, LangGraph serializa el estado actual, lo guarda en el checkpointer y **detiene la ejecución** levantando una excepción controlada (o retornando un estado de pausa, dependiendo de la API utilizada). El proceso Python del worker puede terminar sin perder información. Para reanudar, un agente externo (como un cliente a través de una API HTTP) debe enviar el mismo `thread_id` al sistema, junto con una actualización de estado opcional (por ejemplo, `{"is_approved": True}`), y llamar de nuevo al método de ejecución (`stream` o `invoke`) sobre el mismo grafo compilado. LangGraph cargará el estado desde la base de datos, aplicará la actualización manual proporcionada por el humano y continuará ejecutando el nodo previamente interrumpido.

### P4: "¿Cuál es la diferencia entre `interrupt_before` y `interrupt_after`?"
**Respuesta:**
Ambos mecanismos pausan el flujo de LangGraph, pero difieren en el momento exacto y en la intención de la pausa:
*   `interrupt_before=["node_X"]`: Pausa la ejecución **antes** de que comience `node_X`. Es ideal para escenarios de **autorización o validación**, donde un humano necesita revisar el estado acumulado (ej. revisar un análisis de fraude) e inyectar una decisión (ej. aprobar o rechazar) antes de que el `node_X` actúe sobre esa decisión.
*   `interrupt_after=["node_Y"]`: Pausa la ejecución **inmediatamente después** de que `node_Y` haya completado su trabajo, pero antes de que se evalúen las aristas condicionales de salida. Es útil para escenarios de **modificación o corrección**, donde un nodo genera un borrador (ej. un LLM escribe un correo electrónico) y el humano debe tener la oportunidad de editar ese borrador final antes de que el workflow proceda a enviarlo en el siguiente paso.

---

## 2. Arquitectura

### P5: "¿Por qué separaste los workflows de la lógica de dominio?"
**Respuesta:**
Para mantener una Arquitectura Hexagonal limpia e invertir las dependencias. Los workflows de LangGraph (la capa de orquestación) dictan el "cuándo" y el "qué" sucede en un proceso distribuido y asíncrono, pero no deberían contener reglas de negocio puras (el "cómo").

Al separar la lógica de dominio en módulos de Python puros, logro dos cosas principales:
1.  **Testabilidad:** Puedo escribir pruebas unitarias extremadamente rápidas para las reglas de negocio críticas sin tener que arrancar un grafo de LangGraph complejo o lidiar con estados parciales.
2.  **Mantenibilidad:** Si decido cambiar el framework de orquestación en el futuro (ej. migrar de LangGraph a AWS Step Functions), mis entidades de dominio, políticas de riesgo y calculadoras no cambian en lo absoluto, ya que son ajenas a LangGraph.

### P6: "¿Por qué no se le permite al LLM realizar llamadas directas a la base de datos?"
**Respuesta:**
Por razones críticas de seguridad (prevención de inyecciones maliciosas), determinismo y separación de responsabilidades. Un LLM es una máquina probabilística; su salida no está garantizada y puede alucinar consultas SQL destructivas o ineficientes.

El patrón correcto es que el LLM proponga parámetros estructurados (mediante llamadas a funciones o *structured outputs* de LangChain), y luego, un nodo determinista escrito en código puro valide esa estructura y utilice un adaptador de base de datos confiable (un repositorio) para ejecutar la consulta parametrizada. Esto asegura que la infraestructura esté siempre controlada por código escrito y revisado por humanos, protegiendo los datos subyacentes.

### P7: "¿Qué es el patrón de Puertos y Adaptadores y por qué es útil aquí?"
**Respuesta:**
Es la base de la Arquitectura Hexagonal. Un "Puerto" es una interfaz abstracta (típicamente un `Protocol` o `ABC` en Python) que define lo que la aplicación necesita hacer (ej. `IdentityVerificationService.verify()`), pero sin especificar cómo hacerlo. Un "Adaptador" es la implementación concreta de esa interfaz (ej. una clase que usa `boto3` para llamar a AWS o un mock local).

Es vital en workflows agénticos porque permite inyectar dependencias (Dependency Injection) en los nodos de LangGraph. El grafo no necesita saber si está hablando con un entorno de pruebas o de producción; simplemente llama al puerto. Esto nos permitió, por ejemplo, desarrollar y probar exhaustivamente el workflow de evaluación de riesgo localmente utilizando un `FakeLambdaRiskScoringService`, garantizando que en producción solo necesitamos intercambiar ese adaptador por el real sin tocar una sola línea de código del workflow.

### P8: "¿Cómo reemplazarías la Lambda falsa (Fake Lambda) por una real en producción?"
**Respuesta:**
Gracias a la arquitectura de Puertos y Adaptadores, el reemplazo es trivial:
1. Escribiría una nueva clase adaptadora (ej. `BotoLambdaRiskScoringService`) que implemente exactamente la misma interfaz (puerto) `RiskScoringService`.
2. Dentro de la implementación de ese adaptador, instanciaría un cliente `boto3.client('lambda')` y llamaría al método `invoke()`, pasando el payload correspondiente de manera síncrona.
3. A nivel de la inyección de dependencias en el inicializador de la aplicación (o en el inyector de dependencias si se usa un framework como FastAPI dependency overrides), simplemente cambiaría la configuración para que el contenedor inyecte la instancia de `BotoLambdaRiskScoringService` en lugar de la falsa, inyectando variables de entorno para el nombre del ARN de la Lambda en AWS. Ningún nodo de LangGraph necesitaría modificaciones.

---

## 3. Asincronismo y Escalabilidad

### P9: "¿Por qué contenedorizaste todo el entorno de desarrollo con Docker Compose?"
**Respuesta:**
Para garantizar una paridad absoluta entre los entornos de desarrollo, pruebas y (eventualmente) producción, erradicando el problema de "funciona en mi máquina". Los workflows agénticos dependen profundamente de bases de datos específicas (PostgreSQL para checkpointers y colas) y dependencias del sistema. Docker Compose orquesta la base de datos, la API y el worker en una red aislada con versiones exactas de Python y librerías, permitiendo a cualquier desarrollador arrancar el monorepo entero, con sus servicios de respaldo interactuando correctamente, con un solo comando (`docker-compose up`).

### P10: "¿Por qué utilizaste una cola respaldada por una base de datos (DB-backed queue) en lugar de Redis, y cómo prepara esto para producción?"
**Respuesta:**
En el laboratorio, una tabla en PostgreSQL (`workflow_jobs`) combinada con `SELECT FOR UPDATE SKIP LOCKED` simula perfectamente el comportamiento de una cola tolerante a fallos sin introducir una dependencia externa masiva como Redis o RabbitMQ, lo que simplifica el desarrollo local.

Esto prepara al equipo para la producción porque nos obliga a implementar los mismos patrones de consumo y orquestación necesarios para colas reales: bucles de sondeo (polling), manejo de tiempos de visibilidad (locks temporales equivalentes al visibility timeout de AWS SQS), idempotencia, manejo de reintentos e identificación de mensajes muertos (dead letters).

### P11: "¿Cómo escalarías esto para manejar 1000 ejecuciones concurrentes de workflows?"
**Respuesta:**
La arquitectura ya está diseñada para escalar horizontalmente:
1. Reemplazaría la cola en PostgreSQL por **AWS SQS**, que puede absorber un volumen prácticamente ilimitado de encolamientos concurrentes de forma inmediata.
2. Desplegaría la imagen Docker del Worker en **Amazon ECS Fargate** configurado con Auto Scaling basado en la profundidad de la cola (CloudWatch metric). Al escalar los contenedores Fargate, más workers consumirían mensajes de SQS simultáneamente.
3. Escalaría la base de datos moviéndola a **Amazon RDS PostgreSQL** (o Aurora) para asegurar que el checkpointer `PostgresSaver` pueda manejar un alto volumen de lecturas y escrituras transaccionales sin bloquearse.

### P12: "¿Cómo gestiona PostgresSaver las verificaciones de estado concurrentes y bloqueos en escenarios de workers contenedorizados?"
**Respuesta:**
`PostgresSaver` está diseñado para la concurrencia delegando las garantías ACID al motor transaccional subyacente de PostgreSQL. Cuando varios workers intentan reanudar el mismo hilo o actualizar estados, `PostgresSaver` utiliza bloqueos a nivel de fila y transacciones SQL implícitas (usualmente con cláusulas de tipo `INSERT ... ON CONFLICT DO UPDATE` y cláusulas de concurrencia optimistas) para garantizar que los checkpoints no se sobrescriban corruptamente. Si dos workers intentan procesar el mismo evento (lo cual debería prevenirse idealmente en la capa de la cola SQS con el Visibility Timeout), las propiedades transaccionales de PostgreSQL aseguran que uno tenga éxito y el otro falle o se rechace adecuadamente.

---

## 4. Testing

### P13: "¿Cómo pruebas nodos dependientes del LLM sin llamar a la API de OpenAI?"
**Respuesta:**
Utilizo inyección de dependencias para los adaptadores de LLM (el puerto `LLMGateway` u objetos análogos basados en abstracciones de LangChain). En las pruebas unitarias e integración, en lugar de inyectar `ChatOpenAI`, inyecto un mock determinista o un "Fake LLM" (ej. `FakeListLLM` de LangChain o una implementación propia que respete el puerto). Esto me permite forzar escenarios específicos (respuestas malformadas, evaluaciones positivas y negativas precisas) de forma instantánea, sin incurrir en costos de API y sin preocuparme por la no-determinación inherente o la latencia de red de los modelos reales.

### P14: "¿Cómo gestionas el aislamiento de transacciones en tests asíncronos en pytest?"
**Respuesta:**
El testing asíncrono sobre bases de datos requiere una configuración muy precisa para asegurar que las pruebas no dejen estados residuales en la BD que contaminen otras pruebas. Esto se logra creando un *fixture* de `pytest` que inicializa el engine de SQLAlchemy asíncrono (`create_async_engine`), establece una conexión de nivel raíz y arranca una transacción (`conn.begin()`).

Luego, para inyectar la sesión en el código probado sin romper transacciones (especialmente crucial al combinar código asíncrono en FastAPI y workers concurrentes que LangGraph suele usar bajo el capó), amarramos esa sesión abierta al ciclo de vida del test, y forzamos un _rollback_ global incondicional (`await trans.rollback()`) en el bloque `finally` de cierre del *fixture*, asegurando una pizarra en blanco perfecta para el próximo test.

### P15: "¿Cómo pruebas el flujo de pausa/reanudación (HITL)?"
**Respuesta:**
Mediante pruebas de integración End-to-End simuladas. Ejecuto el grafo compilado usando el método `invoke()` (o equivalente asíncrono) pasando el estado inicial y un `thread_id` específico vinculado a un checkpointer en memoria (o PostgreSQL de pruebas).
La ejecución se detendrá prematuramente debido al `interrupt_before`. En el test, afirmo (assert) que el resultado de esta primera invocación se detuvo donde se esperaba y verifico que en el checkpointer exista el estado parcial. A continuación, inyecto programáticamente el payload "humano" (ej. el dict de aprobación) dentro del estado de reanudación usando el mismo `thread_id`, y vuelvo a llamar a `invoke()`. El test pasa si el grafo reanuda, procesa la entrada simulada y llega al nodo final `END` de forma exitosa.

---

## 5. Mapeo a AWS (AWS Mapping)

### P16: "¿Cómo se mapea tu cola a SQS?"
**Respuesta:**
Nuestra tabla `workflow_jobs` mapea conceptualmente 1:1 a una cola SQS estándar.
- **Encolar (Insert):** Mapea a la API `sqs:SendMessage`.
- **Sondeo con bloqueo de fila (`SELECT FOR UPDATE SKIP LOCKED`):** SQS lo maneja nativamente devolviendo mensajes mediante `sqs:ReceiveMessage` y aplicando automáticamente un temporizador llamado **Visibility Timeout**. Durante ese tiempo, el mensaje es invisible para otros workers.
- **Aceptar Trabajo / Borrar (DELETE):** Mapea a la llamada `sqs:DeleteMessage`, indicando a SQS que el trabajo fue completado con éxito para que no reaparezca nunca.

### P17: "¿Cómo se mapea tu Worker a AWS Lambda o ECS?"
**Respuesta:**
Si mapeamos a ECS Fargate, el proceso `WorkflowWorker` actual (un contenedor Docker con un bucle `while True` que sondea trabajos) simplemente se despliega en una Tarea Fargate sin modificar significativamente su bucle infinito, exceptuando que cambiaría sus llamadas SQL de base de datos por llamadas a la API de SQS para obtener mensajes.
Si mapeamos a AWS Lambda, eliminaríamos el bucle infinito del código por completo. AWS proporciona un "mapeador de fuentes de eventos" (Event Source Mapping) que automáticamente consume de SQS y gatilla la función Lambda por cada lote de mensajes. La función de Lambda simplemente contendría la lógica que actualmente habita *dentro* de nuestro bucle de procesamiento de tareas individuales.

### P18: "¿Qué cambiaría en el checkpointer para producción (ej. RDS o DynamoDB)?"
**Respuesta:**
Desde la perspectiva del código de la capa de orquestación, LangGraph ofrece abstracciones consistentes.
*   **RDS PostgreSQL:** Si se elige RDS, la clase utilizada (como `PostgresSaver` asíncrono o la implementación de conexión en pool `psycopg` subyacente de LangGraph) seguiría siendo en su mayoría la misma, solo cambiaría la cadena de conexión (`CHECKPOINT_DB_URL`). La infraestructura subyacente ganaría la replicación multi-AZ y escalabilidad gestionada de Amazon RDS.
*   **DynamoDB:** Requeriría sustituir la clase `PostgresSaver` por un checkpointer compatible con DynamoDB (o escribir uno propio adaptando `BaseCheckpointSaver` de LangGraph). Al pasar a un entorno puramente NoSQL de clave-valor, habría que asegurar que la partición sea correcta (`thread_id` como Clave de Partición, `checkpoint_id` como Clave de Ordenación) para evitar cuellos de botella (Hot Partitions).

---

## Documentación Relacionada
* [Notas de Producción (production-notes.md)](production-notes.md)
* [Diseño de Workflows (workflow-design.md)](workflow-design.md)
