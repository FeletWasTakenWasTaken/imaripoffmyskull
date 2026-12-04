"""Pruebas de humo de la arquitectura base. No testean funcionalidades de negocio."""
import pytest
from sqlalchemy.exc import IntegrityError

from comandos import sembrar_roles
from extensions import db
from models import (
    Articulo, Categoria, EstadoArticulo, Movimiento, Rol, RolCodigo,
    TipoMovimiento, Ubicacion, Usuario,
)


def _base():
    rol = db.session.scalar(db.select(Rol).filter_by(codigo=RolCodigo.ENCARGADO))
    u = Usuario(nombre="Ana", email="ana@lab.test", username="ana", rol_id=rol.id)
    u.set_password("secreta123")
    cat, ub1, ub2 = Categoria(nombre="Notebooks"), Ubicacion(nombre="Lab 1"), Ubicacion(nombre="Depósito")
    db.session.add_all([u, cat, ub1, ub2])
    db.session.commit()
    art = Articulo(codigo_inventario="LAB-0001", nombre="Notebook", categoria_id=cat.id, ubicacion_id=ub1.id)
    db.session.add(art)
    db.session.commit()
    return u, art, ub1, ub2


def test_factory_y_blueprints(app, client):
    assert app.config["TESTING"]
    assert set(app.blueprints) == {
        "main", "auth", "usuarios", "catalogos", "articulos", "movimientos", "informes"
    }
    assert client.get("/salud").json == {"estado": "ok"}
    assert client.get("/no-existe").status_code == 404


def test_una_sola_metadata_con_seis_tablas(app):
    assert set(db.metadata.tables) == {
        "roles", "usuarios", "categorias", "ubicaciones", "articulos", "movimientos"
    }


def test_roles_sembrados_e_idempotentes(app):
    assert db.session.query(Rol).count() == 4
    assert sembrar_roles() == 0


def test_usuario_password_rol_y_activo(app):
    u, *_ = _base()
    assert u.check_password("secreta123") and not u.check_password("otra")
    assert u.password_hash != "secreta123"
    assert u.rol.nombre == "Encargado de laboratorio" and u.tiene_rol(RolCodigo.ENCARGADO)
    assert u.is_active
    u.activo = False
    assert not u.is_active


def test_user_loader_rechaza_inactivos(app):
    from models.usuario import cargar_usuario
    u, *_ = _base()
    assert cargar_usuario(u.id) is u
    u.activo = False
    db.session.commit()
    assert cargar_usuario(u.id) is None


def test_relaciones(app):
    u, art, ub1, ub2 = _base()
    mov = Movimiento(
        articulo_id=art.id, usuario_id=u.id, tipo=TipoMovimiento.TRASLADO,
        ubicacion_origen_id=ub1.id, ubicacion_destino_id=ub2.id,
    )
    db.session.add(mov)
    db.session.commit()
    assert art.movimientos == [mov] and u.movimientos == [mov]
    assert mov.ubicacion_origen is ub1 and mov.ubicacion_destino is ub2
    assert ub1.movimientos_origen == [mov] and ub2.movimientos_destino == [mov]
    assert art.estado == EstadoArticulo.DISPONIBLE and art.cantidad == 1


@pytest.mark.parametrize("cambios", [
    {"estado": "roto"}, {"cantidad": -1}, {"stock_minimo": -1},
])
def test_restricciones_articulo(app, cambios):
    _, art, *_ = _base()
    for campo, valor in cambios.items():
        setattr(art, campo, valor)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_restricciones_movimiento(app):
    u, art, ub1, _ = _base()
    malos = [
        dict(tipo="regalo"),
        dict(tipo=TipoMovimiento.ENTRADA, cantidad=0),
        dict(tipo=TipoMovimiento.TRASLADO, ubicacion_origen_id=ub1.id, ubicacion_destino_id=ub1.id),
        dict(tipo=TipoMovimiento.BAJA, estado_nuevo="inexistente"),
    ]
    for datos in malos:
        db.session.add(Movimiento(articulo_id=art.id, usuario_id=u.id, **datos))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_claves_foraneas_activas_en_sqlite(app):
    db.session.add(Usuario(nombre="X", email="x@x.test", username="x", password_hash="h", rol_id=999))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_unicidad(app):
    _base()
    db.session.add(Categoria(nombre="Notebooks"))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_nombre_visible_rol_consulta(app):
    rol = db.session.scalar(db.select(Rol).filter_by(codigo=RolCodigo.CONSULTA))
    assert rol.codigo == "consulta_docente" and rol.nombre == "Consulta / Docente"


def test_reset_db_bloqueado_en_produccion(app):
    app.config["ENTORNO"] = "produccion"
    resultado = app.test_cli_runner().invoke(args=["reset-db"], input="y\n")
    assert resultado.exit_code != 0
    assert "bloqueado" in resultado.output
    assert db.session.query(Rol).count() == 4  # nada se borró


def test_reset_db_permitido_en_desarrollo(app):
    app.config["ENTORNO"] = "desarrollo"
    resultado = app.test_cli_runner().invoke(args=["reset-db"], input="y\n")
    assert resultado.exit_code == 0
    assert db.session.query(Rol).count() == 4
