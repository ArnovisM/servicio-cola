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


def test_el_presupuesto_estimado_es_74_segundos():
    assert Config.desde_entorno(MINIMO).presupuesto_por_mensaje() == 74


def test_no_arranca_si_el_presupuesto_supera_el_heartbeat():
    with pytest.raises(ErrorConfiguracion, match="RABBITMQ_HEARTBEAT"):
        Config.desde_entorno({**MINIMO, "RABBITMQ_HEARTBEAT": "60"})


def test_nivel_de_log_invalido():
    with pytest.raises(ErrorConfiguracion, match="LOG_NIVEL"):
        Config.desde_entorno({**MINIMO, "LOG_NIVEL": "todo"})


def test_la_clave_no_aparece_al_imprimir_la_configuracion():
    assert "secreta" not in repr(Config.desde_entorno(MINIMO))
