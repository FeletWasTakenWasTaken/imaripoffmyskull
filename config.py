"""Configuración central. Se selecciona por nombre en create_app()."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

CLAVE_DESARROLLO = "clave-solo-para-desarrollo"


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
