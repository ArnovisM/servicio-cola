"""Decide qué hacer con cada mensaje. No conoce RabbitMQ."""

import logging
from enum import StrEnum

from servicio import registro
from servicio.cliente_api import ClienteApi
from servicio.errores import (
    ErrorBaseDatos,
    Interrumpido,
    MensajeInvalido,
    TecnicoPermanente,
    TecnicoTransitorio,
)
from servicio.modelos import Mensaje
from servicio.repositorio import Repositorio

log = logging.getLogger(__name__)


class Decision(StrEnum):
    ACK = "ACK"
    DLQ = "DLQ"
    REENCOLAR = "REENCOLAR"
    BASE_CAIDA = "BASE_CAIDA"  # reencolar y esperar antes de tomar otro mensaje


class Procesador:
    def __init__(self, repositorio: Repositorio, cliente: ClienteApi) -> None:
        self._repositorio = repositorio
        self._cliente = cliente

    def procesar(self, cuerpo: bytes, correlation_id: str) -> Decision:
        """Traduce cada resultado o error a una decisión. Nunca lanza una excepción."""
        try:
            self._procesar(cuerpo, correlation_id)
            return Decision.ACK
        except MensajeInvalido as error:
            log.warning("mensaje_invalido", extra={"resultado": str(error)})
            return Decision.DLQ
        except (TecnicoTransitorio, TecnicoPermanente) as error:
            log.error("falla_tecnica", extra={"resultado": str(error)})
            return Decision.DLQ
        except Interrumpido as error:
            log.info("interrumpido", extra={"resultado": str(error)})
            return Decision.REENCOLAR
        except ErrorBaseDatos as error:
            log.error("falla_base_datos", extra={"resultado": str(error)})
            return Decision.BASE_CAIDA
        except Exception:
            log.exception("error_no_previsto")
            return Decision.DLQ

    def _procesar(self, cuerpo: bytes, correlation_id: str) -> None:
        mensaje = Mensaje.desde_json(cuerpo, correlation_id)
        registro.message_id.set(mensaje.message_id)

        if self._repositorio.existe(mensaje.message_id):
            log.info("mensaje_duplicado")
            return
        resultado = self._cliente.consultar(mensaje.post_id, correlation_id)
        if self._repositorio.guardar(mensaje, resultado):
            log.info("resultado_guardado", extra={"resultado": resultado.estado})
        else:
            log.info("mensaje_duplicado")
