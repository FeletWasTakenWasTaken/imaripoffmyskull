"""Blueprint `usuarios`. Propietario: módulo de autenticación y usuarios.

Rutas y plantillas viven en templates/usuarios/. Sin rutas todavía: las agrega su módulo.
"""
from flask import Blueprint

bp = Blueprint("usuarios", __name__, url_prefix="/usuarios")
