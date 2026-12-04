"""Pruebas del comando `seed-demo` (CA-021)."""
import pytest
from sqlalchemy import func

from extensions import db
from helpers_auth import crear_usuario_prueba
from models import Articulo, Categoria, EstadoArticulo, Movimiento, RolCodigo, Ubicacion, Usuario
from services import movimientos as servicio_movimientos


def _admin():
    return crear_usuario_prueba("admin", RolCodigo.ADMINISTRADOR)


def _ejecutar(app):
    return app.test_cli_runner().invoke(args=["seed-demo"])


def _demo(codigo):
    db.session.expire_all()
    return db.session.scalar(
        db.select(Articulo).filter_by(codigo_inventario=codigo)
    )


def test_seed_demo_crea_datos_representativos(app):
    _admin()
    app.config["ENTORNO"] = "desarrollo"

    resultado = _ejecutar(app)

    assert resultado.exit_code == 0, resultado.output
    assert "Datos de demostración listos" in resultado.output
    db.session.expire_all()
    assert db.session.query(Usuario).count() == 1  # no crea usuarios
    assert db.session.scalar(
        db.select(func.count(Categoria.id)).where(Categoria.nombre.like("DEMO %"))
    ) == 2
    assert db.session.scalar(
        db.select(func.count(Ubicacion.id)).where(Ubicacion.nombre.like("DEMO %"))
    ) == 2
    demo = db.session.scalars(
        db.select(Articulo).where(Articulo.codigo_inventario.like("DEMO-%"))
    ).all()
    assert len(demo) == 10

    assert _demo("DEMO-EQ-001").estado == EstadoArticulo.DISPONIBLE
    assert _demo("DEMO-EQ-002").estado == EstadoArticulo.PRESTADO
    assert _demo("DEMO-EQ-003").estado == EstadoArticulo.EN_REPARACION
    assert _demo("DEMO-EQ-004").estado == EstadoArticulo.FUERA_DE_SERVICIO
    assert _demo("DEMO-EQ-004").cantidad == 0
    assert _demo("DEMO-EQ-005").estado == EstadoArticulo.PRESTADO

    assert _demo("DEMO-CONS-001").cantidad == 17
    assert _demo("DEMO-CONS-002").cantidad == 10
    assert _demo("DEMO-CONS-002").stock_minimo == 10
    assert _demo("DEMO-CONS-003").cantidad == 2
    assert _demo("DEMO-CONS-003").stock_minimo == 3
    assert _demo("DEMO-CONS-004").estado == EstadoArticulo.DADO_DE_BAJA
    assert _demo("DEMO-CONS-004").cantidad == 0
    assert _demo("DEMO-CONS-005").cantidad == 40

    assert servicio_movimientos.contar_prestamos("pendientes") == 2
    assert servicio_movimientos.contar_prestamos("vencidos") == 1
    assert movimiento_de("DEMO-EQ-002") == 1 + 1  # entrada inicial + préstamo
    assert movimiento_de("DEMO-CONS-004") == 1 + 1  # entrada inicial + baja


def movimiento_de(codigo):
    articulo = _demo(codigo)
    return db.session.scalar(
        db.select(func.count(Movimiento.id)).where(
            Movimiento.articulo_id == articulo.id
        )
    )


def test_seed_demo_es_idempotente(app):
    _admin()
    app.config["ENTORNO"] = "desarrollo"

    primero = _ejecutar(app)
    assert primero.exit_code == 0
    db.session.expire_all()
    articulos = db.session.scalar(db.select(func.count(Articulo.id)))
    movimientos = db.session.scalar(db.select(func.count(Movimiento.id)))

    segundo = _ejecutar(app)

    assert segundo.exit_code == 0, segundo.output
    assert "artículos creados: 0" in segundo.output
    db.session.expire_all()
    assert db.session.scalar(db.select(func.count(Articulo.id))) == articulos
    assert db.session.scalar(db.select(func.count(Movimiento.id))) == movimientos


def test_seed_demo_rechazado_en_produccion(app):
    _admin()
    app.config["ENTORNO"] = "produccion"

    resultado = _ejecutar(app)

    assert resultado.exit_code != 0
    assert "bloqueado" in resultado.output.lower()
    assert "desarrollo" in resultado.output.lower()
    db.session.expire_all()
    assert db.session.scalar(db.select(func.count(Articulo.id))) == 0
    assert db.session.scalar(db.select(func.count(Categoria.id))) == 0


def test_seed_demo_sin_administrador_explica_como_crearlo(app):
    app.config["ENTORNO"] = "desarrollo"

    resultado = _ejecutar(app)

    assert resultado.exit_code != 0
    assert "No existe un administrador activo" in resultado.output
    assert "auth crear-admin" in resultado.output
    db.session.expire_all()
    assert db.session.scalar(db.select(func.count(Articulo.id))) == 0
    assert db.session.scalar(db.select(func.count(Categoria.id))) == 0
