# Revisión del pull request: `procesador_cuentas.py`

Buenas tardes. Separaste bien las responsabilidades: consultar, guardar y procesar están en funciones distintas, y eso hace que el código sea fácil de seguir. También pensaste en reintentos y en confirmar el mensaje manualmente, que son buenas decisiones.

Por ahora no podemos hacer el merge. Te separo lo que bloquea de lo que es sugerencia. El punto 1 es el más grave y el punto 2 es el más urgente: ese lo resolvemos hoy, aunque el resto tome más tiempo.

## Bloqueantes

**1. [Bloqueante, el más grave] `except Exception: pass` y `return r.json()`: perdemos cuentas sin darnos cuenta**

Basta con que la API devuelva un 500 con un JSON sin `id`. Como `r.json()` funciona, no se reintenta. `guardar` falla al buscar `resultado["id"]`, el `except: pass` lo oculta y `basic_ack` le dice a RabbitMQ que ya terminamos, así que el mensaje se borra. Pasa lo mismo si se agotan los 5 intentos, porque a `guardar` le llega un `None`. Y si el JSON de error sí trae `id`, lo guardamos como si fuera una cuenta válida.

Considero que este es el problema más grave porque ningún log dice que la cuenta se perdió. Un servicio que se cae lo notamos, este seguiría funcionando como si todo estuviera bien, y las cuentas perdidas se acumulan sin que nadie sepa que debe buscarlas.

Cómo arreglarlo:
- Revisa el código HTTP antes de leer la respuesta.
- Reintenta solo lo que puede resolverse solo: timeouts, errores de conexión, 429 y 5xx. Si solo agregas `raise_for_status()`, tu `except Exception` también captura el 404 y lo reintenta 5 veces sin necesidad.
- Quita el `except: pass`. Si no se pudo procesar, manda el mensaje a una cola de fallidos (DLQ), y haz el `basic_ack` solo cuando la cuenta quedó guardada o el mensaje quedó en esa cola.

**2. [Bloqueante, el más urgente] `API_KEY` y `RABBIT_URL`: credenciales dentro del código**

Como ya las subiste con el pull request, debemos considerarlas filtradas. Borrarlas no alcanza porque quedan en el historial de Git.

Cómo arreglarlo: lo primero es rotarlas hoy, si no sabes a quién pedírselo escríbeme y lo hacemos juntos. Después léelas de variables de entorno, agrega `.env` al `.gitignore` y deja un `.env.example` sin valores reales.

**3. [Bloqueante] `requests.get(...)`: no tiene timeout**

Si la API acepta la conexión pero no responde, no se lanza ninguna excepción, así que el `except` nunca se entera. El servicio se queda colgado y la cola sigue creciendo.

Cómo arreglarlo: agrega `timeout=(3, 5)`, 3 segundos para conectar y 5 para leer.

**4. [Bloqueante] `json.loads(body)` y `queue_declare(queue="cuentas")`: la cola se puede detener o perder**

- `json.loads` está por fuera del `try`. Un mensaje que no sea un JSON válido tumba el proceso y vuelve a la cola. Si algo reinicia el servicio, se cae otra vez con el mismo mensaje; si nada lo reinicia, queda detenido.
- La cola no es durable. Si RabbitMQ se reinicia, perdemos la cola y todo lo que estaba esperando.

Cómo arreglarlo: captura el error del JSON y manda ese mensaje directo a la DLQ, sin reintentar. Declara la cola con `durable=True` y acuerda con quien publica que los mensajes sean persistentes, porque eso se define de su lado. Ojo: si la cola ya existe, RabbitMQ no deja cambiarla, hay que vaciarla y volverla a crear.

**5. [Bloqueante] `f.write(json.dumps(resultado) + "\n")`: el mismo mensaje se guarda dos veces**

RabbitMQ puede entregar un mensaje más de una vez, por ejemplo si se cae la conexión antes del ack. Hoy eso deja la cuenta repetida en `resultados.json`.

Cómo arreglarlo: necesitamos un identificador por mensaje, y hoy solo leemos `numero_cuenta`. Acuérdalo con quien publica y guarda en una base de datos con una restricción UNIQUE sobre ese identificador.

**6. [Bloqueante] `log.debug(...)` y `log.info("fallo, reintentando: %s" % e)`: números de cuenta en los logs**

El primero imprime el mensaje completo. El segundo también expone la cuenta, porque el texto del error incluye la URL con el número, así que no alcanza con cambiar el nivel a `INFO`. Trabajamos con datos del sector salud y a los logs suele tener acceso más gente que a la base.

Cómo arreglarlo: usa `INFO` por defecto, registra el tipo de error en lugar del texto completo (`type(e).__name__`) y usa un identificador de correlación para seguir cada mensaje.

## Sugerencias

Estas no bloquean, las podemos ver después:

- **`cache={}`:** se llena pero nunca se lee, y crece mientras el proceso esté vivo. Yo lo quitaría.
- **`time.sleep(2)`:** una espera que vaya creciendo (1, 2, 4 segundos) le da más tiempo a la API para recuperarse.
- **`pika.BlockingConnection(...)`:** se conecta apenas se importa el archivo, y eso hace difícil probarlo. Muévelo a una función `main()`.

## Siguiente paso

Me comentaste que ya está probado, ¿me cuentas qué casos probaste? Me gustaría que agregaras al menos tres pruebas: una cuenta que se guarda bien, la API devolviendo un 500 y un mensaje que no es JSON.

Mientras rotamos las credenciales, empieza por el punto 1 y muéstrame cómo lo planteas antes de seguir con los demás. Si quieres lo vemos juntos 20 minutos. Son errores comunes y se corrigen, lo importante es que entiendas por qué pasa cada uno, sin importar si el código lo escribiste tú o un agente.