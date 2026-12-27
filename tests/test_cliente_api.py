import json

import pytest
import requests

from servicio.cliente_api import ClienteApi
from servicio.config import Config
from servicio.errores import Interrumpido, TecnicoPermanente, TecnicoTransitorio
from servicio.modelos import Estado

POST = {"userId": 1, "id": 1, "title": "t", "body": "b"}


def respuesta(estado, cuerpo=None, **cabeceras):
    r = requests.Response()
    r.status_code = estado
    r._content = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
    r.headers.update({k.replace("_", "-"): v for k, v in cabeceras.items()})
    return r


class SesionFalsa:
    """Devuelve las respuestas en orden y repite la última."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = []

    def get(self, url, **opciones):
        self.llamadas.append((url, opciones))
        r = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        if isinstance(r, Exception):
            raise r
        return r


class EventoFalso:
    """Reemplaza a threading.Event: anota las esperas y no espera."""

    def __init__(self, detener=False):
        self.detener = detener
        self.esperas = []

    def wait(self, segundos):
        self.esperas.append(segundos)
        return self.detener


def crear(*respuestas, detener=False):
    config = Config.desde_entorno({"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p"})
    sesion, evento = SesionFalsa(*respuestas), EventoFalso(detener)
    # Sin azar, las esperas son exactas.
    return ClienteApi(config, evento, sesion, azar=lambda a, b: 0), sesion, evento


def test_exito_envia_timeout_y_correlacion():
    cliente, sesion, _ = crear(respuesta(200, POST))
    resultado = cliente.consultar(1, "c-1")
    assert resultado.estado is Estado.EXITO and resultado.datos == POST
    url, opciones = sesion.llamadas[0]
    assert url.endswith("/posts/1")
    assert opciones["timeout"] == (3, 5)
    assert opciones["headers"] == {"X-Correlation-ID": "c-1"}


def test_404_es_negocio_y_no_se_reintenta():
    cliente, sesion, _ = crear(respuesta(404, {}))
    assert cliente.consultar(999, "c-1").estado is Estado.NO_ENCONTRADO
    assert len(sesion.llamadas) == 1


@pytest.mark.parametrize(
    "falla",
    [
        respuesta(500),
        respuesta(503),
        respuesta(429),
        requests.ReadTimeout(),
        requests.ConnectTimeout(),
        requests.ConnectionError(),
        requests.exceptions.ChunkedEncodingError(),
    ],
)
def test_falla_transitoria_agota_4_llamadas(falla):
    cliente, sesion, evento = crear(falla)
    with pytest.raises(TecnicoTransitorio):
        cliente.consultar(1, "c-1")
    assert len(sesion.llamadas) == 4
    assert evento.esperas == [1, 2, 4]


@pytest.mark.parametrize(
    "falla",
    [
        respuesta(400),
        respuesta(401),
        respuesta(403),
        respuesta(302),
        respuesta(200, b"<html>"),
        respuesta(200, []),
        respuesta(200, {"id": 1}),
        respuesta(200, {**POST, "id": 2}),
        requests.exceptions.InvalidURL(),
    ],
)
def test_falla_permanente_una_sola_llamada(falla):
    cliente, sesion, _ = crear(falla)
    with pytest.raises(TecnicoPermanente):
        cliente.consultar(1, "c-1")
    assert len(sesion.llamadas) == 1


def test_se_recupera_en_el_segundo_intento():
    cliente, sesion, _ = crear(respuesta(500), respuesta(200, POST))
    assert cliente.consultar(1, "c-1").estado is Estado.EXITO
    assert len(sesion.llamadas) == 2


@pytest.mark.parametrize(
    "retry_after, esperado",
    [("3", 3), ("3600", 5), ("0", 1), ("Wed, 21 Oct 2026 07:28:00 GMT", 1)],
)
def test_retry_after_respetado_hasta_el_tope(retry_after, esperado):
    cliente, _, evento = crear(respuesta(429, Retry_After=retry_after), respuesta(200, POST))
    cliente.consultar(1, "c-1")
    assert evento.esperas == [esperado]


def test_sigterm_interrumpe_la_espera():
    cliente, sesion, _ = crear(respuesta(500), detener=True)
    with pytest.raises(Interrumpido):
        cliente.consultar(1, "c-1")
    assert len(sesion.llamadas) == 1
