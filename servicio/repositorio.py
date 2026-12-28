"""Persistencia en SQLite. La restricción UNIQUE garantiza la idempotencia."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from servicio.errores import ErrorBaseDatos
from servicio.modelos import Mensaje, Resultado

TABLA = """
CREATE TABLE IF NOT EXISTS resultados (
    id             INTEGER PRIMARY KEY,
    message_id     TEXT NOT NULL UNIQUE,
    post_id        INTEGER NOT NULL,
    correlation_id TEXT NOT NULL,
    estado         TEXT NOT NULL,
    datos          TEXT,
    creado_en      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


@contextmanager
def _traducir_errores() -> Iterator[None]:
    """El resto del servicio no necesita conocer sqlite3."""
    try:
        yield
    except sqlite3.Error as error:
        raise ErrorBaseDatos(str(error)) from error


class Repositorio:
    def __init__(self, ruta: str, timeout: float) -> None:
        with _traducir_errores():
            self._conexion = sqlite3.connect(ruta, timeout=timeout)
            with self._conexion:
                self._conexion.execute(TABLA)

    def existe(self, message_id: str) -> bool:
        """Solo ahorra la llamada a la API. No garantiza la idempotencia."""
        with _traducir_errores():
            fila = self._conexion.execute(
                "SELECT 1 FROM resultados WHERE message_id = ?", (message_id,)
            ).fetchone()
        return fila is not None

    def guardar(self, mensaje: Mensaje, resultado: Resultado) -> bool:
        """Al volver, el commit ya está hecho. False si el mensaje ya estaba guardado."""
        datos = None
        if resultado.datos is not None:
            datos = json.dumps(resultado.datos, ensure_ascii=False)
        # "with conexion" hace commit al salir, o rollback si hay una excepción.
        with _traducir_errores(), self._conexion:
            cursor = self._conexion.execute(
                "INSERT INTO resultados (message_id, post_id, correlation_id, estado, datos) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(message_id) DO NOTHING",
                (
                    mensaje.message_id,
                    mensaje.post_id,
                    mensaje.correlation_id,
                    resultado.estado,
                    datos,
                ),
            )
        return cursor.rowcount == 1

    def disponible(self) -> bool:
        """Para /health/ready: comprueba que la base acepta escrituras, sin escribir."""
        try:
            self._conexion.execute("BEGIN IMMEDIATE")  # pide el bloqueo de escritura
            self._conexion.rollback()
        except sqlite3.Error:
            return False
        return True

    def cerrar(self) -> None:
        self._conexion.close()
