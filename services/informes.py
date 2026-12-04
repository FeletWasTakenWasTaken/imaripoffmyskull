"""Consultas de solo lectura para el panel de control y los informes.

Las reglas de inventario siguen viviendo en ``services/articulos.py`` y
``services/movimientos.py``. Este módulo solo agrega indicadores y arma las
filas de los informes; no modifica ninguna entidad.
"""
import csv
import io
from datetime import date

from sqlalchemy import and_, case, func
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

# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def resumen_panel():
    """Indicadores del inventario con definiciones explícitas.

    - ``registros_articulos``: todas las filas de ``articulos``, incluidas las
      dadas de baja.
    - ``unidades_inventario``: suma de ``cantidad`` de los artículos que no
      están dados de baja. No es la cantidad de registros.
    - ``disponibles``: registros no dados de baja en estado ``disponible``.
    - ``stock_bajo``: registros no dados de baja con ``stock_minimo > 0`` y
      ``cantidad <= stock_minimo``.
    - ``fuera_de_servicio`` / ``en_reparacion``: registros no dados de baja en
      esos estados.
    - ``prestamos_pendientes``: préstamos sin movimiento de devolución.
    - ``prestamos_vencidos``: préstamos pendientes cuya fecha esperada es
      anterior a hoy.
    """
    no_baja = Articulo.estado != EstadoArticulo.DADO_DE_BAJA
    fila = db.session.execute(
        db.select(
            func.count(Articulo.id).label("registros"),
            func.coalesce(
                func.sum(case((no_baja, Articulo.cantidad), else_=0)), 0
            ).label("unidades"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                no_baja,
                                Articulo.estado == EstadoArticulo.DISPONIBLE,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("disponibles"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                no_baja,
                                Articulo.stock_minimo > 0,
                                Articulo.cantidad <= Articulo.stock_minimo,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("stock_bajo"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                no_baja,
                                Articulo.estado
                                == EstadoArticulo.FUERA_DE_SERVICIO,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("fuera_de_servicio"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                no_baja,
                                Articulo.estado == EstadoArticulo.EN_REPARACION,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("en_reparacion"),
        )
    ).one()

    return {
        "registros_articulos": int(fila.registros or 0),
        "unidades_inventario": int(fila.unidades or 0),
        "disponibles": int(fila.disponibles or 0),
        "stock_bajo": int(fila.stock_bajo or 0),
        "fuera_de_servicio": int(fila.fuera_de_servicio or 0),
        "en_reparacion": int(fila.en_reparacion or 0),
        "prestamos_pendientes": servicio_movimientos.contar_prestamos("pendientes"),
        "prestamos_vencidos": servicio_movimientos.contar_prestamos("vencidos"),
    }


def movimientos_recientes(limite=8):
    """Últimos movimientos con artículo y usuario ya cargados (sin N+1)."""
    consulta = servicio_movimientos.consultar_movimientos().limit(limite)
    return db.session.scalars(consulta).all()


# ---------------------------------------------------------------------------
# Informes
# ---------------------------------------------------------------------------
def consultar_inventario(categoria_id=None, ubicacion_id=None, tipo="", estado=""):
    """Inventario actual. Sin filtro de estado excluye los dados de baja."""
    consulta = db.select(Articulo).options(
        joinedload(Articulo.categoria), joinedload(Articulo.ubicacion)
    )
    if categoria_id:
        consulta = consulta.where(Articulo.categoria_id == categoria_id)
    if ubicacion_id:
        consulta = consulta.where(Articulo.ubicacion_id == ubicacion_id)
    if tipo in TipoArticulo.VALORES:
        consulta = consulta.where(Articulo.tipo_articulo == tipo)
    if estado in EstadoArticulo.VALORES:
        consulta = consulta.where(Articulo.estado == estado)
    else:
        consulta = consulta.where(
            Articulo.estado != EstadoArticulo.DADO_DE_BAJA
        )
    return consulta.order_by(Articulo.codigo_inventario, Articulo.id)


def consultar_stock_bajo(categoria_id=None, ubicacion_id=None):
    """Artículos con umbral configurado y cantidad igual o inferior al mínimo."""
    consulta = (
        db.select(Articulo)
        .options(joinedload(Articulo.categoria), joinedload(Articulo.ubicacion))
        .where(
            Articulo.estado != EstadoArticulo.DADO_DE_BAJA,
            Articulo.stock_minimo > 0,
            Articulo.cantidad <= Articulo.stock_minimo,
        )
    )
    if categoria_id:
        consulta = consulta.where(Articulo.categoria_id == categoria_id)
    if ubicacion_id:
        consulta = consulta.where(Articulo.ubicacion_id == ubicacion_id)
    return consulta.order_by(Articulo.codigo_inventario, Articulo.id)


def consultar_movimientos_informe(
    *, desde=None, hasta=None, tipo="", articulo_id=None
):
    """Reutiliza las consultas y reglas del módulo de movimientos."""
    return servicio_movimientos.consultar_movimientos(
        tipo=tipo or "",
        articulo_id=articulo_id,
        desde=desde,
        hasta=hasta,
    )


def listar_articulos_para_filtro():
    return db.session.scalars(
        db.select(Articulo).order_by(Articulo.codigo_inventario, Articulo.id)
    ).all()


def listar_categorias_para_filtro():
    return db.session.scalars(
        db.select(Categoria).order_by(Categoria.nombre, Categoria.id)
    ).all()


def listar_ubicaciones_para_filtro():
    return db.session.scalars(
        db.select(Ubicacion).order_by(Ubicacion.nombre, Ubicacion.id)
    ).all()


# ---------------------------------------------------------------------------
# Exportación CSV (biblioteca estándar, UTF-8 con BOM, separador ; para Excel)
# ---------------------------------------------------------------------------
COLUMNAS_INVENTARIO = (
    "Código",
    "Nombre",
    "Tipo",
    "Categoría",
    "Ubicación",
    "Cantidad",
    "Stock mínimo",
    "Estado",
)
COLUMNAS_STOCK_BAJO = COLUMNAS_INVENTARIO
COLUMNAS_MOVIMIENTOS = (
    "Fecha (UTC)",
    "Tipo",
    "Artículo",
    "Cantidad",
    "Usuario",
    "Responsable",
    "Observaciones",
)


def _texto(valor):
    if valor is None:
        return ""
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y %H:%M")
    return str(valor)


def _fila_articulo(articulo):
    return [
        articulo.codigo_inventario,
        articulo.nombre,
        articulo.tipo_articulo_etiqueta,
        articulo.categoria.nombre if articulo.categoria else "",
        articulo.ubicacion.nombre if articulo.ubicacion else "",
        articulo.cantidad,
        articulo.stock_minimo,
        articulo.estado_etiqueta,
    ]


def filas_inventario(articulos):
    return [_fila_articulo(articulo) for articulo in articulos]


def filas_stock_bajo(articulos):
    return [_fila_articulo(articulo) for articulo in articulos]


def filas_movimientos(movimientos):
    return [
        [
            _texto(movimiento.fecha),
            movimiento.tipo_etiqueta,
            (
                f"{movimiento.articulo.codigo_inventario} — "
                f"{movimiento.articulo.nombre}"
                if movimiento.articulo
                else ""
            ),
            movimiento.cantidad,
            movimiento.usuario.nombre if movimiento.usuario else "",
            movimiento.responsable or "",
            movimiento.observaciones or "",
        ]
        for movimiento in movimientos
    ]


def generar_csv(columnas, filas):
    """Devuelve los bytes de un CSV que Excel abre con acentos y columnas."""
    buffer = io.StringIO(newline="")
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    escritor.writerow(columnas)
    escritor.writerows(filas)
    return buffer.getvalue().encode("utf-8-sig")


def nombre_archivo(prefijo, hoy=None):
    fecha = hoy or date.today()
    return f"{prefijo}_{fecha:%Y%m%d}.csv"
