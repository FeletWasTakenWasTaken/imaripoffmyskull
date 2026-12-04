"""Reglas de negocio del módulo de artículos.

CA-015: la cantidad, el estado y la ubicación dejaron de ser editables desde el
CRUD. Sólo los movimientos de inventario pueden cambiarlos. El alta sí fija la
cantidad inicial y la ubicación, y registra la entrada inicial en la misma
transacción. La baja definitiva también se delega al módulo de movimientos.

Los listados normales excluyen los artículos dados de baja; el filtro de estado
permite consultarlos explícitamente.
"""
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from extensions import db
from models import (
    Articulo,
    Categoria,
    EstadoArticulo,
    TipoArticulo,
    Ubicacion,
)
from services import movimientos as servicio_movimientos

MSG_CODIGO_DUPLICADO = "Ya existe un artículo con ese código de inventario."
MSG_SERIE_DUPLICADA = "Ya existe un artículo con ese número de serie."
MSG_CATEGORIA_INVALIDA = "Seleccione una categoría activa."
MSG_UBICACION_INVALIDA = "Seleccione una ubicación activa."
MSG_ARTICULO_BAJA = "No se puede editar un artículo dado de baja."
MSG_TIPO_INVALIDO = "Seleccione un tipo de artículo válido."
MSG_CANTIDAD_EQUIPO = (
    "Un equipo individual debe registrarse con cantidad 0 o 1. "
    "La cantidad 0 sólo representa un equipo sin existencias."
)
MSG_USUARIO_INICIAL = (
    "No se pudo identificar al usuario que registra la entrada inicial."
)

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


def _validar_tipo_articulo(tipo_articulo):
    if tipo_articulo not in TipoArticulo.VALORES:
        raise ErrorArticulo(MSG_TIPO_INVALIDO)
    return tipo_articulo


def _validar_cantidad_inicial(tipo_articulo, cantidad):
    if cantidad is None:
        cantidad = 1 if tipo_articulo == TipoArticulo.EQUIPO else 0
    _validar_entero_no_negativo(cantidad, "La cantidad inicial")
    if tipo_articulo == TipoArticulo.EQUIPO and cantidad not in (0, 1):
        raise ErrorArticulo(MSG_CANTIDAD_EQUIPO)
    return cantidad


def _validar_datos(
    *,
    codigo_inventario,
    nombre,
    categoria_id,
    ubicacion_id=None,
    tipo_articulo=TipoArticulo.EQUIPO,
    cantidad=None,
    stock_minimo=0,
    numero_serie=None,
    excluir_id=None,
    validar_ubicacion=True,
):
    codigo_inventario = normalizar_codigo(codigo_inventario)
    nombre = normalizar_texto(nombre)
    numero_serie = normalizar_texto(numero_serie) or None
    tipo_articulo = _validar_tipo_articulo(tipo_articulo)

    _validar_codigo(codigo_inventario)
    _validar_nombre(nombre)
    _validar_serie(numero_serie)
    _validar_entero_no_negativo(stock_minimo, "El stock mínimo")
    if cantidad is not None:
        _validar_entero_no_negativo(cantidad, "La cantidad")

    if codigo_en_uso(codigo_inventario, excluir_id=excluir_id):
        raise ErrorArticulo(MSG_CODIGO_DUPLICADO)
    if numero_serie_en_uso(numero_serie, excluir_id=excluir_id):
        raise ErrorArticulo(MSG_SERIE_DUPLICADA)

    categoria = _obtener_categoria(categoria_id)
    ubicacion = (
        _obtener_ubicacion(ubicacion_id) if validar_ubicacion else None
    )

    return {
        "codigo_inventario": codigo_inventario,
        "nombre": nombre,
        "categoria_id": categoria.id,
        "tipo_articulo": tipo_articulo,
        "stock_minimo": stock_minimo,
        "numero_serie": numero_serie,
        **({"ubicacion_id": ubicacion.id, "cantidad": cantidad} if validar_ubicacion else {}),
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
    tipo_articulo=TipoArticulo.EQUIPO,
    cantidad=1,
    stock_minimo=0,
    observaciones=None,
    usuario=None,
):
    """Crea el artículo y, si tiene existencias iniciales, su entrada inicial.

    La fila del artículo y el movimiento se confirman juntos: si el movimiento
    falla, la transacción revierte y no queda un artículo con stock sin respaldo
    histórico (CA-015).
    """
    tipo = _validar_tipo_articulo(tipo_articulo)
    cantidad_inicial = _validar_cantidad_inicial(tipo, cantidad)
    datos = _validar_datos(
        codigo_inventario=codigo_inventario,
        nombre=nombre,
        categoria_id=categoria_id,
        ubicacion_id=ubicacion_id,
        tipo_articulo=tipo,
        cantidad=cantidad_inicial,
        stock_minimo=stock_minimo,
        numero_serie=numero_serie,
    )
    if cantidad_inicial > 0 and usuario is None:
        raise ErrorArticulo(MSG_USUARIO_INICIAL)

    # La cantidad real la fija la entrada inicial, dentro de la transacción.
    datos.pop("cantidad", None)
    articulo = Articulo(
        **datos,
        cantidad=0,
        estado=EstadoArticulo.FUERA_DE_SERVICIO,
        descripcion=normalizar_texto(descripcion) or None,
        marca=normalizar_texto(marca) or None,
        modelo=normalizar_texto(modelo) or None,
        observaciones=normalizar_texto(observaciones) or None,
    )
    db.session.add(articulo)
    try:
        db.session.flush()
        if cantidad_inicial > 0:
            servicio_movimientos.registrar_entrada(
                articulo=articulo,
                usuario=usuario,
                cantidad=cantidad_inicial,
                observaciones="Entrada inicial registrada al crear el artículo.",
                confirmar=False,
            )
        db.session.commit()
    except servicio_movimientos.ErrorMovimiento as error:
        db.session.rollback()
        raise ErrorArticulo(str(error)) from error
    except IntegrityError as error:
        db.session.rollback()
        raise ErrorArticulo(
            "No se pudo guardar: el código de inventario o el número de serie ya existen."
        ) from error
    except Exception:
        db.session.rollback()
        raise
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
    stock_minimo,
    observaciones=None,
):
    """Actualiza sólo datos descriptivos.

    Cantidad, estado, ubicación y tipo quedan fuera: son responsabilidad del
    módulo de movimientos (CA-015). Aunque una ruta envíe esos campos, aquí se
    ignoran deliberadamente.
    """
    if articulo.estado == EstadoArticulo.DADO_DE_BAJA:
        raise ErrorArticulo(MSG_ARTICULO_BAJA)

    datos = _validar_datos(
        codigo_inventario=codigo_inventario,
        nombre=nombre,
        categoria_id=categoria_id,
        tipo_articulo=articulo.tipo_articulo,
        stock_minimo=stock_minimo,
        numero_serie=numero_serie,
        excluir_id=articulo.id,
        validar_ubicacion=False,
    )
    articulo.codigo_inventario = datos["codigo_inventario"]
    articulo.nombre = datos["nombre"]
    articulo.categoria_id = datos["categoria_id"]
    articulo.stock_minimo = datos["stock_minimo"]
    articulo.numero_serie = datos["numero_serie"]
    articulo.descripcion = normalizar_texto(descripcion) or None
    articulo.marca = normalizar_texto(marca) or None
    articulo.modelo = normalizar_texto(modelo) or None
    articulo.observaciones = normalizar_texto(observaciones) or None
    _guardar()
    return articulo


def eliminar_logicamente(articulo, usuario=None, motivo=None):
    """Baja definitiva delegada al módulo de movimientos (con historial)."""
    if usuario is None:
        raise ErrorArticulo(
            "No se pudo identificar al usuario que registra la baja."
        )
    cantidad = articulo.cantidad if articulo.es_consumible else None
    try:
        return servicio_movimientos.registrar_baja(
            articulo=articulo,
            usuario=usuario,
            cantidad=cantidad,
            motivo=motivo
            or "Baja registrada desde el módulo de artículos.",
        )
    except servicio_movimientos.ErrorMovimiento as error:
        raise ErrorArticulo(str(error)) from error
