# Estándar de Logging y Protección de PII — Ato3000

## Principio General
Todo log que sale de la aplicación debe ser:
1. **JSON estructurado** (nunca texto plano en producción).
2. **Libre de PII** (procesado por el filtro automático + revisión manual al escribir código).
3. **Útil para debugging** (contener IDs de correlación, `run_id`, `job_id`, no datos del usuario).

---

## Reglas Obligatorias de Código

### ❌ LO QUE NUNCA DEBES HACER
- **Logs con variables interpoladas en el mensaje**: `logger.info(f"User {email} logged in")`. Esto expone PII y destruye la indexación en CloudWatch (cada log es un string único).
- **Exponer el error crudo**: `return {"error": str(e)}`. Las excepciones crudas (`str(e)`) pueden contener parámetros SQL, URLs de AWS S3 con tokens, o payloads completos.
- **Tracebacks a consola**: `traceback.print_exc()`. Esto sale por stderr sin formato JSON. CloudWatch lo dividirá en múltiples eventos incomprensibles.
- **Errores crudos a la base de datos**: `metadata={"error": str(e)}` en `audit_logger.log_event`.
- **Errores internos devueltos al cliente**: `HTTPException(detail=str(e))`.

### ✅ LO QUE SIEMPRE DEBES HACER
- **Logs con keyword arguments (estructurados)**: `logger.info("user_login", user_id=user_id)`.
- **Usar el sanitizador en catch blocks**: `return {"error": sanitize_error_message(e)}`.
- **Loggear excepciones completas internamente**: `logger.exception("node_failed", node=name)`. `structlog` se encarga de serializar el stack trace como JSON y aplicarle el filtro PII.
- **Errores genéricos al cliente**: `HTTPException(status_code=500, detail="Internal server error")`.
- **Metadata segura**: `metadata=safe_error_metadata(e)`.

---

## Filtro Automático de PII

Hemos implementado `pii_masking_processor` en `app/infrastructure/log_filters.py` como **última línea de defensa**.

### Campos que JAMÁS deben enviarse en logs intencionalmente (y serán enmascarados si se filtran por accidente):

#### Identidad
- `email`, `phone`, `mobile`, `name`, `first_name`, `last_name`, `full_name`, `date_of_birth`, `dob`, `ssn`, `national_id`, `dni`, `passport_number`, `tax_id`, `rfc`

#### Financiero
- `card_number`, `credit_card`, `debit_card`, `account_number`, `iban`, `routing_number`, `swift_code`, `cvv`, `pin`, `clabe`, `balance`, `salary`, `income`

#### Seguridad
- `password`, `secret`, `token`, `api_key`, `access_token`, `refresh_token`, `authorization`, `session_id`, `cookie`

#### Dirección
- `address`, `street`, `zip_code`, `postal_code`

### ¿Cómo funciona el filtro?
1. Se ejecuta antes de convertir el log a JSON.
2. Recorre recursivamente todas las claves del diccionario de log (`event_dict`).
3. Si la clave coincide con la lista anterior, reemplaza el valor por `"***MASKED***"`.
4. Si el valor es un string (independientemente de la clave), aplica regex para detectar emails, tarjetas de crédito e IBANs, y los enmascara.

---

## Ejemplo: Manejo de Errores Seguro en Workflows

En todos los nodos (ej. `make_classify_intent_node`), el bloque `except` debe lucir exactamente así:

```python
from app.infrastructure.log_sanitizer import sanitize_error_message
import structlog

logger = structlog.get_logger("workflow_nodes")

def make_my_node(...):
    async def my_node(state):
        try:
            # ... logica del nodo ...
            pass
        except Exception as e:
            # 1. Log interno estructurado y completo (con stacktrace)
            logger.exception("node_failed", node="my_node")
            
            # 2. Estado de error limpio (sin str(e)) devuelto al state
            return {"errors": [{"node": "my_node", "error": sanitize_error_message(e)}]}
            
    return my_node
```
