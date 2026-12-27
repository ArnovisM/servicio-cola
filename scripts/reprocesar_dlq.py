"""Devuelve a la cola principal los mensajes que hay ahora en la DLQ.

docker compose exec servicio python -m scripts.reprocesar_dlq
"""

import os

import pika
from pika.adapters.blocking_connection import BlockingChannel

from servicio.config import Config
from servicio.consumidor import conectar, declarar_colas


def reprocesar(canal: BlockingChannel, cola: str) -> int:
    dlq = f"{cola}.dlq"
    # Solo los que hay al empezar: uno malformado volverá a la DLQ y no debe repetirse.
    pendientes = canal.queue_declare(dlq, passive=True).method.message_count
    movidos = 0
    for _ in range(pendientes):
        metodo, propiedades, cuerpo = canal.basic_get(dlq)
        if metodo is None:
            break
        nuevas = pika.BasicProperties(
            delivery_mode=pika.DeliveryMode.Persistent,
            correlation_id=propiedades.correlation_id,
        )
        # Primero publicar y después ack: si algo falla en medio, hay un duplicado
        # (que UNIQUE absorbe) y no una pérdida.
        canal.basic_publish("", cola, cuerpo, nuevas, mandatory=True)
        canal.basic_ack(metodo.delivery_tag)
        movidos += 1
    return movidos


def main() -> None:
    config = Config.desde_entorno(os.environ)
    conexion = conectar(config)
    canal = conexion.channel()
    declarar_colas(canal, config.rabbitmq_cola)
    canal.confirm_delivery()
    print(f"mensajes devueltos a la cola: {reprocesar(canal, config.rabbitmq_cola)}")
    conexion.close()


if __name__ == "__main__":
    main()
