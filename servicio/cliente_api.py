"""Consulta la API externa y reintenta solo las fallas transitorias."""

import logging
import random
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import requests

from servicio.apagado import Apagado
from servicio.config import Config
from servicio.errores import (
    Interrumpido,
    TecnicoPermanente,
    TecnicoTransitorio,
    clasificar_estado,
    clasificar_excepcion,
)
from servicio.modelos import Estado, Resultado

log = logging.getLogger(__name__)


class ClienteApi:
    def __init__(
        self,
        config: Config,
        detener: Apagado,
        sesion: requests.Session,
        azar: Callable[[float, float], float] = random.uniform,
    ) -> None:
        self._config = config
        self._detener = detener
        self._sesion = sesion
        self._azar = azar

    def consultar(self, post_id: int, correlation_id: str) -> Resultado:
        total = self._config.api_reintentos + 1
        intento = 1
        while True:
            inicio = time.monotonic()
            try:
                resultado = self._llamar(post_id, correlation_id)
            except (TecnicoTransitorio, TecnicoPermanente) as error:
                self._registrar(logging.WARNING, intento, inicio, str(error))
                if isinstance(error, TecnicoPermanente) or intento == total:
                    raise
                espera = self._espera(intento, error.retry_after)
            else:
                self._registrar(logging.INFO, intento, inicio, resultado.estado)
                return resultado

            # wait() devuelve True en cuanto llega SIGTERM, sin agotar la espera.
            if self._detener.wait(espera):
                raise Interrumpido("SIGTERM durante la espera de un reintento")
            intento += 1

    def _llamar(self, post_id: int, correlation_id: str) -> Resultado:
        try:
            respuesta = self._sesion.get(
                f"{self._config.api_url}/posts/{post_id}",
                # quote: un espacio o un salto de línea no son válidos en una cabecera.
                headers={"X-Correlation-ID": quote(correlation_id, safe="/:")},
                timeout=(self._config.api_timeout_conexion, self._config.api_timeout_lectura),
                allow_redirects=False,  # cada redirección sumaría otro timeout
            )
        except requests.RequestException as error:
            raise clasificar_excepcion(error) from error

        if respuesta.status_code == 404:
            return Resultado(Estado.NO_ENCONTRADO, None)
        if respuesta.status_code != 200:
            raise clasificar_estado(respuesta.status_code, respuesta.headers.get("Retry-After"))
        return Resultado(Estado.EXITO, _validar_post(respuesta, post_id))

    def _espera(self, intento: int, retry_after: int | None) -> float:
        """1, 2 y 4 s más un azar, o Retry-After si pide más; nunca sobre el tope."""
        base = self._config.api_espera_base
        espera = base * 2 ** (intento - 1) + self._azar(0, base)
        return min(max(espera, retry_after or 0), self._config.api_espera_tope)

    def _registrar(self, nivel: int, intento: int, inicio: float, resultado: str) -> None:
        duracion_ms = round((time.monotonic() - inicio) * 1000)
        log.log(
            nivel,
            "llamada_api",
            extra={"intento": intento, "duracion_ms": duracion_ms, "resultado": resultado},
        )


def _validar_post(respuesta: requests.Response, post_id: int) -> dict[str, Any]:
    try:
        datos = respuesta.json()
    except ValueError as error:
        raise TecnicoPermanente("200 con un cuerpo que no es JSON") from error
    if (
        not isinstance(datos, dict)
        or datos.get("id") != post_id
        or not isinstance(datos.get("title"), str)
        or not isinstance(datos.get("body"), str)
    ):
        raise TecnicoPermanente("200 con un cuerpo inesperado")
    return datos
