"""Reglas de negocio del módulo de movimientos de inventario.

Toda operación modifica el artículo y registra su movimiento en **la misma
transacción**. Las rutas no aplican reglas: sólo delegan aquí.

Concurrencia (CA-010)
---------------------
SQLite no implementa bloqueo de filas: ``with_for_update()`` se ignora. Por eso
las transiciones críticas se hacen con UPDATE condicionales
(``UPDATE ... WHERE id = ? AND estado = ? AND cantidad >= ?``) y se comprueba
``rowcount``. SQLite serializa las escrituras, así que una segunda operación
que leyó el estado anterior no puede colarse: su UPDATE no encuentra la fila
esperada y la transacción se revierte. Ver documentación del módulo.
"""
from contextlib import contextmanager
from datetime import date, datetime, time, timezone

from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from extensions import db
from models import (
    Articulo,
    EstadoArticulo,
    Movimiento,
    TipoArticulo,
    TipoMovimiento,
    Ubicacion,
    Usuario,
)
from models.base import ahora_utc

MSG_ARTICULO_INEXISTENTE = "El artículo indicado no existe."
MSG_ARTICULO_BAJA = "El artículo ya está dado de baja; no se puede operar sobre él."
MSG_CANTIDAD_POSITIVA = "La cantidad debe ser un número entero mayor que cero."
MSG_SIN_STOCK = "No hay existencias suficientes para realizar la operación."
MSG_EQUIPO_PARTICULAR = "La operación indicada sólo aplica a equipos individuales."
MSG_CONSUMIBLE_PARTICULAR = "La operación indicada sólo aplica a consumibles."
MSG_EQUIPO_CANTIDAD = "Un equipo individual debe tener cantidad 1 mientras esté operativo."
MSG_EQUIPO_DUPLICADO = (
    "El equipo ya tiene registrada su existencia individual. "
    "No se puede duplicar el stock inicial."
)
MSG_UBICACION_INEXISTENTE = "La ubicación indicada no existe."
MSG_UBICACION_INACTIVA = "La ubicación indicada está inactiva."
MSG_UBICACION_MISMA = "La ubicación de origen y la de destino deben ser diferentes."
MSG_UBICACION_ORIGEN = "La ubicación de origen no coincide con la ubicación actual del artículo."
MSG_PRESTAMO_PENDIENTE = "El equipo ya tiene un préstamo pendiente."
MSG_SIN_PRESTAMO = "No existe un préstamo pendiente para ese artículo."
MSG_DEVOLUCION_DUPLICADA = "Ese préstamo ya fue devuelto."
MSG_REPARACION_PENDIENTE = "El equipo ya está en reparación."
MSG_SIN_REPARACION = "No existe un envío a reparación pendiente para ese equipo."
MSG_RETORNO_DUPLICADO = "Ese envío a reparación ya fue cerrado."
MSG_FECHA_ESPERADA = "Indique una fecha esperada de devolución válida."
MSG_FECHA_ESPERADA_ANTERIOR = (
    "La fecha esperada de devolución no puede ser anterior a la fecha del préstamo."
)
MSG_FECHA_RETORNO_ANTERIOR = "La fecha de cierre no puede ser anterior al movimiento de origen."
MSG_RESPONSABLE = "Indique la persona responsable que recibe o devuelve el equipo."
MSG_ESTADO_NO_DISPONIBLE = "El artículo no está disponible para esa operación."
MSG_EQUIPO_NO_DISPONIBLE = "El equipo no está disponible: puede estar prestado, en reparación o dado de baja."
MSG_RESULTADO_INVALIDO = "Seleccione un resultado válido para el retorno de reparación."
MSG_YA_BAJA = "El artículo ya está dado de baja."
MSG_BAJA_PRESTADO = "No se puede dar de baja un equipo prestado."
MSG_BAJA_REPARACION = "No se puede dar de baja un equipo en reparación."


class ErrorMovimiento(Exception):
    """Regla de negocio incumplida. El mensaje se muestra al usuario."""


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def normalizar_texto(valor):
    return (valor or "").strip()


def normalizar_fecha(valor, por_defecto=None):
    """Convierte date/datetime a datetime UTC. Las fechas de formulario son date."""
    if valor is None or valor == "":
        valor = por_defecto or ahora_utc()
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            return valor.replace(tzinfo=timezone.utc)
        return valor.astimezone(timezone.utc)
    if isinstance(valor, date):
        return datetime.combine(valor, time.min, tzinfo=timezone.utc)
    raise ErrorMovimiento("La fecha indicada no es válida.")


def inicio_del_dia(valor):
    fecha = normalizar_fecha(valor)
    return datetime.combine(fecha.date(), time.min, tzinfo=timezone.utc)


def fin_del_dia_exclusivo(valor):
    fecha = normalizar_fecha(valor)
    return datetime.combine(fecha.date(), time.max, tzinfo=timezone.utc)


def hoy_utc():
    return ahora_utc().date()


def parsear_fecha_filtro(valor):
    """Devuelve date o None. Los filtros inválidos se ignoran."""
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _validar_cantidad(cantidad, etiqueta="La cantidad"):
    if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad <= 0:
        raise ErrorMovimiento(f"{etiqueta} debe ser un número entero mayor que cero.")
    return cantidad


def _validar_articulo(articulo):
    if articulo is None or not getattr(articulo, "id", None):
        raise ErrorMovimiento(MSG_ARTICULO_INEXISTENTE)
    if articulo.estado == EstadoArticulo.DADO_DE_BAJA:
        raise ErrorMovimiento(MSG_ARTICULO_BAJA)


def _validar_usuario(usuario):
    if usuario is None or not getattr(usuario, "id", None):
        raise ErrorMovimiento("No se pudo identificar al usuario que registra el movimiento.")
    return usuario


def _validar_equipo(articulo):
    if not articulo.es_equipo:
        raise ErrorMovimiento(MSG_EQUIPO_PARTICULAR)


def _validar_consumible(articulo):
    if not articulo.es_consumible:
        raise ErrorMovimiento(MSG_CONSUMIBLE_PARTICULAR)


def _validar_ubicacion_activa(ubicacion):
    if ubicacion is None:
        raise ErrorMovimiento(MSG_UBICACION_INEXISTENTE)
    if not ubicacion.activo:
        raise ErrorMovimiento(MSG_UBICACION_INACTIVA)
    return ubicacion


def _actualizar_articulo(articulo, condiciones, valores, mensaje):
    """UPDATE condicional. Devuelve sólo si la fila seguía cumpliendo las guardas."""
    resultado = db.session.execute(
        update(Articulo)
        .where(Articulo.id == articulo.id, *condiciones)
        .values(**valores)
        .execution_options(synchronize_session=False)
    )
    if resultado.rowcount != 1:
        raise ErrorMovimiento(mensaje)
    db.session.expire(articulo)


def _crear_movimiento(
    *,
    articulo,
    usuario,
    tipo,
    cantidad,
    fecha,
    estado_anterior=None,
    estado_nuevo=None,
    ubicacion_origen_id=None,
    ubicacion_destino_id=None,
    responsable=None,
    observaciones=None,
    movimiento_origen_id=None,
    fecha_esperada_devolucion=None,
):
    movimiento = Movimiento(
        articulo_id=articulo.id,
        usuario_id=usuario.id,
        tipo=tipo,
        cantidad=cantidad,
        fecha=fecha,
        estado_anterior=estado_anterior,
        estado_nuevo=estado_nuevo,
        ubicacion_origen_id=ubicacion_origen_id,
        ubicacion_destino_id=ubicacion_destino_id,
        responsable=normalizar_texto(responsable) or None,
        observaciones=normalizar_texto(observaciones) or None,
        movimiento_origen_id=movimiento_origen_id,
        fecha_esperada_devolucion=fecha_esperada_devolucion,
    )
    db.session.add(movimiento)
    db.session.flush()
    return movimiento


@contextmanager
def _transaccion(confirmar):
    try:
        yield
    except IntegrityError as error:
        if confirmar:
            db.session.rollback()
        raise ErrorMovimiento(
            "No se pudo guardar el movimiento; no se modificó el inventario."
        ) from error
    except Exception:
        if confirmar:
            db.session.rollback()
        raise
    if confirmar:
        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            raise ErrorMovimiento(
                "No se pudo guardar el movimiento; no se modificó el inventario."
            ) from error


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------
def consultar_movimientos(
    *,
    q="",
    tipo="",
    usuario_id=None,
    articulo_id=None,
    desde=None,
    hasta=None,
):
    consulta = db.select(Movimiento).options(
        joinedload(Movimiento.articulo),
        joinedload(Movimiento.usuario),
        joinedload(Movimiento.ubicacion_origen),
        joinedload(Movimiento.ubicacion_destino),
        joinedload(Movimiento.movimiento_origen),
    )
    if q:
        consulta = consulta.join(Movimiento.articulo).where(
            db.or_(
                Articulo.nombre.icontains(q, autoescape=True),
                Articulo.codigo_inventario.icontains(q, autoescape=True),
            )
        )
    if tipo in TipoMovimiento.VALORES:
        consulta = consulta.where(Movimiento.tipo == tipo)
    if usuario_id:
        consulta = consulta.where(Movimiento.usuario_id == usuario_id)
    if articulo_id:
        consulta = consulta.where(Movimiento.articulo_id == articulo_id)
    if desde:
        consulta = consulta.where(Movimiento.fecha >= inicio_del_dia(desde))
    if hasta:
        consulta = consulta.where(Movimiento.fecha <= fin_del_dia_exclusivo(hasta))
    return consulta.order_by(Movimiento.fecha.desc(), Movimiento.id.desc())


def listar_usuarios():
    return db.session.scalars(
        db.select(Usuario).order_by(Usuario.nombre, Usuario.id)
    ).all()


def listar_articulos_para_movimiento():
    return db.session.scalars(
        db.select(Articulo)
        .where(Articulo.estado != EstadoArticulo.DADO_DE_BAJA)
        .order_by(Articulo.codigo_inventario, Articulo.id)
    ).all()


def listar_ubicaciones_activas():
    return db.session.scalars(
        db.select(Ubicacion)
        .where(Ubicacion.activo.is_(True))
        .order_by(Ubicacion.nombre, Ubicacion.id)
    ).all()


def _ids_con_retorno():
    return db.select(Movimiento.movimiento_origen_id).where(
        Movimiento.movimiento_origen_id.is_not(None)
    )


def consultar_prestamos(estado="pendientes", q=""):
    """Select de préstamos: pendientes, vencidos o devueltos."""
    consulta = db.select(Movimiento).options(
        joinedload(Movimiento.articulo),
        joinedload(Movimiento.usuario),
        joinedload(Movimiento.movimiento_retorno),
    ).where(Movimiento.tipo == TipoMovimiento.PRESTAMO)

    retornos = _ids_con_retorno()
    if estado == "devueltos":
        consulta = consulta.where(Movimiento.id.in_(retornos))
    else:
        consulta = consulta.where(Movimiento.id.not_in(retornos))

    if estado == "vencidos":
        consulta = consulta.where(
            Movimiento.fecha_esperada_devolucion < inicio_del_dia(hoy_utc())
        )
    if q:
        consulta = consulta.join(Movimiento.articulo).where(
            db.or_(
                Articulo.nombre.icontains(q, autoescape=True),
                Articulo.codigo_inventario.icontains(q, autoescape=True),
            )
        )
    if estado == "devueltos":
        return consulta.order_by(Movimiento.fecha.desc(), Movimiento.id.desc())
    return consulta.order_by(Movimiento.fecha_esperada_devolucion, Movimiento.fecha)


def prestamos_pendientes():
    return db.session.scalars(
        consultar_prestamos("pendientes")
    ).all()


def contar_prestamos(estado="pendientes"):
    """Cuenta préstamos reutilizando exactamente los filtros del listado."""
    consulta = consultar_prestamos(estado).order_by(None)
    subconsulta = consulta.with_only_columns(Movimiento.id).subquery()
    return db.session.scalar(
        db.select(func.count()).select_from(subconsulta)
    ) or 0


def reparaciones_pendientes():
    retornos = _ids_con_retorno()
    return db.session.scalars(
        db.select(Movimiento)
        .options(joinedload(Movimiento.articulo))
        .where(
            Movimiento.tipo == TipoMovimiento.REPARACION,
            Movimiento.id.not_in(retornos),
        )
        .order_by(Movimiento.fecha, Movimiento.id)
    ).all()


def obtener_movimiento(movimiento_id):
    return db.session.get(Movimiento, movimiento_id)


def obtener_prestamo(prestamo_id):
    prestamo = db.session.get(Movimiento, prestamo_id)
    if prestamo is None or prestamo.tipo != TipoMovimiento.PRESTAMO:
        raise ErrorMovimiento(MSG_SIN_PRESTAMO)
    return prestamo


def obtener_reparacion(reparacion_id):
    reparacion = db.session.get(Movimiento, reparacion_id)
    if reparacion is None or reparacion.tipo != TipoMovimiento.REPARACION:
        raise ErrorMovimiento(MSG_SIN_REPARACION)
    return reparacion


def prestamo_pendiente_de(articulo_id):
    return db.session.scalar(
        db.select(Movimiento)
        .where(
            Movimiento.tipo == TipoMovimiento.PRESTAMO,
            Movimiento.articulo_id == articulo_id,
            Movimiento.id.not_in(_ids_con_retorno()),
        )
        .order_by(Movimiento.fecha.desc(), Movimiento.id.desc())
    )


def reparacion_pendiente_de(articulo_id):
    return db.session.scalar(
        db.select(Movimiento)
        .where(
            Movimiento.tipo == TipoMovimiento.REPARACION,
            Movimiento.articulo_id == articulo_id,
            Movimiento.id.not_in(_ids_con_retorno()),
        )
        .order_by(Movimiento.fecha.desc(), Movimiento.id.desc())
    )


def tiene_retorno(movimiento):
    return db.session.scalar(
        db.select(Movimiento.id).where(
            Movimiento.movimiento_origen_id == movimiento.id
        )
    ) is not None


# ---------------------------------------------------------------------------
# A. Entrada
# ---------------------------------------------------------------------------
def registrar_entrada(
    articulo,
    usuario,
    cantidad,
    fecha=None,
    observaciones=None,
    responsable=None,
    confirmar=True,
):
    cantidad = _validar_cantidad(cantidad)
    fecha = normalizar_fecha(fecha)
    usuario = _validar_usuario(usuario)

    with _transaccion(confirmar):
        _validar_articulo(articulo)
        estado_anterior = articulo.estado

        if articulo.es_equipo:
            if cantidad != 1:
                raise ErrorMovimiento(MSG_EQUIPO_CANTIDAD)
            if articulo.cantidad not in (0, 1):
                raise ErrorMovimiento(MSG_EQUIPO_CANTIDAD)
            if articulo.cantidad >= 1:
                raise ErrorMovimiento(MSG_EQUIPO_DUPLICADO)
            _actualizar_articulo(
                articulo,
                [
                    Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                    Articulo.cantidad == 0,
                    Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                ],
                {"cantidad": 1, "estado": EstadoArticulo.DISPONIBLE},
                MSG_EQUIPO_DUPLICADO,
            )
            estado_nuevo = EstadoArticulo.DISPONIBLE
        else:
            if articulo.estado in (
                EstadoArticulo.PRESTADO,
                EstadoArticulo.EN_REPARACION,
            ):
                raise ErrorMovimiento(
                    "Un consumible no puede estar prestado ni en reparación."
                )
            _actualizar_articulo(
                articulo,
                [
                    Articulo.tipo_articulo == TipoArticulo.CONSUMIBLE,
                    Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                ],
                {
                    "cantidad": Articulo.cantidad + cantidad,
                    "estado": EstadoArticulo.DISPONIBLE,
                },
                MSG_ARTICULO_BAJA,
            )
            estado_nuevo = EstadoArticulo.DISPONIBLE

        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.ENTRADA,
            cantidad=cantidad,
            fecha=fecha,
            estado_anterior=estado_anterior,
            estado_nuevo=estado_nuevo,
            ubicacion_destino_id=articulo.ubicacion_id,
            responsable=responsable,
            observaciones=observaciones,
        )
    return movimiento


# ---------------------------------------------------------------------------
# B. Salida
# ---------------------------------------------------------------------------
def registrar_salida(
    articulo,
    usuario,
    cantidad,
    fecha=None,
    observaciones=None,
    responsable=None,
    confirmar=True,
):
    cantidad = _validar_cantidad(cantidad)
    fecha = normalizar_fecha(fecha)
    usuario = _validar_usuario(usuario)

    with _transaccion(confirmar):
        _validar_articulo(articulo)
        estado_anterior = articulo.estado

        if articulo.es_equipo:
            if articulo.cantidad != 1:
                raise ErrorMovimiento(
                    "El equipo no tiene existencias disponibles para retirar."
                )
            if estado_anterior != EstadoArticulo.DISPONIBLE:
                raise ErrorMovimiento(MSG_EQUIPO_NO_DISPONIBLE)
            _actualizar_articulo(
                articulo,
                [
                    Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                    Articulo.estado == EstadoArticulo.DISPONIBLE,
                    Articulo.cantidad == 1,
                ],
                {
                    "cantidad": 0,
                    "estado": EstadoArticulo.FUERA_DE_SERVICIO,
                },
                MSG_EQUIPO_NO_DISPONIBLE,
            )
            estado_nuevo = EstadoArticulo.FUERA_DE_SERVICIO
        else:
            if estado_anterior in (
                EstadoArticulo.PRESTADO,
                EstadoArticulo.EN_REPARACION,
            ):
                raise ErrorMovimiento(
                    "Un consumible no puede estar prestado ni en reparación."
                )
            if cantidad > articulo.cantidad:
                raise ErrorMovimiento(MSG_SIN_STOCK)
            restante = articulo.cantidad - cantidad
            estado_nuevo = (
                EstadoArticulo.DISPONIBLE
                if restante > 0
                else EstadoArticulo.FUERA_DE_SERVICIO
            )
            _actualizar_articulo(
                articulo,
                [
                    Articulo.tipo_articulo == TipoArticulo.CONSUMIBLE,
                    Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                    Articulo.cantidad >= cantidad,
                ],
                {"cantidad": Articulo.cantidad - cantidad, "estado": estado_nuevo},
                MSG_SIN_STOCK,
            )

        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.SALIDA,
            cantidad=cantidad,
            fecha=fecha,
            estado_anterior=estado_anterior,
            estado_nuevo=estado_nuevo,
            ubicacion_origen_id=articulo.ubicacion_id,
            responsable=responsable,
            observaciones=observaciones,
        )
    return movimiento


# ---------------------------------------------------------------------------
# C. Préstamo
# ---------------------------------------------------------------------------
def registrar_prestamo(
    articulo,
    usuario,
    responsable,
    fecha=None,
    fecha_esperada_devolucion=None,
    observaciones=None,
    confirmar=True,
):
    fecha = normalizar_fecha(fecha)
    fecha_esperada = normalizar_fecha(
        fecha_esperada_devolucion,
        por_defecto=None,
    ) if fecha_esperada_devolucion else None
    usuario = _validar_usuario(usuario)

    if fecha_esperada is None:
        raise ErrorMovimiento(MSG_FECHA_ESPERADA)
    if fecha_esperada.date() < fecha.date():
        raise ErrorMovimiento(MSG_FECHA_ESPERADA_ANTERIOR)
    if not normalizar_texto(responsable):
        raise ErrorMovimiento(MSG_RESPONSABLE)

    with _transaccion(confirmar):
        _validar_articulo(articulo)
        _validar_equipo(articulo)
        if articulo.cantidad != 1:
            raise ErrorMovimiento(MSG_EQUIPO_CANTIDAD)
        if articulo.estado != EstadoArticulo.DISPONIBLE:
            raise ErrorMovimiento(MSG_EQUIPO_NO_DISPONIBLE)
        if prestamo_pendiente_de(articulo.id) is not None:
            raise ErrorMovimiento(MSG_PRESTAMO_PENDIENTE)

        _actualizar_articulo(
            articulo,
            [
                Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                Articulo.estado == EstadoArticulo.DISPONIBLE,
                Articulo.cantidad == 1,
            ],
            {"estado": EstadoArticulo.PRESTADO},
            MSG_PRESTAMO_PENDIENTE,
        )

        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.PRESTAMO,
            cantidad=1,
            fecha=fecha,
            estado_anterior=EstadoArticulo.DISPONIBLE,
            estado_nuevo=EstadoArticulo.PRESTADO,
            ubicacion_origen_id=articulo.ubicacion_id,
            responsable=responsable,
            observaciones=observaciones,
            fecha_esperada_devolucion=fecha_esperada,
        )
    return movimiento


# ---------------------------------------------------------------------------
# D. Devolución
# ---------------------------------------------------------------------------
def registrar_devolucion(
    prestamo,
    usuario,
    fecha=None,
    responsable=None,
    observaciones=None,
    confirmar=True,
):
    fecha = normalizar_fecha(fecha)
    usuario = _validar_usuario(usuario)

    with _transaccion(confirmar):
        if prestamo is None or prestamo.tipo != TipoMovimiento.PRESTAMO:
            raise ErrorMovimiento(MSG_SIN_PRESTAMO)
        if tiene_retorno(prestamo):
            raise ErrorMovimiento(MSG_DEVOLUCION_DUPLICADA)
        if fecha.date() < prestamo.fecha.date():
            raise ErrorMovimiento(MSG_FECHA_RETORNO_ANTERIOR)

        articulo = prestamo.articulo
        _validar_articulo(articulo)
        if articulo.estado != EstadoArticulo.PRESTADO:
            raise ErrorMovimiento(
                "El préstamo no está pendiente o el equipo ya no figura como prestado."
            )

        _actualizar_articulo(
            articulo,
            [
                Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                Articulo.estado == EstadoArticulo.PRESTADO,
            ],
            {"estado": EstadoArticulo.DISPONIBLE},
            MSG_DEVOLUCION_DUPLICADA,
        )

        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.DEVOLUCION,
            cantidad=1,
            fecha=fecha,
            estado_anterior=EstadoArticulo.PRESTADO,
            estado_nuevo=EstadoArticulo.DISPONIBLE,
            ubicacion_destino_id=articulo.ubicacion_id,
            responsable=responsable,
            observaciones=observaciones,
            movimiento_origen_id=prestamo.id,
        )
    return movimiento


# ---------------------------------------------------------------------------
# E. Traslado
# ---------------------------------------------------------------------------
def _generar_codigo_lote(codigo_base):
    base = (codigo_base or "LOTE")[:26]
    for indice in range(1, 1000):
        sufijo = f"-T{indice}"
        candidato = f"{base[:30 - len(sufijo)]}{sufijo}"
        existe = db.session.scalar(
            db.select(Articulo.id).where(Articulo.codigo_inventario == candidato)
        )
        if existe is None:
            return candidato
    raise ErrorMovimiento(
        "No se pudo generar un código para el lote trasladado. "
        "Renombre el lote de origen e intente nuevamente."
    )


def _crear_lote_destino(articulo_origen, ubicacion_destino, cantidad):
    """Divide un lote: crea el registro que queda en la ubicación de destino.

    No se cambia el significado de ``Articulo.ubicacion_id``: cada registro
    conserva una única ubicación. El movimiento queda asociado al lote de
    origen y sus observaciones indican el código del lote creado.
    """
    lote = Articulo(
        codigo_inventario=_generar_codigo_lote(articulo_origen.codigo_inventario),
        nombre=articulo_origen.nombre,
        descripcion=articulo_origen.descripcion,
        marca=articulo_origen.marca,
        modelo=articulo_origen.modelo,
        numero_serie=None,
        categoria_id=articulo_origen.categoria_id,
        ubicacion_id=ubicacion_destino.id,
        tipo_articulo=TipoArticulo.CONSUMIBLE,
        estado=EstadoArticulo.DISPONIBLE,
        cantidad=cantidad,
        stock_minimo=0,
        observaciones=(
            f"Lote creado por traslado parcial desde "
            f"{articulo_origen.codigo_inventario}."
        ),
    )
    db.session.add(lote)
    db.session.flush()
    return lote


def registrar_traslado(
    articulo,
    ubicacion_destino,
    usuario,
    cantidad,
    fecha=None,
    observaciones=None,
    responsable=None,
    ubicacion_origen=None,
    confirmar=True,
):
    cantidad = _validar_cantidad(cantidad)
    fecha = normalizar_fecha(fecha)
    usuario = _validar_usuario(usuario)

    with _transaccion(confirmar):
        _validar_articulo(articulo)
        ubicacion_actual = articulo.ubicacion
        _validar_ubicacion_activa(ubicacion_actual)
        _validar_ubicacion_activa(ubicacion_destino)
        if ubicacion_origen is not None and ubicacion_origen.id != ubicacion_actual.id:
            raise ErrorMovimiento(MSG_UBICACION_ORIGEN)
        if ubicacion_actual.id == ubicacion_destino.id:
            raise ErrorMovimiento(MSG_UBICACION_MISMA)
        ubicacion_origen = ubicacion_actual

        estado_anterior = articulo.estado
        estado_nuevo = estado_anterior
        lote_creado = None

        if articulo.es_equipo:
            if cantidad != 1:
                raise ErrorMovimiento(MSG_EQUIPO_CANTIDAD)
            if articulo.cantidad != 1:
                raise ErrorMovimiento(
                    "El equipo no tiene existencias para trasladar."
                )
            _actualizar_articulo(
                articulo,
                [
                    Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                    Articulo.cantidad == 1,
                    Articulo.ubicacion_id == ubicacion_origen.id,
                    Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                ],
                {"ubicacion_id": ubicacion_destino.id},
                MSG_UBICACION_ORIGEN,
            )
        else:
            if articulo.estado == EstadoArticulo.DADO_DE_BAJA:
                raise ErrorMovimiento(MSG_ARTICULO_BAJA)
            if cantidad > articulo.cantidad:
                raise ErrorMovimiento(MSG_SIN_STOCK)

            if cantidad == articulo.cantidad:
                _actualizar_articulo(
                    articulo,
                    [
                        Articulo.tipo_articulo == TipoArticulo.CONSUMIBLE,
                        Articulo.cantidad >= cantidad,
                        Articulo.ubicacion_id == ubicacion_origen.id,
                        Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                    ],
                    {
                        "ubicacion_id": ubicacion_destino.id,
                        "estado": EstadoArticulo.DISPONIBLE,
                    },
                    MSG_UBICACION_ORIGEN,
                )
                estado_nuevo = EstadoArticulo.DISPONIBLE
            else:
                _actualizar_articulo(
                    articulo,
                    [
                        Articulo.tipo_articulo == TipoArticulo.CONSUMIBLE,
                        Articulo.cantidad >= cantidad,
                        Articulo.ubicacion_id == ubicacion_origen.id,
                        Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                    ],
                    {"cantidad": Articulo.cantidad - cantidad},
                    MSG_UBICACION_ORIGEN,
                )
                lote_creado = _crear_lote_destino(
                    articulo, ubicacion_destino, cantidad
                )

        nota_lote = (
            f" Traslado parcial: se creó el lote {lote_creado.codigo_inventario} "
            f"en {ubicacion_destino.nombre}."
            if lote_creado is not None
            else ""
        )
        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.TRASLADO,
            cantidad=cantidad,
            fecha=fecha,
            estado_anterior=estado_anterior,
            estado_nuevo=estado_nuevo,
            ubicacion_origen_id=ubicacion_origen.id,
            ubicacion_destino_id=ubicacion_destino.id,
            responsable=responsable,
            observaciones=f"{normalizar_texto(observaciones)}{nota_lote}".strip() or None,
        )
    return movimiento


# ---------------------------------------------------------------------------
# F. Reparación
# ---------------------------------------------------------------------------
def registrar_reparacion(
    articulo,
    usuario,
    fecha=None,
    observaciones=None,
    responsable=None,
    confirmar=True,
):
    fecha = normalizar_fecha(fecha)
    usuario = _validar_usuario(usuario)

    with _transaccion(confirmar):
        _validar_articulo(articulo)
        _validar_equipo(articulo)
        if articulo.cantidad != 1:
            raise ErrorMovimiento(MSG_EQUIPO_CANTIDAD)
        if articulo.estado == EstadoArticulo.EN_REPARACION:
            raise ErrorMovimiento(MSG_REPARACION_PENDIENTE)
        if articulo.estado != EstadoArticulo.DISPONIBLE:
            raise ErrorMovimiento(MSG_EQUIPO_NO_DISPONIBLE)
        if prestamo_pendiente_de(articulo.id) is not None:
            raise ErrorMovimiento(MSG_PRESTAMO_PENDIENTE)

        _actualizar_articulo(
            articulo,
            [
                Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                Articulo.estado == EstadoArticulo.DISPONIBLE,
                Articulo.cantidad == 1,
            ],
            {"estado": EstadoArticulo.EN_REPARACION},
            MSG_EQUIPO_NO_DISPONIBLE,
        )

        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.REPARACION,
            cantidad=1,
            fecha=fecha,
            estado_anterior=EstadoArticulo.DISPONIBLE,
            estado_nuevo=EstadoArticulo.EN_REPARACION,
            ubicacion_origen_id=articulo.ubicacion_id,
            responsable=responsable,
            observaciones=observaciones,
        )
    return movimiento


# ---------------------------------------------------------------------------
# G. Retorno de reparación
# ---------------------------------------------------------------------------
def registrar_retorno_reparacion(
    reparacion,
    usuario,
    fecha=None,
    resultado=EstadoArticulo.DISPONIBLE,
    observaciones=None,
    responsable=None,
    confirmar=True,
):
    fecha = normalizar_fecha(fecha)
    usuario = _validar_usuario(usuario)
    if resultado not in (EstadoArticulo.DISPONIBLE, EstadoArticulo.FUERA_DE_SERVICIO):
        raise ErrorMovimiento(MSG_RESULTADO_INVALIDO)

    with _transaccion(confirmar):
        if reparacion is None or reparacion.tipo != TipoMovimiento.REPARACION:
            raise ErrorMovimiento(MSG_SIN_REPARACION)
        if tiene_retorno(reparacion):
            raise ErrorMovimiento(MSG_RETORNO_DUPLICADO)
        if fecha.date() < reparacion.fecha.date():
            raise ErrorMovimiento(MSG_FECHA_RETORNO_ANTERIOR)

        articulo = reparacion.articulo
        _validar_articulo(articulo)
        _validar_equipo(articulo)
        if articulo.estado != EstadoArticulo.EN_REPARACION:
            raise ErrorMovimiento(
                "El equipo no figura en reparación; no se puede registrar el retorno."
            )

        _actualizar_articulo(
            articulo,
            [
                Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                Articulo.estado == EstadoArticulo.EN_REPARACION,
            ],
            {"estado": resultado},
            MSG_RETORNO_DUPLICADO,
        )

        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.RETORNO_REPARACION,
            cantidad=1,
            fecha=fecha,
            estado_anterior=EstadoArticulo.EN_REPARACION,
            estado_nuevo=resultado,
            ubicacion_destino_id=articulo.ubicacion_id,
            responsable=responsable,
            observaciones=observaciones,
            movimiento_origen_id=reparacion.id,
        )
    return movimiento


# ---------------------------------------------------------------------------
# H. Baja definitiva
# ---------------------------------------------------------------------------
def registrar_baja(
    articulo,
    usuario,
    cantidad=None,
    fecha=None,
    motivo=None,
    confirmar=True,
):
    fecha = normalizar_fecha(fecha)
    usuario = _validar_usuario(usuario)

    with _transaccion(confirmar):
        _validar_articulo(articulo)
        if articulo.estado == EstadoArticulo.DADO_DE_BAJA:
            raise ErrorMovimiento(MSG_YA_BAJA)

        estado_anterior = articulo.estado

        if articulo.es_equipo:
            if estado_anterior == EstadoArticulo.PRESTADO:
                raise ErrorMovimiento(MSG_BAJA_PRESTADO)
            if estado_anterior == EstadoArticulo.EN_REPARACION:
                raise ErrorMovimiento(MSG_BAJA_REPARACION)
            if articulo.cantidad not in (0, 1):
                raise ErrorMovimiento(MSG_EQUIPO_CANTIDAD)
            cantidad_movimiento = 1
            _actualizar_articulo(
                articulo,
                [
                    Articulo.tipo_articulo == TipoArticulo.EQUIPO,
                    Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                    Articulo.estado.not_in(
                        (EstadoArticulo.PRESTADO, EstadoArticulo.EN_REPARACION)
                    ),
                ],
                {
                    "cantidad": 0,
                    "estado": EstadoArticulo.DADO_DE_BAJA,
                },
                MSG_YA_BAJA,
            )
            estado_nuevo = EstadoArticulo.DADO_DE_BAJA
        else:
            if estado_anterior in (
                EstadoArticulo.PRESTADO,
                EstadoArticulo.EN_REPARACION,
            ):
                raise ErrorMovimiento(
                    "Un consumible no puede estar prestado ni en reparación."
                )
            if cantidad is None:
                raise ErrorMovimiento(
                    "Indique la cantidad de existencias que se da de baja."
                )
            cantidad = _validar_cantidad(cantidad)
            if cantidad > articulo.cantidad:
                raise ErrorMovimiento(MSG_SIN_STOCK)
            restante = articulo.cantidad - cantidad
            estado_nuevo = (
                EstadoArticulo.DADO_DE_BAJA
                if restante == 0
                else EstadoArticulo.DISPONIBLE
            )
            cantidad_movimiento = cantidad
            _actualizar_articulo(
                articulo,
                [
                    Articulo.tipo_articulo == TipoArticulo.CONSUMIBLE,
                    Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
                    Articulo.cantidad >= cantidad,
                ],
                {"cantidad": Articulo.cantidad - cantidad, "estado": estado_nuevo},
                MSG_SIN_STOCK,
            )

        movimiento = _crear_movimiento(
            articulo=articulo,
            usuario=usuario,
            tipo=TipoMovimiento.BAJA,
            cantidad=cantidad_movimiento,
            fecha=fecha,
            estado_anterior=estado_anterior,
            estado_nuevo=estado_nuevo,
            ubicacion_origen_id=articulo.ubicacion_id,
            responsable=None,
            observaciones=motivo,
        )
    return movimiento
