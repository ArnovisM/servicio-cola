"""Único módulo del servicio que habla con RabbitMQ."""

import logging
import time
import uuid
from collections.abc import Callable

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPError

from servicio import registro
from servicio.apagado import Apagado
from servicio.config import Config
from servicio.procesador import Decision, Procesador
from servicio.repositorio import Repositorio
from servicio.salud import EstadoSalud

log = logging.getLogger(__name__)

SEGUNDOS_POR_CICLO = 1
ESPERA_BASE_CAIDA = 5
ESPERA_RECONEXION_MIN = 1
ESPERA_RECONEXION_MAX = 30


def conectar(config: Config) -> pika.BlockingConnection:
    return pika.BlockingConnection(
        pika.ConnectionParameters(
            host=config.rabbitmq_host,
            port=config.rabbitmq_port,
            credentials=pika.PlainCredentials(config.rabbitmq_user, config.rabbitmq_password),
            heartbeat=config.rabbitmq_heartbeat,
        )
    )


def declarar_colas(canal: BlockingChannel, cola: str) -> None:
    """Un nack con requeue=False pasa por el exchange <cola>.dlx y termina en <cola>.dlq."""
    dlx, dlq = f"{cola}.dlx", f"{cola}.dlq"
    canal.exchange_declare(dlx, exchange_type="direct", durable=True)
    canal.queue_declare(dlq, durable=True, arguments={"x-queue-type": "classic"})
    canal.queue_bind(dlq, dlx, routing_key=dlq)
    canal.queue_declare(
        cola,
        durable=True,
        arguments={
            "x-queue-type": "classic",
            "x-dead-letter-exchange": dlx,
            "x-dead-letter-routing-key": dlq,
        },
    )


class Consumidor:
    def __init__(
        self,
        config: Config,
        procesador: Procesador,
        repositorio: Repositorio,
        salud: EstadoSalud,
        detener: Apagado,
        conectar: Callable[[Config], pika.BlockingConnection] = conectar,
    ) -> None:
        self._config = config
        self._procesador = procesador
        self._repositorio = repositorio
        self._salud = salud
        self._detener = detener
        self._conectar = conectar
        self._espera = ESPERA_RECONEXION_MIN

    def ejecutar(self) -> None:
        """Consume hasta recibir SIGTERM y reconecta si se cae el broker."""
        while not self._detener.is_set():
            self._salud.latir()
            try:
                self._usar_una_conexion()
            except (AMQPError, OSError) as error:  # OSError: por ejemplo, falla el DNS
                log.warning("broker_desconectado", extra={"resultado": repr(error)})
                registro.limpiar()  # el log anterior lleva los datos del mensaje en curso
            if not self._detener.is_set():
                self._detener.wait(self._espera)
                self._espera = min(self._espera * 2, ESPERA_RECONEXION_MAX)

    def _usar_una_conexion(self) -> None:
        conexion = self._conectar(self._config)
        try:
            canal = conexion.channel()
            declarar_colas(canal, self._config.rabbitmq_cola)
            canal.basic_qos(prefetch_count=1)
            self._salud.broker = True
            self._espera = ESPERA_RECONEXION_MIN
            log.info("broker_conectado")
            self._consumir(canal)
        finally:
            self._salud.broker = False
            # Al cerrar, RabbitMQ devuelve a la cola lo que no tenga ack.
            if conexion.is_open:
                conexion.close()

    def _consumir(self, canal: BlockingChannel) -> None:
        entregas = canal.consume(self._config.rabbitmq_cola, inactivity_timeout=SEGUNDOS_POR_CICLO)
        for metodo, propiedades, cuerpo in entregas:
            self._salud.latir()
            if self._detener.is_set():
                return
            if metodo is None:  # pasó un ciclo sin mensajes
                self._salud.base = self._repositorio.disponible()
                continue
            # uuid5 depende solo del contenido: una reentrega conserva el identificador.
            correlacion = propiedades.correlation_id or str(uuid.uuid5(uuid.NAMESPACE_OID, cuerpo))
            with registro.contexto_mensaje(correlacion):
                self._atender(canal, metodo.delivery_tag, cuerpo)

    def _atender(self, canal: BlockingChannel, tag: int, cuerpo: bytes) -> None:
        inicio = time.monotonic()
        # Al volver, el commit ya está hecho: por eso el ack va después.
        decision = self._procesador.procesar(cuerpo, registro.correlation_id.get())
        if decision is Decision.ACK:
            canal.basic_ack(tag)
        elif decision is Decision.DLQ:
            canal.basic_nack(tag, requeue=False)
        else:
            canal.basic_nack(tag, requeue=True)
        duracion_ms = round((time.monotonic() - inicio) * 1000)
        log.info("mensaje_terminado", extra={"decision": decision, "duracion_ms": duracion_ms})

        if decision is Decision.BASE_CAIDA:
            self._salud.base = False
            self._detener.wait(ESPERA_BASE_CAIDA)
        else:
            self._salud.base = self._repositorio.disponible()
