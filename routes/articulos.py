"""Blueprint `articulos`. Propietario: módulo de artículos.

Rutas y plantillas viven en templates/articulos/. Sin rutas todavía: las agrega su módulo.
"""
from flask import Blueprint

bp = Blueprint("articulos", __name__, url_prefix="/articulos")
