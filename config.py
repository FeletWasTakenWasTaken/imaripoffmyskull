"""Configuración central. Se selecciona por nombre en create_app()."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

CLAVE_DESARROLLO = "clave-solo-para-desarrollo"

# Claves que nunca deben usarse en producción: la de desarrollo, la de las
# pruebas y los placeholders de ejemplo. Se comparan sin distinguir mayúsculas.
CLAVES_INSEGURAS = frozenset(
    {
        CLAVE_DESARROLLO,
        "clave-de-pruebas",
        "cambiar-por-una-clave-larga-y-aleatoria",
        "changeme",
        "change-me",
        "secret",
        "secreto",
    }
)
LONGITUD_MINIMA_SECRET_KEY = 32


def validar_secret_key(clave, *, exigir, longitud_minima=LONGITUD_MINIMA_SECRET_KEY):
    """Falla cerrado si producción quedó configurada con una clave insegura.

    En desarrollo y pruebas no se exige nada (``exigir=False``), para no romper
    el arranque local ni la suite. En producción se rechazan valores vacíos,
    la clave de desarrollo, la de pruebas, los placeholders del .env.example y
    cualquier clave más corta que ``longitud_minima``.
    """
    if not exigir:
        return
    valor = (clave or "").strip()
    if not valor or valor.lower() in CLAVES_INSEGURAS:
        raise RuntimeError(
            "En producción es obligatorio definir SECRET_KEY con una clave segura; "
            "no se aceptan la clave de desarrollo ni los valores de ejemplo de .env.example."
        )
    if len(valor) < longitud_minima:
        raise RuntimeError(
            "En producción SECRET_KEY debe tener al menos "
            f"{longitud_minima} caracteres."
        )


class ConfigBase:
    ENTORNO = "desarrollo"
    SECRET_KEY = os.environ.get("SECRET_KEY", CLAVE_DESARROLLO)
    # Ruta relativa => Flask-SQLAlchemy la ubica dentro de instance/
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///inventario_lab.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    EXIGIR_SECRET_KEY = False


class ConfigDesarrollo(ConfigBase):
    DEBUG = True


class ConfigPruebas(ConfigBase):
    ENTORNO = "pruebas"
    TESTING = True
    SECRET_KEY = "clave-de-pruebas"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False


class ConfigProduccion(ConfigBase):
    ENTORNO = "produccion"
    DEBUG = False
    EXIGIR_SECRET_KEY = True


CONFIGURACIONES = {
    "desarrollo": ConfigDesarrollo,
    "pruebas": ConfigPruebas,
    "produccion": ConfigProduccion,
}
