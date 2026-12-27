"""Configuración leída del entorno y validada al arrancar."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import requests

# requests aplica el timeout de conexión a cada IP; la API publica dos IPv4.
IPS_API = 2
# Esperas posibles por bloqueo de SQLite: consulta previa, INSERT, COMMIT y la
# comprobación de salud que sigue al ack.
ESPERAS_DB = 4


class ErrorConfiguracion(Exception):
    """Falta una variable o su valor no sirve."""


def _texto(entorno: Mapping[str, str], nombre: str, defecto: str = "") -> str:
    """Sin valor por defecto, la variable es obligatoria. Vacía nunca sirve."""
    valor = entorno.get(nombre, defecto)
    if not valor:
        raise ErrorConfiguracion(f"Falta la variable {nombre} o está vacía")
    return valor


def _servidor(entorno: Mapping[str, str], nombre: str, defecto: str) -> str:
    """Solo https://servidor. Una ruta de más daría 404 falsos, que se guardarían."""
    url = _texto(entorno, nombre, defecto).rstrip("/")
    try:
        partes = urlsplit(url)
        requests.Request("GET", url).prepare()  # el mismo criterio que usará el cliente
        sobra = partes.path or partes.query or partes.fragment
        valida = partes.scheme in ("http", "https") and partes.hostname and not sobra
    except ValueError:  # InvalidURL de requests también es un ValueError
        valida = False
    if not valida:
        raise ErrorConfiguracion(f"{nombre} debe ser como https://servidor, sin ruta: {url!r}")
    return url


def _numero(entorno: Mapping[str, str], nombre: str, defecto: float, tipo: type = float):
    texto = entorno.get(nombre, str(defecto))
    try:
        valor = tipo(texto)
    except ValueError:
        raise ErrorConfiguracion(f"{nombre} debe ser un número: {texto!r}") from None
    if not valor > 0:  # escrito así también rechaza "nan"
        raise ErrorConfiguracion(f"{nombre} debe ser mayor que 0: {texto!r}")
    return valor


@dataclass(frozen=True)
class Config:
    rabbitmq_user: str
    rabbitmq_password: str = field(repr=False)
    rabbitmq_host: str
    rabbitmq_port: int
    rabbitmq_cola: str
    rabbitmq_heartbeat: int
    api_url: str
    api_reintentos: int
    api_espera_base: float
    api_espera_tope: float
    api_timeout_conexion: float
    api_timeout_lectura: float
    db_ruta: str
    db_timeout: float
    salud_puerto: int
    log_nivel: str

    @classmethod
    def desde_entorno(cls, entorno: Mapping[str, str]) -> "Config":
        config = cls(
            rabbitmq_user=_texto(entorno, "RABBITMQ_USER"),
            rabbitmq_password=_texto(entorno, "RABBITMQ_PASSWORD"),
            rabbitmq_host=_texto(entorno, "RABBITMQ_HOST", "localhost"),
            rabbitmq_port=_numero(entorno, "RABBITMQ_PORT", 5672, int),
            rabbitmq_cola=_texto(entorno, "RABBITMQ_COLA", "posts"),
            rabbitmq_heartbeat=_numero(entorno, "RABBITMQ_HEARTBEAT", 120, int),
            api_url=_servidor(entorno, "API_URL", "https://jsonplaceholder.typicode.com"),
            api_reintentos=_numero(entorno, "API_REINTENTOS", 3, int),
            api_espera_base=_numero(entorno, "API_ESPERA_BASE", 1),
            api_espera_tope=_numero(entorno, "API_ESPERA_TOPE", 5),
            api_timeout_conexion=_numero(entorno, "API_TIMEOUT_CONEXION", 3),
            api_timeout_lectura=_numero(entorno, "API_TIMEOUT_LECTURA", 5),
            db_ruta=_texto(entorno, "DB_RUTA", "resultados.db"),
            db_timeout=_numero(entorno, "DB_TIMEOUT", 5),
            salud_puerto=_numero(entorno, "SALUD_PUERTO", 8080, int),
            log_nivel=entorno.get("LOG_NIVEL", "INFO"),
        )
        if config.log_nivel not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            raise ErrorConfiguracion(f"LOG_NIVEL no es válido: {config.log_nivel!r}")
        if config.presupuesto_por_mensaje() >= config.rabbitmq_heartbeat:
            raise ErrorConfiguracion(
                f"RABBITMQ_HEARTBEAT ({config.rabbitmq_heartbeat} s) debe superar el "
                f"presupuesto por mensaje ({config.presupuesto_por_mensaje():g} s)"
            )
        return config

    def presupuesto_por_mensaje(self) -> float:
        """Segundos estimados entre dos vueltas del bucle, con un mensaje de por medio.

        pika no atiende heartbeats mientras tanto y /health/live no ve avance.

        Es un presupuesto, no un límite garantizado: el timeout de lectura cuenta el
        silencio entre datos, no la duración total. Una respuesta que gotea puede
        superarlo. Si se pierde la conexión, el mensaje se reentrega y UNIQUE evita
        la segunda fila.
        """
        llamada = IPS_API * self.api_timeout_conexion + self.api_timeout_lectura
        llamadas = (self.api_reintentos + 1) * llamada
        esperas = self.api_reintentos * self.api_espera_tope
        return llamadas + esperas + ESPERAS_DB * self.db_timeout
