"""Reglas de negocio del módulo de artículos.

La eliminación de artículos es lógica: se conserva el registro y se cambia su
estado a ``EstadoArticulo.DADO_DE_BAJA``. Los listados normales excluyen ese
estado; el filtro de estado permite consultarlos explícitamente.

Los movimientos de inventario pertenecen a otro módulo y no se implementan aquí.
"""
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from extensions import db
from models import Articulo, Categoria, EstadoArticulo, Ubicacion

MSG_CODIGO_DUPLICADO = "Ya existe un artículo con ese código de inventario."
MSG_SERIE_DUPLICADA = "Ya existe un artículo con ese número de serie."
MSG_CATEGORIA_INVALIDA = "Seleccione una categoría activa."
MSG_UBICACION_INVALIDA = "Seleccione una ubicación activa."
MSG_ARTICULO_BAJA = "No se puede editar un artículo dado de baja."

ESTADOS_FORMULARIO = tuple(
    (valor, etiqueta)
    for valor, etiqueta in EstadoArticulo.CHOICES
    if valor != EstadoArticulo.DADO_DE_BAJA
)

ESTADO_CLASES = {
    EstadoArticulo.DISPONIBLE: "success",
    EstadoArticulo.EN_USO: "primary",
    EstadoArticulo.PRESTADO: "info",
    EstadoArticulo.EN_REPARACION: "warning",
    EstadoArticulo.FUERA_DE_SERVICIO: "secondary",
    EstadoArticulo.DADO_DE_BAJA: "dark",
}


class ErrorArticulo(Exception):
    """Regla de negocio incumplida. El mensaje se muestra al usuario."""


def normalizar_codigo(valor):
    return (valor or "").strip()


def normalizar_texto(valor):
    return (valor or "").strip()


def _validar_codigo(codigo):
    if not codigo:
        raise ErrorArticulo("Ingrese el código de inventario.")
    if len(codigo) > 30:
        raise ErrorArticulo("El código de inventario no puede superar los 30 caracteres.")


def validar_codigo(codigo):
    """Devuelve un mensaje de error o None. Usado por los formularios."""
    try:
        _validar_codigo(normalizar_codigo(codigo))
    except ErrorArticulo as error:
        return str(error)
    return None


def _validar_nombre(nombre):
    if not nombre:
        raise ErrorArticulo("Ingrese el nombre del artículo.")
    if len(nombre) > 120:
        raise ErrorArticulo("El nombre no puede superar los 120 caracteres.")


def _validar_serie(numero_serie):
    if numero_serie and len(numero_serie) > 80:
        raise ErrorArticulo("El número de serie no puede superar los 80 caracteres.")


def _validar_entero_no_negativo(valor, etiqueta):
    if valor is None or not isinstance(valor, int) or valor < 0:
        raise ErrorArticulo(f"{etiqueta} debe ser un número entero mayor o igual a 0.")


def codigo_en_uso(codigo, excluir_id=None):
    consulta = db.select(Articulo.id).where(
        func.lower(Articulo.codigo_inventario) == codigo.lower()
    )
    if excluir_id is not None:
        consulta = consulta.where(Articulo.id != excluir_id)
    return db.session.scalar(consulta) is not None


def numero_serie_en_uso(numero_serie, excluir_id=None):
    if not numero_serie:
        return False
    consulta = db.select(Articulo.id).where(
        func.lower(Articulo.numero_serie) == numero_serie.lower()
    )
    if excluir_id is not None:
        consulta = consulta.where(Articulo.id != excluir_id)
    return db.session.scalar(consulta) is not None


def listar_categorias_activas():
    return db.session.scalars(
        db.select(Categoria)
        .where(Categoria.activo.is_(True))
        .order_by(Categoria.nombre, Categoria.id)
    ).all()


def listar_ubicaciones_activas():
    return db.session.scalars(
        db.select(Ubicacion)
        .where(Ubicacion.activo.is_(True))
        .order_by(Ubicacion.nombre, Ubicacion.id)
    ).all()


def listar_categorias_para_filtro():
    return db.session.scalars(
        db.select(Categoria).order_by(Categoria.nombre, Categoria.id)
    ).all()


def listar_ubicaciones_para_filtro():
    return db.session.scalars(
        db.select(Ubicacion).order_by(Ubicacion.nombre, Ubicacion.id)
    ).all()


def _obtener_categoria(categoria_id):
    categoria = db.session.get(Categoria, categoria_id) if categoria_id else None
    if categoria is None or not categoria.activo:
        raise ErrorArticulo(MSG_CATEGORIA_INVALIDA)
    return categoria


def _obtener_ubicacion(ubicacion_id):
    ubicacion = db.session.get(Ubicacion, ubicacion_id) if ubicacion_id else None
    if ubicacion is None or not ubicacion.activo:
        raise ErrorArticulo(MSG_UBICACION_INVALIDA)
    return ubicacion


def _validar_estado(estado):
    if estado not in EstadoArticulo.VALORES or estado == EstadoArticulo.DADO_DE_BAJA:
        raise ErrorArticulo("Seleccione un estado válido.")


def _validar_datos(
    *,
    codigo_inventario,
    nombre,
    categoria_id,
    ubicacion_id,
    estado,
    cantidad,
    stock_minimo,
    numero_serie=None,
    excluir_id=None,
):
    codigo_inventario = normalizar_codigo(codigo_inventario)
    nombre = normalizar_texto(nombre)
    numero_serie = normalizar_texto(numero_serie) or None

    _validar_codigo(codigo_inventario)
    _validar_nombre(nombre)
    _validar_serie(numero_serie)
    _validar_entero_no_negativo(cantidad, "La cantidad")
    _validar_entero_no_negativo(stock_minimo, "El stock mínimo")
    _validar_estado(estado)

    if codigo_en_uso(codigo_inventario, excluir_id=excluir_id):
        raise ErrorArticulo(MSG_CODIGO_DUPLICADO)
    if numero_serie_en_uso(numero_serie, excluir_id=excluir_id):
        raise ErrorArticulo(MSG_SERIE_DUPLICADA)

    categoria = _obtener_categoria(categoria_id)
    ubicacion = _obtener_ubicacion(ubicacion_id)

    return {
        "codigo_inventario": codigo_inventario,
        "nombre": nombre,
        "categoria_id": categoria.id,
        "ubicacion_id": ubicacion.id,
        "estado": estado,
        "cantidad": cantidad,
        "stock_minimo": stock_minimo,
        "numero_serie": numero_serie,
    }


def _guardar():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ErrorArticulo(
            "No se pudo guardar: el código de inventario o el número de serie ya existen."
        )


def consultar_articulos(
    nombre="",
    codigo="",
    categoria_id=None,
    ubicacion_id=None,
    estado="",
):
    """Devuelve un select de artículos listo para paginar.

    Sin filtro de estado se excluyen los artículos dados de baja. Si se indica
    un estado válido, se filtra exactamente por él (incluido ``dado_de_baja``).
    """
    consulta = db.select(Articulo).options(
        joinedload(Articulo.categoria), joinedload(Articulo.ubicacion)
    )
    if nombre:
        consulta = consulta.where(Articulo.nombre.icontains(nombre, autoescape=True))
    if codigo:
        consulta = consulta.where(
            Articulo.codigo_inventario.icontains(codigo, autoescape=True)
        )
    if categoria_id:
        consulta = consulta.where(Articulo.categoria_id == categoria_id)
    if ubicacion_id:
        consulta = consulta.where(Articulo.ubicacion_id == ubicacion_id)
    if estado in EstadoArticulo.VALORES:
        consulta = consulta.where(Articulo.estado == estado)
    else:
        consulta = consulta.where(Articulo.estado != EstadoArticulo.DADO_DE_BAJA)
    return consulta.order_by(Articulo.nombre, Articulo.id)


def crear_articulo(
    *,
    codigo_inventario,
    nombre,
    descripcion=None,
    marca=None,
    modelo=None,
    numero_serie=None,
    categoria_id,
    ubicacion_id,
    estado=EstadoArticulo.DISPONIBLE,
    cantidad=1,
    stock_minimo=0,
    observaciones=None,
):
    datos = _validar_datos(
        codigo_inventario=codigo_inventario,
        nombre=nombre,
        categoria_id=categoria_id,
        ubicacion_id=ubicacion_id,
        estado=estado,
        cantidad=cantidad,
        stock_minimo=stock_minimo,
        numero_serie=numero_serie,
    )
    articulo = Articulo(
        **datos,
        descripcion=normalizar_texto(descripcion) or None,
        marca=normalizar_texto(marca) or None,
        modelo=normalizar_texto(modelo) or None,
        observaciones=normalizar_texto(observaciones) or None,
    )
    db.session.add(articulo)
    _guardar()
    return articulo


def actualizar_articulo(
    articulo,
    *,
    codigo_inventario,
    nombre,
    descripcion=None,
    marca=None,
    modelo=None,
    numero_serie=None,
    categoria_id,
    ubicacion_id,
    estado,
    cantidad,
    stock_minimo,
    observaciones=None,
):
    if articulo.estado == EstadoArticulo.DADO_DE_BAJA:
        raise ErrorArticulo(MSG_ARTICULO_BAJA)

    datos = _validar_datos(
        codigo_inventario=codigo_inventario,
        nombre=nombre,
        categoria_id=categoria_id,
        ubicacion_id=ubicacion_id,
        estado=estado,
        cantidad=cantidad,
        stock_minimo=stock_minimo,
        numero_serie=numero_serie,
        excluir_id=articulo.id,
    )
    for campo, valor in datos.items():
        setattr(articulo, campo, valor)
    articulo.descripcion = normalizar_texto(descripcion) or None
    articulo.marca = normalizar_texto(marca) or None
    articulo.modelo = normalizar_texto(modelo) or None
    articulo.observaciones = normalizar_texto(observaciones) or None
    _guardar()
    return articulo


def eliminar_logicamente(articulo):
    """Marca el artículo como dado de baja sin borrar la fila."""
    if articulo.estado == EstadoArticulo.DADO_DE_BAJA:
        raise ErrorArticulo("El artículo ya está dado de baja.")
    articulo.estado = EstadoArticulo.DADO_DE_BAJA
    _guardar()
    return articulo
