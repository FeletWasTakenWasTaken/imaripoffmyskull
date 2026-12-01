"""Blueprint `auth`. Propietario: módulo de autenticación.

Rutas y plantillas viven en templates/auth/. Sin rutas todavía: las agrega su módulo.
"""
from flask import Blueprint

bp = Blueprint("auth", __name__, url_prefix="/auth")
