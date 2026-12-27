import sys
import threading
import time

from servicio.apagado import Apagado


def test_la_senal_no_bloquea_aunque_llegue_en_cualquier_linea_de_la_espera():
    """Python ejecuta el manejador entre dos instrucciones del hilo principal.

    sys.settrace permite hacer lo mismo de forma repetible: llama a set() en cada
    línea que ejecuta wait(). Con threading.Event esta prueba se queda bloqueada.
    """
    apagado = Apagado()

    def senal_en_cada_linea(marco, evento, dato):
        if evento == "line":
            apagado.set()
        return senal_en_cada_linea

    def esperar():
        sys.settrace(senal_en_cada_linea)
        apagado.wait(0.01)

    hilo = threading.Thread(target=esperar, daemon=True)
    hilo.start()
    hilo.join(timeout=2)
    assert not hilo.is_alive(), "el manejador quedó bloqueado"
    assert apagado.is_set()


def test_la_espera_termina_a_su_tiempo_si_no_hay_senal():
    assert Apagado().wait(0.01) is False


def test_la_senal_corta_la_espera():
    apagado = Apagado()
    threading.Timer(0.05, apagado.set).start()
    inicio = time.monotonic()
    assert apagado.wait(30) is True
    assert time.monotonic() - inicio < 2
