"""Blueprint `movimientos`. Propietario: módulo de movimientos.

Rutas y plantillas viven en templates/movimientos/. Sin rutas todavía: las agrega su módulo.
"""
from flask import Blueprint

bp = Blueprint("movimientos", __name__, url_prefix="/movimientos")
