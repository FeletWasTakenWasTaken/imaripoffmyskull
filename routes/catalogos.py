"""Blueprint `catalogos`. Propietario: módulo de catálogos (categorías y ubicaciones).

Rutas y plantillas viven en templates/catalogos/. Sin rutas todavía: las agrega su módulo.
"""
from flask import Blueprint

bp = Blueprint("catalogos", __name__, url_prefix="/catalogos")
