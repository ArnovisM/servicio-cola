import pytest
import requests

from servicio.cliente_api import ClienteApi
from servicio.errores import Interrumpido, TecnicoPermanente, TecnicoTransitorio
from servicio.modelos import Estado
from tests.ayudas import CONFIG, POST, EventoFalso, SesionFalsa, respuesta


def crear(*respuestas, detener=False):
    sesion, evento = SesionFalsa(*respuestas), EventoFalso(detener)
    # Sin azar, las esperas son exactas.
    return ClienteApi(CONFIG, evento, sesion, azar=lambda a, b: 0), sesion, evento


def test_exito_envia_timeout_y_correlacion():
    cliente, sesion, _ = crear(respuesta(200, POST))
    resultado = cliente.consultar(1, "c-1")
    assert resultado.estado is Estado.EXITO and resultado.datos == POST
    url, opciones = sesion.llamadas[0]
    assert url.endswith("/posts/1")
    assert opciones["timeout"] == (3, 5)
    assert opciones["headers"] == {"X-Correlation-ID": "c-1"}
    assert opciones["allow_redirects"] is False


@pytest.mark.parametrize(
    "correlation_id, cabecera",
    [("c\n1", "c%0A1"), (" c-1", "%20c-1"), ("c-✓", "c-%E2%9C%93"), ("a/b:c_1.2", "a/b:c_1.2")],
)
def test_un_correlation_id_raro_no_impide_llamar_a_la_api(correlation_id, cabecera):
    cliente, sesion, _ = crear(respuesta(200, POST))
    assert cliente.consultar(1, correlation_id).estado is Estado.EXITO
    assert sesion.llamadas[0][1]["headers"] == {"X-Correlation-ID": cabecera}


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


def test_la_espera_suma_azar_sin_pasar_el_tope():
    evento = EventoFalso()
    cliente = ClienteApi(CONFIG, evento, SesionFalsa(respuesta(500)), azar=lambda a, b: b)
    with pytest.raises(TecnicoTransitorio):
        cliente.consultar(1, "c-1")
    assert evento.esperas == [2, 3, 5]


def test_sigterm_interrumpe_la_espera():
    cliente, sesion, _ = crear(respuesta(500), detener=True)
    with pytest.raises(Interrumpido):
        cliente.consultar(1, "c-1")
    assert len(sesion.llamadas) == 1
