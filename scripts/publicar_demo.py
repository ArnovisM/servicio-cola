"""Publica los cuatro casos de demostración.

docker compose exec servicio python -m scripts.publicar_demo
"""

import json
import os
import uuid

import pika

from servicio.config import Config
from servicio.consumidor import conectar, declarar_colas


def main() -> None:
    config = Config.desde_entorno(os.environ)
    corrida = uuid.uuid4().hex[:6]
    exito = json.dumps({"message_id": f"{corrida}-1", "post_id": 1})
    casos = {
        "exito": exito,
        "duplicado": exito,
        "inexistente": json.dumps({"message_id": f"{corrida}-2", "post_id": 999}),
        "malformado": "esto no es JSON",
    }
    conexion = conectar(config)
    canal = conexion.channel()
    declarar_colas(canal, config.rabbitmq_cola)
    canal.confirm_delivery()  # falla si RabbitMQ no recibe el mensaje
    for caso, cuerpo in casos.items():
        correlacion = f"demo-{corrida}-{caso}"
        propiedades = pika.BasicProperties(
            delivery_mode=pika.DeliveryMode.Persistent, correlation_id=correlacion
        )
        canal.basic_publish("", config.rabbitmq_cola, cuerpo.encode(), propiedades, mandatory=True)
        print(f"publicado {caso}: correlation_id={correlacion}")
    conexion.close()


if __name__ == "__main__":
    main()
