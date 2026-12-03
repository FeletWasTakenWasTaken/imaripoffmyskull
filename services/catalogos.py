"""Reglas de negocio de catálogos: categorías y ubicaciones.

Propietario: módulo de catálogos. Las rutas deben ser delgadas y delegar aquí
las validaciones y la persistencia. La eliminación es lógica: los registros
nunca se borran físicamente; se marcan con ``activo = False``.
"""
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Articulo, Categoria, Ubicacion

MSG_CATEGORIA_DUPLICADA = "Ya existe una categoría con ese nombre."
MSG_UBICACION_DUPLICADA = "Ya existe una ubicación con ese nombre."


class ErrorCatalogo(Exception):
    """Regla de negocio incumplida. El mensaje se muestra al usuario."""


def normalizar_nombre(valor):
    """Quita espacios sobrantes y colapsa espacios internos."""
    return " ".join((valor or "").split())


def _validar_nombre(nombre, maximo, etiqueta):
    if not nombre:
        raise ErrorCatalogo(f"Ingrese el nombre de la {etiqueta}.")
    if len(nombre) > maximo:
        raise ErrorCatalogo(
            f"El nombre de la {etiqueta} no puede superar los {maximo} caracteres."
        )


def _validar_descripcion(descripcion):
    if descripcion and len(descripcion) > 200:
        raise ErrorCatalogo("La descripción no puede superar los 200 caracteres.")


def _nombre_en_uso(modelo, nombre, excluir_id=None):
    """Compara sin distinguir mayúsculas (incluidas las acentuadas).

    SQLite solo pliega ASCII con ``lower()``, así que la comparación final se
    hace en Python con ``casefold()``. Los espacios sobrantes los normalizan
    los servicios antes de llamar aquí. Los catálogos son pequeños y el coste
    es despreciable.
    """
    objetivo = (nombre or "").casefold()
    filas = db.session.execute(db.select(modelo.id, modelo.nombre)).all()
    for id_, existente in filas:
        if excluir_id is not None and id_ == excluir_id:
            continue
        if (existente or "").casefold() == objetivo:
            return True
    return False


def nombre_categoria_en_uso(nombre, excluir_id=None):
    return _nombre_en_uso(Categoria, normalizar_nombre(nombre), excluir_id)


def nombre_ubicacion_en_uso(nombre, excluir_id=None):
    return _nombre_en_uso(Ubicacion, normalizar_nombre(nombre), excluir_id)


def _guardar():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ErrorCatalogo("No se pudo guardar: el nombre ya está en uso.")


def consultar_categorias(q="", estado=""):
    """Devuelve un select de categorías listo para paginar."""
    consulta = db.select(Categoria)
    if q:
        consulta = consulta.where(Categoria.nombre.icontains(q, autoescape=True))
    if estado == "activos":
        consulta = consulta.where(Categoria.activo.is_(True))
    elif estado == "inactivos":
        consulta = consulta.where(Categoria.activo.is_(False))
    return consulta.order_by(Categoria.nombre, Categoria.id)


def consultar_ubicaciones(q="", estado=""):
    """Devuelve un select de ubicaciones listo para paginar."""
    consulta = db.select(Ubicacion)
    if q:
        consulta = consulta.where(Ubicacion.nombre.icontains(q, autoescape=True))
    if estado == "activos":
        consulta = consulta.where(Ubicacion.activo.is_(True))
    elif estado == "inactivos":
        consulta = consulta.where(Ubicacion.activo.is_(False))
    return consulta.order_by(Ubicacion.nombre, Ubicacion.id)


def contar_articulos_por_categoria():
    """Devuelve {categoria_id: cantidad_de_articulos}."""
    filas = db.session.execute(
        db.select(Articulo.categoria_id, func.count(Articulo.id))
        .group_by(Articulo.categoria_id)
    ).all()
    return {categoria_id: total for categoria_id, total in filas}


def contar_articulos_por_ubicacion():
    """Devuelve {ubicacion_id: cantidad_de_articulos}."""
    filas = db.session.execute(
        db.select(Articulo.ubicacion_id, func.count(Articulo.id))
        .group_by(Articulo.ubicacion_id)
    ).all()
    return {ubicacion_id: total for ubicacion_id, total in filas}


def contar_articulos_de_categoria(categoria_id):
    return db.session.scalar(
        db.select(func.count(Articulo.id)).where(Articulo.categoria_id == categoria_id)
    ) or 0


def contar_articulos_de_ubicacion(ubicacion_id):
    return db.session.scalar(
        db.select(func.count(Articulo.id)).where(Articulo.ubicacion_id == ubicacion_id)
    ) or 0


def crear_categoria(nombre, descripcion=None):
    nombre = normalizar_nombre(nombre)
    descripcion = (descripcion or "").strip() or None
    _validar_nombre(nombre, 80, "categoría")
    _validar_descripcion(descripcion)
    if nombre_categoria_en_uso(nombre):
        raise ErrorCatalogo(MSG_CATEGORIA_DUPLICADA)
    categoria = Categoria(nombre=nombre, descripcion=descripcion, activo=True)
    db.session.add(categoria)
    _guardar()
    return categoria


def actualizar_categoria(categoria, nombre, descripcion=None):
    nombre = normalizar_nombre(nombre)
    descripcion = (descripcion or "").strip() or None
    _validar_nombre(nombre, 80, "categoría")
    _validar_descripcion(descripcion)
    if nombre_categoria_en_uso(nombre, excluir_id=categoria.id):
        raise ErrorCatalogo(MSG_CATEGORIA_DUPLICADA)
    categoria.nombre = nombre
    categoria.descripcion = descripcion
    _guardar()
    return categoria


def cambiar_activo_categoria(categoria, activo):
    """Eliminación/restauración lógica de una categoría."""
    categoria.activo = bool(activo)
    _guardar()
    return categoria


def crear_ubicacion(nombre, descripcion=None):
    nombre = normalizar_nombre(nombre)
    descripcion = (descripcion or "").strip() or None
    _validar_nombre(nombre, 100, "ubicación")
    _validar_descripcion(descripcion)
    if nombre_ubicacion_en_uso(nombre):
        raise ErrorCatalogo(MSG_UBICACION_DUPLICADA)
    ubicacion = Ubicacion(nombre=nombre, descripcion=descripcion, activo=True)
    db.session.add(ubicacion)
    _guardar()
    return ubicacion


def actualizar_ubicacion(ubicacion, nombre, descripcion=None):
    nombre = normalizar_nombre(nombre)
    descripcion = (descripcion or "").strip() or None
    _validar_nombre(nombre, 100, "ubicación")
    _validar_descripcion(descripcion)
    if nombre_ubicacion_en_uso(nombre, excluir_id=ubicacion.id):
        raise ErrorCatalogo(MSG_UBICACION_DUPLICADA)
    ubicacion.nombre = nombre
    ubicacion.descripcion = descripcion
    _guardar()
    return ubicacion


def cambiar_activo_ubicacion(ubicacion, activo):
    """Eliminación/restauración lógica de una ubicación."""
    ubicacion.activo = bool(activo)
    _guardar()
    return ubicacion
