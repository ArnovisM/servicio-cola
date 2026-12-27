import sqlite3

import pytest

from servicio.errores import ErrorBaseDatos
from servicio.modelos import Estado, Mensaje, Resultado
from servicio.repositorio import Repositorio
from tests.ayudas import filas

MENSAJE = Mensaje("m-1", 1, "c-1")
EXITO = Resultado(Estado.EXITO, {"id": 1, "title": "ñ"})


def test_guarda_con_commit(tmp_path):
    # filas() abre otra conexión: solo ve lo que ya tiene commit.
    ruta = tmp_path / "r.db"
    repo = Repositorio(str(ruta), 1)
    assert not repo.existe("m-1")
    assert repo.guardar(MENSAJE, EXITO)
    assert repo.existe("m-1")
    assert filas(ruta) == [("m-1", 1, "c-1", "EXITO", '{"id": 1, "title": "ñ"}')]
    repo.cerrar()


def test_el_mismo_mensaje_dos_veces_deja_una_fila(tmp_path):
    # No llama a existe(): la garantía es la restricción UNIQUE.
    ruta = tmp_path / "r.db"
    a, b = Repositorio(str(ruta), 1), Repositorio(str(ruta), 1)
    assert a.guardar(MENSAJE, EXITO) is True
    assert b.guardar(MENSAJE, EXITO) is False
    assert len(filas(ruta)) == 1
    a.cerrar()
    b.cerrar()


def test_mismo_post_en_otro_mensaje_si_se_guarda(tmp_path):
    ruta = tmp_path / "r.db"
    repo = Repositorio(str(ruta), 1)
    repo.guardar(MENSAJE, EXITO)
    assert repo.guardar(Mensaje("m-2", 1, "c-2"), Resultado(Estado.NO_ENCONTRADO, None))
    assert len(filas(ruta)) == 2
    repo.cerrar()


def test_base_bloqueada(tmp_path):
    ruta = tmp_path / "r.db"
    repo = Repositorio(str(ruta), 0.01)
    otro = sqlite3.connect(ruta, isolation_level=None)
    otro.execute("BEGIN EXCLUSIVE")
    with pytest.raises(ErrorBaseDatos):
        repo.guardar(MENSAJE, EXITO)
    otro.execute("ROLLBACK")
    assert repo.guardar(MENSAJE, EXITO)  # se recupera sin reabrir
    otro.close()
    repo.cerrar()


def test_ruta_imposible(tmp_path):
    with pytest.raises(ErrorBaseDatos):
        Repositorio(str(tmp_path / "no" / "existe" / "r.db"), 1)


def test_no_disponible_si_las_escrituras_estan_bloqueadas(tmp_path):
    ruta = tmp_path / "r.db"
    repo = Repositorio(str(ruta), 0.01)
    otro = sqlite3.connect(ruta, isolation_level=None)
    otro.execute("BEGIN IMMEDIATE")  # bloquea escrituras y permite lecturas
    assert not repo.existe("m-1")  # leer sigue funcionando
    assert not repo.disponible()
    otro.execute("ROLLBACK")
    assert repo.disponible()
    otro.close()
    repo.cerrar()


def test_disponible(tmp_path):
    repo = Repositorio(str(tmp_path / "r.db"), 1)
    assert repo.disponible()
    repo.cerrar()
    assert not repo.disponible()
