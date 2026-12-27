"""Logs JSON a stdout. Los identificadores del mensaje viajan en contextvars."""

import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
message_id: ContextVar[str | None] = ContextVar("message_id", default=None)

CAMPOS_EXTRA = ("intento", "duracion_ms", "resultado", "decision")


@contextmanager
def contexto_mensaje(correlacion: str) -> Iterator[None]:
    """Todo log escrito dentro lleva los identificadores del mensaje.

    Si sale una excepción no se limpian: quien la registre todavía los necesita y
    después llama a limpiar().
    """
    correlation_id.set(correlacion)
    yield
    limpiar()


def limpiar() -> None:
    correlation_id.set(None)
    message_id.set(None)


class FormatoJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        datos = {
            "momento": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "nivel": record.levelname,
            "evento": record.getMessage(),
            "correlation_id": correlation_id.get(),
            "message_id": message_id.get(),
        }
        for campo in CAMPOS_EXTRA:
            if hasattr(record, campo):
                datos[campo] = getattr(record, campo)
        if record.exc_info:
            datos["traza"] = self.formatException(record.exc_info)
        linea = json.dumps(datos, ensure_ascii=False, default=str)
        # Escapa lo que UTF-8 no puede escribir ("\ud800"); si no, el log se perdería.
        return linea.encode("utf-8", "backslashreplace").decode("utf-8")


def configurar(nivel: str) -> None:
    salida = logging.StreamHandler(sys.stdout)
    salida.setFormatter(FormatoJson())
    logging.basicConfig(level=nivel, handlers=[salida])
    # pika escribe varias líneas y trazas por cada desconexión. El consumidor ya la
    # registra en una sola: broker_desconectado.
    logging.getLogger("pika").setLevel(logging.CRITICAL)
