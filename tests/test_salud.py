import json
import urllib.error
import urllib.request

import pytest

from servicio.salud import EstadoSalud, iniciar_servidor


@pytest.fixture(scope="module")
def servidor():
    estado = EstadoSalud()
    http = iniciar_servidor(estado, puerto=0, umbral=120)
    yield estado, f"http://127.0.0.1:{http.server_port}"
    http.shutdown()
    http.server_close()


def pedir(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


@pytest.mark.parametrize(
    "broker, base, codigo", [(True, True, 200), (False, True, 503), (True, False, 503)]
)
def test_ready(servidor, broker, base, codigo):
    estado, url = servidor
    estado.latir()
    estado.broker, estado.base = broker, base
    esperado = {"bucle": True, "broker": broker, "base": base}
    assert pedir(url + "/health/ready") == (codigo, esperado)


def test_live_no_depende_del_broker_ni_de_la_base(servidor):
    estado, url = servidor
    estado.latir()
    estado.broker = estado.base = False
    assert pedir(url + "/health/live")[0] == 200


def test_live_y_ready_fallan_si_el_bucle_no_avanza(servidor):
    estado, url = servidor
    estado.broker = estado.base = True
    estado.ultimo_ciclo -= 121
    assert pedir(url + "/health/live")[0] == 503
    assert pedir(url + "/health/ready")[0] == 503


def test_ruta_desconocida(servidor):
    with pytest.raises(urllib.error.HTTPError, match="404"):
        urllib.request.urlopen(servidor[1] + "/otra", timeout=2)
