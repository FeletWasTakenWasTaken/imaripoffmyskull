"""Punto de entrada. Patrón Application Factory.

Ejecución:  flask --app app run --debug      (o)      python app.py
"""
import os

from flask import Flask, render_template

from config import CLAVE_DESARROLLO, CONFIGURACIONES
from extensions import csrf, db, login_manager


def create_app(nombre_config=None):
    nombre = nombre_config or os.environ.get("APP_ENTORNO", "desarrollo")
    if nombre not in CONFIGURACIONES:
        raise ValueError(
            f"Entorno desconocido: {nombre!r}. Opciones: {', '.join(CONFIGURACIONES)}"
        )

    app = Flask(__name__)
    app.config.from_object(CONFIGURACIONES[nombre])

    if app.config["EXIGIR_SECRET_KEY"] and app.config["SECRET_KEY"] == CLAVE_DESARROLLO:
        raise RuntimeError("En producción es obligatorio definir SECRET_KEY.")

    # 1) Extensiones (instancias únicas de extensions.py)
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # 2) Modelos: al importar el paquete quedan registrados en db.metadata
    #    y se registra el user_loader de Flask-Login (models/usuario.py).
    import models  # noqa: F401

    # 3) Blueprints
    from routes import registrar_blueprints

    registrar_blueprints(app)

    # 4) Manejadores de error y comandos CLI
    _registrar_manejadores_error(app)

    from comandos import registrar_comandos

    registrar_comandos(app)

    return app


def _registrar_manejadores_error(app):
    @app.errorhandler(403)
    def prohibido(_error):
        return render_template("errores/403.html"), 403

    @app.errorhandler(404)
    def no_encontrado(_error):
        return render_template("errores/404.html"), 404

    @app.errorhandler(500)
    def error_interno(_error):
        db.session.rollback()
        return render_template("errores/500.html"), 500


if __name__ == "__main__":
    create_app().run()
