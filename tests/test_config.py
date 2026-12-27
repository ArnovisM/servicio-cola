import pytest

from servicio.config import Config, ErrorConfiguracion

MINIMO = {"RABBITMQ_USER": "usuario", "RABBITMQ_PASSWORD": "secreta"}


def test_valores_por_defecto():
    config = Config.desde_entorno(MINIMO)
    assert config.api_reintentos == 3
    assert config.rabbitmq_heartbeat == 120


@pytest.mark.parametrize("faltante", ["RABBITMQ_USER", "RABBITMQ_PASSWORD"])
def test_falta_una_credencial_y_el_error_la_nombra(faltante):
    entorno = {k: v for k, v in MINIMO.items() if k != faltante}
    with pytest.raises(ErrorConfiguracion, match=faltante):
        Config.desde_entorno(entorno)


@pytest.mark.parametrize("valor", ["abc", "-1", "0", "nan"])
def test_numero_invalido(valor):
    with pytest.raises(ErrorConfiguracion, match="API_TIMEOUT_LECTURA"):
        Config.desde_entorno({**MINIMO, "API_TIMEOUT_LECTURA": valor})


def test_el_presupuesto_estimado_es_79_segundos():
    assert Config.desde_entorno(MINIMO).presupuesto_por_mensaje() == 79


def test_no_arranca_si_el_presupuesto_supera_el_heartbeat():
    with pytest.raises(ErrorConfiguracion, match="RABBITMQ_HEARTBEAT"):
        Config.desde_entorno({**MINIMO, "RABBITMQ_HEARTBEAT": "60"})


def test_nivel_de_log_invalido():
    with pytest.raises(ErrorConfiguracion, match="LOG_NIVEL"):
        Config.desde_entorno({**MINIMO, "LOG_NIVEL": "todo"})


def test_la_clave_no_aparece_al_imprimir_la_configuracion():
    assert "secreta" not in repr(Config.desde_entorno(MINIMO))


@pytest.mark.parametrize(
    "url",
    [
        "",
        "jsonplaceholder.typicode.com",
        "ftp://api.test",
        "https://",
        "https://api.test/posts",
        "https://api.test?a=1",
        "https://[",
        "http://api.test:abc",
        "http://api.test:99999",
        "http://api test",
        "http://:80",
    ],
)
def test_no_arranca_con_una_url_de_api_que_no_sirve(url):
    with pytest.raises(ErrorConfiguracion, match="API_URL"):
        Config.desde_entorno({**MINIMO, "API_URL": url})


def test_acepta_la_url_de_api_con_barra_final():
    config = Config.desde_entorno({**MINIMO, "API_URL": "https://api.test/"})
    assert config.api_url == "https://api.test"


@pytest.mark.parametrize("nombre", ["RABBITMQ_COLA", "RABBITMQ_HOST", "DB_RUTA"])
def test_no_arranca_con_un_texto_vacio(nombre):
    with pytest.raises(ErrorConfiguracion, match=nombre):
        Config.desde_entorno({**MINIMO, nombre: ""})
