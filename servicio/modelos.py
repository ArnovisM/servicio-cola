"""Datos que circulan entre los módulos."""

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from servicio import registro
from servicio.errores import MensajeInvalido


class Estado(StrEnum):
    EXITO = "EXITO"
    NO_ENCONTRADO = "NO_ENCONTRADO"


@dataclass(frozen=True)
class Resultado:
    estado: Estado
    datos: dict[str, Any] | None


@dataclass(frozen=True)
class Mensaje:
    message_id: str
    post_id: int
    correlation_id: str

    @classmethod
    def desde_json(cls, cuerpo: bytes, correlation_id: str) -> "Mensaje":
        try:
            datos = json.loads(cuerpo)
        except ValueError as error:  # incluye JSON mal formado y texto que no es UTF-8
            raise MensajeInvalido("el cuerpo no es JSON") from error
        if not isinstance(datos, dict):
            raise MensajeInvalido("el cuerpo no es un objeto JSON")

        message_id, post_id = datos.get("message_id"), datos.get("post_id")
        if not isinstance(message_id, str) or not message_id:
            raise MensajeInvalido("message_id debe ser un texto no vacío")
        registro.message_id.set(message_id)  # ya aquí, por si falla lo que sigue
        # type() y no isinstance(): para Python, True también es un int.
        if type(post_id) is not int or post_id < 1:
            raise MensajeInvalido("post_id debe ser un entero positivo")
        return cls(message_id, post_id, correlation_id)
