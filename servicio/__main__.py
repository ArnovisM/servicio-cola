"""Arranque: python -m servicio"""

import logging
import os
import signal
import sys

import requests

from servicio import registro
from servicio.apagado import Apagado
from servicio.cliente_api import ClienteApi
from servicio.config import Config, ErrorConfiguracion
from servicio.consumidor import Consumidor
from servicio.errores import ErrorBaseDatos
from servicio.procesador import Procesador
from servicio.repositorio import Repositorio
from servicio.salud import EstadoSalud, iniciar_servidor

log = logging.getLogger(__name__)


def main() -> int:
    registro.configurar("INFO")
    try:
        config = Config.desde_entorno(os.environ)
        logging.getLogger().setLevel(config.log_nivel)
        repositorio = Repositorio(config.db_ruta, config.db_timeout)
    except (ErrorConfiguracion, ErrorBaseDatos) as error:
        log.error("arranque_fallido", extra={"resultado": str(error)})
        return 1

    # El manejador solo activa el aviso; el bucle decide cuándo parar.
    detener = Apagado()
    signal.signal(signal.SIGTERM, lambda *_: detener.set())
    signal.signal(signal.SIGINT, lambda *_: detener.set())

    salud = EstadoSalud(base=True)
    # El heartbeat ya se validó como mayor que el presupuesto por mensaje.
    iniciar_servidor(salud, config.salud_puerto, umbral=config.rabbitmq_heartbeat)

    procesador = Procesador(repositorio, ClienteApi(config, detener, requests.Session()))
    log.info("servicio_iniciado")
    Consumidor(config, procesador, repositorio, salud, detener).ejecutar()
    repositorio.cerrar()
    log.info("servicio_detenido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
