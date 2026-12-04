"""Registro central de Blueprints.

Cada módulo expone una variable `bp` en routes/<modulo>.py.
Agregar un Blueprint nuevo requiere solicitud en CAMBIOS_ARQUITECTURA.md.
"""


def registrar_blueprints(app):
    from routes.main import bp as main_bp
    from routes.auth import bp as auth_bp
    from routes.usuarios import bp as usuarios_bp
    from routes.catalogos import bp as catalogos_bp
    from routes.articulos import bp as articulos_bp
    from routes.movimientos import bp as movimientos_bp
    from routes.informes import bp as informes_bp

    for blueprint in (
        main_bp,
        auth_bp,
        usuarios_bp,
        catalogos_bp,
        articulos_bp,
        movimientos_bp,
        informes_bp,
    ):
        app.register_blueprint(blueprint)
