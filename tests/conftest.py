import pytest
from flask.testing import FlaskClient

from app import create_app
from comandos import sembrar_roles
from extensions import db


class ClienteAislado(FlaskClient):
    """Cliente de pruebas con un contexto de aplicación propio por petición.

    Flask reutiliza el contexto de aplicación que ya esté activo. Como el fixture `app`
    mantiene uno abierto durante toda la prueba, sin este aislamiento todas las peticiones
    compartirían `g` (donde Flask-Login cachea `current_user`) y la sesión de SQLAlchemy:
    un segundo cliente "heredaría" la sesión del primero y los cambios de rol o las
    desactivaciones no se notarían. Ver CA-006 en CAMBIOS_ARQUITECTURA.md.
    """

    def open(self, *args, **kwargs):
        with self.application.app_context():
            return super().open(*args, **kwargs)


@pytest.fixture
def app():
    app = create_app("pruebas")
    app.test_client_class = ClienteAislado
    # El contexto externo sigue abierto: las pruebas usan db.session directamente.
    # Cada petición del cliente abre el suyo (otra sesión SQLAlchemy y otro `g`),
    # así que tras una petición hay que releer con db.session.expire_all().
    with app.app_context():
        db.create_all()
        sembrar_roles()
        yield app
        db.session.remove()
        # `movimientos` tiene una FK autorreferente (movimiento_origen_id).
        # SQLite rechaza DROP TABLE si hay filas que se referencian entre sí y
        # foreign_keys está activo; este apagado sólo afecta al desmontaje de la
        # base de pruebas en memoria.
        db.session.execute(db.text("PRAGMA foreign_keys=OFF"))
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
