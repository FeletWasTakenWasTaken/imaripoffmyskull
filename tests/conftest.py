import pytest

from app import create_app
from comandos import sembrar_roles
from extensions import db


@pytest.fixture
def app():
    app = create_app("pruebas")
    with app.app_context():
        db.create_all()
        sembrar_roles()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
