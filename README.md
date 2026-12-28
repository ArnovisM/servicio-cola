# servicio-cola

Consume mensajes de RabbitMQ, consulta un post en una API externa y guarda el resultado en SQLite.

```text
cola "posts" -> servicio -> API externa
                   |-> SQLite: éxito o no encontrado, y después ack
                   |-> cola "posts.dlq": lo que no se pudo procesar
```

Mensaje: `{"message_id": "abc-1", "post_id": 1}`, con el `correlation_id` en las propiedades AMQP.

**¿Te despertó una alerta?** Ve a [Qué hacer cuando falla](#qué-hacer-cuando-falla).

## Despliegue

Necesitas Docker con Compose. Los comandos se ejecutan en esta carpeta, con Bash (en Windows, Git Bash).

```bash
cp .env.example .env        # cambia RABBITMQ_PASSWORD antes de seguir
docker compose up -d --build --wait   # espera a que esté sano
curl -s http://127.0.0.1:8080/health/ready
```

Debe responder `{"bucle": true, "broker": true, "base": true}`. Si falta una credencial, compose no arranca y la nombra.

Para ver los cuatro casos (éxito, duplicado, inexistente y malformado):

```bash
docker compose exec -T servicio python -m scripts.publicar_demo
```

| Para | Comando |
|---|---|
| Detener sin perder mensajes | `docker compose stop servicio` |
| Volver a arrancar | `docker compose start servicio` |
| Aplicar cambios de `.env` o de código | `docker compose up -d --build` |

**No uses `docker compose down -v`:** borra la base y las colas.

## Variables

Se validan al arrancar. Todas están en `.env.example`.

| Variable | Por defecto | Para qué |
|---|---|---|
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | obligatorias | Acceso a RabbitMQ |
| `RABBITMQ_COLA` | `posts` | Cola principal; la de fallidos es `<cola>.dlq` |
| `RABBITMQ_HEARTBEAT` | `120` | Segundos; debe superar el presupuesto por mensaje |
| `API_URL` | jsonplaceholder | Servidor de la API, sin ruta: `https://servidor` |
| `API_REINTENTOS` | `3` | Reintentos después de la primera llamada |
| `API_ESPERA_BASE`, `API_ESPERA_TOPE` | `1`, `5` | Esperas de 1, 2 y 4 s más un azar; nunca sobre el tope |
| `API_TIMEOUT_CONEXION`, `API_TIMEOUT_LECTURA` | `3`, `5` | Segundos por llamada |
| `DB_TIMEOUT` | `5` | Segundos de espera si la base está bloqueada |
| `LOG_NIVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` o `ERROR` |

## Qué monitorear

| Qué | Cómo | Cuándo alertar (valores iniciales, ajústalos) |
|---|---|---|
| Servicio listo | `curl -s http://127.0.0.1:8080/health/ready` | 503 por más de 2 minutos |
| Bucle vivo | `curl -s http://127.0.0.1:8080/health/live` | 503 |
| Profundidad de las colas | `docker compose exec -T rabbitmq rabbitmqctl -q list_queues name messages consumers` | `posts` crece 10 minutos seguidos, o `posts.dlq` aumenta |
| Fallas técnicas | `docker compose logs --since 10m servicio \| grep -c falla_tecnica` | Más de 5 en 10 minutos |

- `live` falla si el bucle lleva 120 s sin avanzar. `ready` exige además RabbitMQ y SQLite.
- **La API externa no afecta ninguno de los dos.** Reiniciar este servicio no la arregla. Su caída se ve en las fallas técnicas y en la DLQ.
- Docker marca el contenedor como `unhealthy`, pero **no lo reinicia por eso**: solo reinicia si el proceso termina.

## Qué hacer cuando falla

Empieza siempre por aquí:

```bash
docker compose ps
curl -s http://127.0.0.1:8080/health/ready
docker compose exec -T rabbitmq rabbitmqctl -q list_queues name messages consumers
docker compose logs --no-log-prefix --tail 30 servicio
```

| Síntoma | Cómo confirmarlo | Qué hacer | Cuándo escalar |
|---|---|---|---|
| **Crece `posts`** | `consumers` en 0: el servicio no está conectado. En 1: procesa lento | Con 0, `docker compose up -d` y revisa los logs. Con 1, mira `duracion_ms` en `llamada_api`. Si `live` da 503, `docker compose restart servicio` | Sigue creciendo 15 minutos después |
| **Crece `posts.dlq`** | `docker compose logs --no-log-prefix servicio \| grep -E 'falla_tecnica\|mensaje_invalido\|error_no_previsto'` y lee `resultado` | `HTTP 5xx` o `Timeout`: fila "API caída". `HTTP 401` o `403`: fila "Credencial de la API". `mensaje_invalido`: avisa a quien publica; reprocesar no sirve | `error_no_previsto`: es un bug, escala con la traza |
| **API caída** | `docker compose exec -T servicio python -c "import os, requests; print(requests.get(os.getenv('API_URL', 'https://jsonplaceholder.typicode.com') + '/posts/1', timeout=5).status_code)"` | Los mensajes van a la DLQ (ver el límite de ese paso en [Limitaciones](#limitaciones)). Si va para largo, `docker compose stop servicio`: se acumulan en `posts`. Cuando vuelva, arranca y reprocesa la DLQ | Más de 1 hora, o si el proveedor no responde |
| **Credencial de la API** (401 o 403) | `HTTP 401` o `HTTP 403` en los logs | **Detén ya el servicio** con `docker compose stop servicio`: no se reintenta y la cola pasa muy rápido a la DLQ. La API actual es pública; si esto aparece, algo cambió en ella | De inmediato, al dueño de la API |
| **Credencial de RabbitMQ** | `ready` con `"broker": false` y `ACCESS_REFUSED` en los logs | Cambiar `.env` no cambia la clave que RabbitMQ ya guardó. Ejecuta `docker compose exec -T rabbitmq rabbitmqctl change_password USUARIO CLAVE` con los valores de `.env` y `docker compose up -d` | Si sigue `ACCESS_REFUSED` |
| **RabbitMQ caído** | `docker compose ps` no lo muestra `healthy`; `broker_desconectado` en los logs | `docker compose up -d rabbitmq`. El servicio reconecta solo, con esperas de hasta 30 s. No lo reinicies | No queda `healthy` en 5 minutos: `docker compose logs --tail 50 rabbitmq` |
| **Base bloqueada** | `"base": false` y `database is locked` en los logs | Cierra lo que tenga abierto `resultados.db`. Si no lo encuentras, `docker compose restart servicio`. El mensaje vuelve a la cola | Más de 15 minutos |
| **Disco lleno** | `database or disk is full` en los logs y `docker compose exec -T servicio df -h` (línea `/datos`) | Libera espacio en el equipo (`docker system df` muestra qué ocupa Docker). Se recupera solo. **No borres volúmenes** | No puedes liberar espacio sin borrar datos |
| **Se reinicia sin parar** | `arranque_fallido` en los logs | `resultado` nombra la variable o el problema de la base. Corrige `.env` y `docker compose up -d` | El mensaje no es de configuración |

### Seguir un mensaje

Todos los logs de un mensaje llevan su `correlation_id`, que también viaja a la API en `X-Correlation-ID` y se guarda con el resultado:

```bash
docker compose logs --no-log-prefix servicio | grep 'EL_CORRELATION_ID'
```

El último evento es `mensaje_terminado`. Su `decision` dice cómo acabó: `ACK`, `DLQ`, `REENCOLAR` (se detuvo el servicio) o `BASE_CAIDA` (volverá a intentarse).

Si el último es `broker_desconectado`, la conexión se cayó antes del ack: RabbitMQ entregará el mensaje otra vez y, si ya estaba guardado, saldrá `mensaje_duplicado`.

Si quien publica no lo envía, el servicio lo calcula a partir del contenido y es el mismo en cada reentrega.

Para ver los últimos resultados guardados:

```bash
docker compose exec -T servicio python -c "import sqlite3; print(*sqlite3.connect('/datos/resultados.db').execute('SELECT message_id, post_id, estado, correlation_id, creado_en FROM resultados ORDER BY id DESC LIMIT 10'), sep='\n')"
```

### Reprocesar la DLQ

Primero corrige la causa. Después:

```bash
docker compose exec -T servicio python -m scripts.reprocesar_dlq
```

Mueve una sola vez los mensajes que hay en ese momento. Los que ya estaban guardados se descartan como duplicados, y los malformados vuelven a la DLQ.

## Arquitectura

Es un solo proceso, dividido en módulos por responsabilidad, que atiende un mensaje a la vez. Solo `/health` se atiende en hilos aparte, que no tocan RabbitMQ ni SQLite.

```mermaid
flowchart TD
    Q[(cola posts)] --> C[consumidor]
    C --> P[procesador]
    P -->|"1) ¿ya existe?"| R[repositorio: SQLite]
    P -->|"2) consulta con reintentos"| A[cliente_api: API externa]
    P -->|"3) guarda y hace commit"| R
    P -->|decisión| D{consumidor aplica}
    D -->|guardado o duplicado| K[ack]
    D -->|inválido, falla técnica o error no previsto| X[(posts.dlq)]
    D -->|SIGTERM en una espera, o base caída| Q
```

Si la conexión con RabbitMQ se cae antes del ack, la decisión no llega a aplicarse: RabbitMQ vuelve a entregar el mensaje y, si ya estaba guardado, se descarta como duplicado.

| Módulo | Responsabilidad | Usa |
|---|---|---|
| `__main__` | Lee la configuración, crea los objetos y registra las señales | Todos, menos `modelos` |
| `consumidor` | Lo único del servicio que habla con RabbitMQ: conexión, colas, ack y nack | `procesador`, `repositorio`, `salud`, `config`, `registro`, `apagado` |
| `procesador` | Ordena los pasos y convierte cada resultado o error en una decisión | `repositorio`, `cliente_api`, `modelos`, `errores` |
| `cliente_api` | Llama a la API, reintenta y valida la respuesta | `config`, `modelos`, `errores`, `apagado` |
| `repositorio` | Guarda en SQLite sin duplicar | `modelos`, `errores` |
| `modelos` | Valida el mensaje y define los datos que circulan | `errores`, `registro` |
| `errores` | Define los errores y qué se reintenta | |
| `config`, `registro`, `salud`, `apagado` | Variables, logs, `/health` y aviso de parada | |

Las dependencias van en un solo sentido, sin ciclos: `consumidor` → `procesador` → `cliente_api` y `repositorio`. El consumidor también usa `repositorio`, solo para comprobar si la base está disponible.

- **Procesador separado del consumidor:** el procesador decide y el consumidor ejecuta esa decisión en RabbitMQ. Así las reglas se prueban sin broker, y cambiar `pika` no las toca.
- **Persistencia separada del cliente HTTP:** fallan de forma distinta. Si falla la API, el mensaje va a la DLQ después de los reintentos que correspondan; si falla la base, vuelve a la cola.

No es arquitectura hexagonal ni Clean Architecture: el procesador usa directamente las clases `Repositorio` y `ClienteApi`, sin interfaces, y `errores` conoce `requests`. Con una sola base y una sola API, esas capas no aportarían nada todavía.

## Pruebas y calidad

Con Python 3.12, sin Docker:
```bash
python -m venv .venv
source .venv/bin/activate      # en Git Bash: source .venv/Scripts/activate
pip install -r requirements-dev.txt
pre-commit install             # una vez por clon: revisa cada commit
```

Antes de abrir un pull request, los dos deben pasar:

```bash
pre-commit run --all-files     # Ruff: errores, imports, nombres y formato
pytest
```

La primera ejecución de `pre-commit` descarga Ruff; las siguientes no necesitan red. Si un commit se detiene, `ruff check --fix .` corrige lo automático y el formateador ya dejó sus cambios: revísalos, agrégalos con `git add` y repite el commit.

Las reglas y su única excepción están en `ruff.toml`. La versión de Ruff aparece ahí, en `requirements-dev.txt` y en `.pre-commit-config.yaml`: cámbiala en los tres.
## Decisiones

- **Ack después del commit, y `UNIQUE` sobre `message_id`.** Si el proceso muere entre ambos, RabbitMQ reentrega el mensaje y la base descarta el duplicado.
- **`message_id` identifica el mensaje, no el post.** Quien publica debe conservarlo cuando reenvía. Un 404 también queda guardado: para volver a consultar ese post hace falta un `message_id` nuevo.
- **SQLite:** hay una sola instancia y un mensaje a la vez. Para varias máquinas habría que migrar a PostgreSQL.
- **Qué se reintenta** se decide solo en `servicio/errores.py`: timeouts, errores de conexión, 429 y 5xx.
- **API caída por horas:** los mensajes van a la DLQ. Es más simple de operar que pausar el consumo, a cambio de reprocesar a mano.
- **Base caída:** el mensaje vuelve a la cola, porque la falla es nuestra y afectaría a todos.

## Limitaciones

- **Los tiempos son presupuestos, no garantías.** Un mensaje tiene un presupuesto estimado de 79 s, por debajo del heartbeat de 120 s. El timeout de lectura limita el silencio entre datos, no la duración total: una respuesta que gotea puede superarlo. Si RabbitMQ corta la conexión, o Docker mata el proceso a los 30 s del `stop`, el mensaje se reentrega y no se duplica la fila.
- **El paso a la DLQ no está garantizado.** Con colas clásicas, RabbitMQ quita el mensaje de `posts` sin confirmar que `posts.dlq` lo recibió. Si esa cola no está disponible, o RabbitMQ se cae en ese instante, el mensaje se puede perder. Ambas colas son durables, pero viven en un solo nodo. Para saber qué se envió a la DLQ, busca `"decision": "DLQ"` en los logs: trae el `message_id`, salvo que el mensaje fuera ilegible. Como no quedó guardado en la base, quien publica puede reenviarlo con el mismo `message_id`.
- **Con la cola vacía, `ready` detecta la base bloqueada, pero no el disco lleno.** Ese caso aparece con el primer mensaje.
- **`ready` puede tardar hasta 120 s** en notar un bucle trabado, y no nota la caída de RabbitMQ mientras procesa un mensaje.
- **Mientras la base no acepta escrituras, la API se vuelve a llamar** en cada intento, aproximadamente cada 5 a 10 s.
- **`Retry-After` en formato de fecha se ignora** y se usa la espera normal.

## Pendientes

- **Ejecutar las pruebas y Ruff en CI:** hoy dependen de cada persona, porque un hook se puede saltar con `--no-verify`.
- **Pausar el consumo si la API cae:** útil con volúmenes altos; se dejó fuera por simplicidad.
- **Garantizar el paso a la DLQ:** pide colas quorum con `at-least-once`; se dejó fuera por simplicidad.
- **Reemplazar `BlockingConnection`:** pika 1.5 la marca como obsoleta y la quitará en la 2.0. La versión está fijada; el reemplazo usa otro hilo y complica el código.
- **Métricas y alertas automáticas:** hoy se revisan con los comandos de este documento.
- **Rotación de los logs de Docker:** depende del equipo donde se despliegue. Sin ella, los logs pueden llenar el disco.
