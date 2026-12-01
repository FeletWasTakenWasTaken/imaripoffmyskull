"""Extensiones compartidas. ÚNICO lugar donde se instancian.

Regla: todo el proyecto importa `db`, `login_manager` y `csrf` desde aquí.
Este módulo NO importa modelos ni rutas (evita importaciones circulares).
"""
import sqlite3

from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import MetaData, event
from sqlalchemy.engine import Engine

# Nombres predecibles para restricciones (facilita mensajes de error y pruebas)
CONVENCION_NOMBRES = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

db = SQLAlchemy(metadata=MetaData(naming_convention=CONVENCION_NOMBRES))

login_manager = LoginManager()
login_manager.login_view = "auth.login"  # endpoint reservado (ver contrato)
login_manager.login_message = "Debe iniciar sesión para acceder a esta página."
login_manager.login_message_category = "warning"

csrf = CSRFProtect()


@event.listens_for(Engine, "connect")
def _activar_claves_foraneas(dbapi_connection, _registro):
    """SQLite ignora las claves foráneas por defecto; se activan en cada conexión."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
