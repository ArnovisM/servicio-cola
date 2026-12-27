"""Errores del servicio y la única frontera de qué se reintenta."""

import requests


class MensajeInvalido(Exception):
    """El mensaje no cumple el contrato. Va a la DLQ."""


class TecnicoPermanente(Exception):
    """Repetir la llamada daría lo mismo. Va a la DLQ sin reintentar."""


class TecnicoTransitorio(Exception):
    """Puede resolverse solo. Es el único error que se reintenta."""

    def __init__(self, motivo: str, retry_after: int | None = None) -> None:
        super().__init__(motivo)
        self.retry_after = retry_after


class ErrorBaseDatos(Exception):
    """Falla de nuestra base. El mensaje vuelve a la cola."""


class Interrumpido(Exception):
    """Llegó SIGTERM durante una espera. El mensaje vuelve a la cola."""


def clasificar_estado(estado: int, retry_after: str | None) -> Exception:
    """Clasifica un estado HTTP que no es 200 ni 404."""
    motivo = f"HTTP {estado}"
    if estado == 429 or estado >= 500:
        # Retry-After también puede ser una fecha; en ese caso se ignora.
        segundos = int(retry_after) if retry_after and retry_after.isdecimal() else None
        return TecnicoTransitorio(motivo, segundos)
    return TecnicoPermanente(motivo)


def clasificar_excepcion(error: requests.RequestException) -> Exception:
    """Clasifica una llamada que no llegó a dar una respuesta."""
    motivo = type(error).__name__
    transitorias = (
        requests.Timeout,
        requests.ConnectionError,
        requests.exceptions.ChunkedEncodingError,  # se cortó a mitad de la respuesta
    )
    if isinstance(error, transitorias):
        return TecnicoTransitorio(motivo)
    return TecnicoPermanente(motivo)
