"""Regresión de CA-017: SECRET_KEY segura en producción."""
import pytest

from app import create_app
from config import (
    CLAVE_DESARROLLO,
    ConfigProduccion,
    LONGITUD_MINIMA_SECRET_KEY,
    validar_secret_key,
)

CLAVE_SEGURA = "clave-de-produccion-suficientemente-larga-1234567890"


@pytest.mark.parametrize(
    "clave",
    [
        None,
        "",
        "   ",
        CLAVE_DESARROLLO,
        "clave-de-pruebas",
        "cambiar-por-una-clave-larga-y-aleatoria",
        "changeme",
        "secret",
        "x" * (LONGITUD_MINIMA_SECRET_KEY - 1),
    ],
)
def test_produccion_rechaza_claves_vacias_de_ejemplo_o_cortas(clave):
    with pytest.raises(RuntimeError):
        validar_secret_key(clave, exigir=True)


def test_produccion_acepta_una_clave_larga_y_distinta_de_los_ejemplos():
    validar_secret_key(CLAVE_SEGURA, exigir=True)


@pytest.mark.parametrize("clave", [None, "", CLAVE_DESARROLLO, "x"])
def test_desarrollo_y_pruebas_no_se_bloquean(clave):
    # No exige clave: el arranque local y la suite deben seguir funcionando.
    validar_secret_key(clave, exigir=False)


def test_create_app_produccion_falla_con_el_placeholder_del_env_example(monkeypatch):
    monkeypatch.setattr(
        ConfigProduccion,
        "SECRET_KEY",
        "cambiar-por-una-clave-larga-y-aleatoria",
    )
    with pytest.raises(RuntimeError):
        create_app("produccion")


def test_create_app_produccion_arranca_con_una_clave_segura(monkeypatch):
    monkeypatch.setattr(ConfigProduccion, "SECRET_KEY", CLAVE_SEGURA)
    monkeypatch.setattr(ConfigProduccion, "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:")
    app = create_app("produccion")
    assert app.config["ENTORNO"] == "produccion"
    assert app.config["SECRET_KEY"] == CLAVE_SEGURA
