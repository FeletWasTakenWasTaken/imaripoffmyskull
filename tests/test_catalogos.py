"""Pruebas del módulo de catálogos: categorías y ubicaciones."""
import pytest

from extensions import db
from helpers_auth import crear_usuario_prueba, iniciar_sesion, texto
from models import Articulo, Categoria, RolCodigo, Ubicacion


@pytest.fixture
def admin(client):
    usuario = crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    return usuario


def _categoria(nombre="Notebooks", activo=True, descripcion=None):
    categoria = Categoria(nombre=nombre, activo=activo, descripcion=descripcion)
    db.session.add(categoria)
    db.session.commit()
    return categoria


def _ubicacion(nombre="Laboratorio 1", activo=True, descripcion=None):
    ubicacion = Ubicacion(nombre=nombre, activo=activo, descripcion=descripcion)
    db.session.add(ubicacion)
    db.session.commit()
    return ubicacion


def _articulo(categoria, ubicacion, codigo="LAB-0001", nombre="Notebook"):
    articulo = Articulo(
        codigo_inventario=codigo,
        nombre=nombre,
        categoria_id=categoria.id,
        ubicacion_id=ubicacion.id,
    )
    db.session.add(articulo)
    db.session.commit()
    return articulo


def _recargar(modelo, id_):
    db.session.expire_all()
    return db.session.get(modelo, id_)


# ------------------------------------------------------------------ acceso
def test_catalogos_requieren_sesion(client):
    assert client.get("/catalogos/categorias/").status_code == 302
    assert client.get("/catalogos/ubicaciones/").status_code == 302


@pytest.mark.parametrize("rol", RolCodigo.TODOS)
def test_todos_los_roles_pueden_consultar_catalogos(client, rol):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")

    assert client.get("/catalogos/categorias/").status_code == 200
    assert client.get("/catalogos/ubicaciones/").status_code == 200


@pytest.mark.parametrize(
    "rol, permitido",
    [
        (RolCodigo.ADMINISTRADOR, True),
        (RolCodigo.ENCARGADO, True),
        (RolCodigo.TECNICO, False),
        (RolCodigo.CONSULTA, False),
    ],
)
def test_solo_gestion_crea_categorias(client, rol, permitido):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")

    respuesta = client.post(
        "/catalogos/categorias/nueva",
        data={"nombre": "Redes", "descripcion": "Equipos de red"},
    )
    assert respuesta.status_code == (302 if permitido else 403)
    db.session.expire_all()
    assert (db.session.scalar(db.select(Categoria).filter_by(nombre="Redes")) is not None) is permitido


@pytest.mark.parametrize(
    "rol, permitido",
    [
        (RolCodigo.ADMINISTRADOR, True),
        (RolCodigo.ENCARGADO, True),
        (RolCodigo.TECNICO, False),
        (RolCodigo.CONSULTA, False),
    ],
)
def test_solo_gestion_crea_ubicaciones(client, rol, permitido):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")

    respuesta = client.post(
        "/catalogos/ubicaciones/nueva",
        data={"nombre": "Depósito", "descripcion": "Depósito general"},
    )
    assert respuesta.status_code == (302 if permitido else 403)
    db.session.expire_all()
    assert (db.session.scalar(db.select(Ubicacion).filter_by(nombre="Depósito")) is not None) is permitido


# --------------------------------------------------------------- categorías
def test_crear_categoria(client, admin):
    respuesta = client.post(
        "/catalogos/categorias/nueva",
        data={"nombre": "  Redes  ", "descripcion": "Equipos de red"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "creada correctamente" in texto(respuesta)

    db.session.expire_all()
    categoria = db.session.scalar(db.select(Categoria).filter_by(nombre="Redes"))
    assert categoria is not None and categoria.activo and categoria.descripcion == "Equipos de red"


def test_categoria_duplicada_sin_distinguir_mayusculas(client, admin):
    _categoria("Notebooks")

    respuesta = client.post(
        "/catalogos/categorias/nueva",
        data={"nombre": "  NOTEBOOKS  ", "descripcion": ""},
    )
    assert respuesta.status_code == 200
    assert "Ya existe una categoría" in texto(respuesta)
    db.session.expire_all()
    assert db.session.query(Categoria).count() == 1


def test_editar_categoria(client, admin):
    categoria = _categoria("Notebooks")

    respuesta = client.post(
        f"/catalogos/categorias/{categoria.id}/editar",
        data={"nombre": "Computadoras portátiles", "descripcion": "Equipos móviles"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "actualizada correctamente" in texto(respuesta)

    categoria = _recargar(Categoria, categoria.id)
    assert categoria.nombre == "Computadoras portátiles"
    assert categoria.descripcion == "Equipos móviles"


def test_desactivar_categoria_es_logica_y_conserva_articulos(client, admin):
    categoria = _categoria("Notebooks")
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion)

    respuesta = client.post(
        f"/catalogos/categorias/{categoria.id}/desactivar", follow_redirects=True
    )
    assert respuesta.status_code == 200
    assert "desactivada" in texto(respuesta)

    categoria = _recargar(Categoria, categoria.id)
    articulo = _recargar(Articulo, articulo.id)
    assert categoria.activo is False
    assert articulo is not None and articulo.categoria_id == categoria.id
    assert "Inactiva" in texto(client.get("/catalogos/categorias/"))


def test_activar_categoria(client, admin):
    categoria = _categoria("Notebooks", activo=False)

    respuesta = client.post(
        f"/catalogos/categorias/{categoria.id}/activar", follow_redirects=True
    )
    assert respuesta.status_code == 200
    assert "activada correctamente" in texto(respuesta)
    assert _recargar(Categoria, categoria.id).activo is True


def test_categoria_inexistente_da_404(client, admin):
    assert client.get("/catalogos/categorias/9999/editar").status_code == 404


# --------------------------------------------------------------- ubicaciones
def test_crear_ubicacion(client, admin):
    respuesta = client.post(
        "/catalogos/ubicaciones/nueva",
        data={"nombre": "  Laboratorio 2  ", "descripcion": "Planta alta"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "creada correctamente" in texto(respuesta)

    db.session.expire_all()
    ubicacion = db.session.scalar(db.select(Ubicacion).filter_by(nombre="Laboratorio 2"))
    assert ubicacion is not None and ubicacion.activo and ubicacion.descripcion == "Planta alta"


def test_ubicacion_duplicada_sin_distinguir_mayusculas(client, admin):
    _ubicacion("Depósito")

    respuesta = client.post(
        "/catalogos/ubicaciones/nueva",
        data={"nombre": "  DEPÓSITO  ", "descripcion": ""},
    )
    assert respuesta.status_code == 200
    assert "Ya existe una ubicación" in texto(respuesta)
    db.session.expire_all()
    assert db.session.query(Ubicacion).count() == 1


def test_editar_ubicacion(client, admin):
    ubicacion = _ubicacion("Laboratorio 1")

    respuesta = client.post(
        f"/catalogos/ubicaciones/{ubicacion.id}/editar",
        data={"nombre": "Laboratorio de redes", "descripcion": "Nuevo nombre"},
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "actualizada correctamente" in texto(respuesta)

    ubicacion = _recargar(Ubicacion, ubicacion.id)
    assert ubicacion.nombre == "Laboratorio de redes"
    assert ubicacion.descripcion == "Nuevo nombre"


def test_desactivar_ubicacion_es_logica_y_conserva_articulos(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion)

    respuesta = client.post(
        f"/catalogos/ubicaciones/{ubicacion.id}/desactivar", follow_redirects=True
    )
    assert respuesta.status_code == 200
    assert "desactivada" in texto(respuesta)

    ubicacion = _recargar(Ubicacion, ubicacion.id)
    articulo = _recargar(Articulo, articulo.id)
    assert ubicacion.activo is False
    assert articulo is not None and articulo.ubicacion_id == ubicacion.id
    assert "Inactiva" in texto(client.get("/catalogos/ubicaciones/"))


def test_activar_ubicacion(client, admin):
    ubicacion = _ubicacion("Depósito", activo=False)

    respuesta = client.post(
        f"/catalogos/ubicaciones/{ubicacion.id}/activar", follow_redirects=True
    )
    assert respuesta.status_code == 200
    assert "activada correctamente" in texto(respuesta)
    assert _recargar(Ubicacion, ubicacion.id).activo is True


def test_ubicacion_inexistente_da_404(client, admin):
    assert client.get("/catalogos/ubicaciones/9999/editar").status_code == 404
