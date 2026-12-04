"""Blueprint `informes`: consultas de solo lectura y exportación CSV.

No registra movimientos ni modifica inventario. Todos los roles autenticados
pueden consultar; la autorización se verifica en el servidor con el decorador
compartido del módulo de autenticación.
"""
from flask import Blueprint, Response, render_template, request, url_for

from extensions import db
from models import EstadoArticulo, RolCodigo, TipoArticulo, TipoMovimiento
from services import articulos as servicio_articulos
from services import informes as servicio
from services import movimientos as servicio_movimientos
from utils.decoradores import roles_requeridos

bp = Blueprint("informes", __name__, url_prefix="/informes")

POR_PAGINA = 25


def _entero(nombre):
    return request.args.get(nombre, type=int)


def _filtros_inventario():
    tipo = request.args.get("tipo", "").strip()
    estado = request.args.get("estado", "").strip()
    return {
        "categoria_id": _entero("categoria"),
        "ubicacion_id": _entero("ubicacion"),
        "tipo": tipo if tipo in TipoArticulo.VALORES else "",
        "estado": estado if estado in EstadoArticulo.VALORES else "",
    }


def _filtros_stock():
    return {
        "categoria_id": _entero("categoria"),
        "ubicacion_id": _entero("ubicacion"),
    }


def _filtros_movimientos():
    tipo = request.args.get("tipo", "").strip()
    return {
        "desde": servicio_movimientos.parsear_fecha_filtro(
            request.args.get("desde", "").strip()
        ),
        "hasta": servicio_movimientos.parsear_fecha_filtro(
            request.args.get("hasta", "").strip()
        ),
        "tipo": tipo if tipo in TipoMovimiento.VALORES else "",
        "articulo_id": _entero("articulo"),
    }


def _url_exportacion(endpoint, **filtros):
    return url_for(
        endpoint, **{clave: valor for clave, valor in filtros.items() if valor}
    )


def _respuesta_csv(datos, nombre):
    return Response(
        datos,
        mimetype="text/csv",
        headers={
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": f'attachment; filename="{nombre}"',
        },
    )


@bp.route("/")
@roles_requeridos(*RolCodigo.TODOS)
def index():
    return render_template("informes/index.html")


# ---------------------------------------------------------------------------
# A. Inventario actual
# ---------------------------------------------------------------------------
@bp.route("/inventario")
@roles_requeridos(*RolCodigo.TODOS)
def inventario():
    filtros = _filtros_inventario()
    consulta = servicio.consultar_inventario(**filtros)
    paginacion = db.paginate(
        consulta,
        page=request.args.get("pagina", 1, type=int),
        per_page=POR_PAGINA,
        error_out=False,
    )
    return render_template(
        "informes/inventario.html",
        paginacion=paginacion,
        filtros=filtros,
        categorias=servicio.listar_categorias_para_filtro(),
        ubicaciones=servicio.listar_ubicaciones_para_filtro(),
        tipos=TipoArticulo.CHOICES,
        estados=EstadoArticulo.CHOICES,
        estado_clases=servicio_articulos.ESTADO_CLASES,
        url_exportacion=_url_exportacion(
            "informes.inventario_csv", **filtros
        ),
    )


@bp.route("/inventario.csv")
@roles_requeridos(*RolCodigo.TODOS)
def inventario_csv():
    consulta = servicio.consultar_inventario(**_filtros_inventario())
    articulos = db.session.scalars(consulta).all()
    datos = servicio.generar_csv(
        servicio.COLUMNAS_INVENTARIO, servicio.filas_inventario(articulos)
    )
    return _respuesta_csv(datos, servicio.nombre_archivo("inventario"))


# ---------------------------------------------------------------------------
# B. Stock bajo
# ---------------------------------------------------------------------------
@bp.route("/stock-bajo")
@roles_requeridos(*RolCodigo.TODOS)
def stock_bajo():
    filtros = _filtros_stock()
    articulos = db.session.scalars(
        servicio.consultar_stock_bajo(**filtros)
    ).all()
    return render_template(
        "informes/stock_bajo.html",
        articulos=articulos,
        filtros=filtros,
        categorias=servicio.listar_categorias_para_filtro(),
        ubicaciones=servicio.listar_ubicaciones_para_filtro(),
        estado_clases=servicio_articulos.ESTADO_CLASES,
        url_exportacion=_url_exportacion("informes.stock_bajo_csv", **filtros),
    )


@bp.route("/stock-bajo.csv")
@roles_requeridos(*RolCodigo.TODOS)
def stock_bajo_csv():
    articulos = db.session.scalars(
        servicio.consultar_stock_bajo(**_filtros_stock())
    ).all()
    datos = servicio.generar_csv(
        servicio.COLUMNAS_STOCK_BAJO, servicio.filas_stock_bajo(articulos)
    )
    return _respuesta_csv(datos, servicio.nombre_archivo("stock_bajo"))


# ---------------------------------------------------------------------------
# C. Movimientos
# ---------------------------------------------------------------------------
@bp.route("/movimientos")
@roles_requeridos(*RolCodigo.TODOS)
def movimientos():
    filtros = _filtros_movimientos()
    consulta = servicio.consultar_movimientos_informe(**filtros)
    paginacion = db.paginate(
        consulta,
        page=request.args.get("pagina", 1, type=int),
        per_page=POR_PAGINA,
        error_out=False,
    )
    return render_template(
        "informes/movimientos.html",
        paginacion=paginacion,
        filtros=filtros,
        desde=request.args.get("desde", ""),
        hasta=request.args.get("hasta", ""),
        tipos=TipoMovimiento.CHOICES,
        articulos=servicio.listar_articulos_para_filtro(),
        url_exportacion=_url_exportacion(
            "informes.movimientos_csv",
            desde=filtros["desde"],
            hasta=filtros["hasta"],
            tipo=filtros["tipo"],
            articulo=filtros["articulo_id"],
        ),
    )


@bp.route("/movimientos.csv")
@roles_requeridos(*RolCodigo.TODOS)
def movimientos_csv():
    consulta = servicio.consultar_movimientos_informe(**_filtros_movimientos())
    movimientos = db.session.scalars(consulta).all()
    datos = servicio.generar_csv(
        servicio.COLUMNAS_MOVIMIENTOS, servicio.filas_movimientos(movimientos)
    )
    return _respuesta_csv(datos, servicio.nombre_archivo("movimientos"))
