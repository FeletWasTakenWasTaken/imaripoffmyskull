"""Blueprint `articulos`: inventario de equipos y consumibles.

Lectura para todos los roles autenticados. Alta, edición y baja lógica para
Administrador y Encargado de laboratorio. Los movimientos no se implementan en
este módulo.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from forms.articulos import ArticuloForm
from models import Articulo, EstadoArticulo, RolCodigo
from services import articulos as servicio
from utils.decoradores import roles_requeridos

bp = Blueprint("articulos", __name__, url_prefix="/articulos")

POR_PAGINA = 10
GESTION = (RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO)


def _puede_gestionar():
    return current_user.tiene_rol(*GESTION)


@bp.route("/")
@roles_requeridos(*RolCodigo.TODOS)
def listar():
    nombre = request.args.get("nombre", "").strip()
    codigo = request.args.get("codigo", "").strip()
    categoria_id = request.args.get("categoria", type=int)
    ubicacion_id = request.args.get("ubicacion", type=int)
    estado = request.args.get("estado", "").strip()
    pagina = request.args.get("pagina", 1, type=int)

    consulta = servicio.consultar_articulos(
        nombre=nombre,
        codigo=codigo,
        categoria_id=categoria_id,
        ubicacion_id=ubicacion_id,
        estado=estado,
    )
    paginacion = db.paginate(
        consulta, page=pagina, per_page=POR_PAGINA, error_out=False
    )
    return render_template(
        "articulos/lista.html",
        paginacion=paginacion,
        nombre=nombre,
        codigo=codigo,
        categoria_id=categoria_id,
        ubicacion_id=ubicacion_id,
        estado=estado,
        categorias=servicio.listar_categorias_para_filtro(),
        ubicaciones=servicio.listar_ubicaciones_para_filtro(),
        estados=EstadoArticulo.CHOICES,
        estado_baja=EstadoArticulo.DADO_DE_BAJA,
        estado_clases=servicio.ESTADO_CLASES,
        puede_gestionar=_puede_gestionar(),
    )


@bp.route("/<int:id>")
@roles_requeridos(*RolCodigo.TODOS)
def detalle(id):
    articulo = db.get_or_404(Articulo, id)
    return render_template(
        "articulos/detalle.html",
        articulo=articulo,
        estado_baja=EstadoArticulo.DADO_DE_BAJA,
        estado_clases=servicio.ESTADO_CLASES,
        puede_editar=(
            _puede_gestionar() and articulo.estado != EstadoArticulo.DADO_DE_BAJA
        ),
        puede_eliminar=(
            _puede_gestionar() and articulo.estado != EstadoArticulo.DADO_DE_BAJA
        ),
    )


@bp.route("/nuevo", methods=["GET", "POST"])
@roles_requeridos(*GESTION)
def crear():
    form = ArticuloForm()
    if form.validate_on_submit():
        try:
            articulo = servicio.crear_articulo(
                codigo_inventario=form.codigo_inventario.data,
                nombre=form.nombre.data,
                descripcion=form.descripcion.data,
                marca=form.marca.data,
                modelo=form.modelo.data,
                numero_serie=form.numero_serie.data,
                categoria_id=form.categoria_id.data,
                ubicacion_id=form.ubicacion_id.data,
                tipo_articulo=form.tipo_articulo.data,
                cantidad=form.cantidad.data,
                stock_minimo=form.stock_minimo.data,
                observaciones=form.observaciones.data,
                usuario=current_user,
            )
        except servicio.ErrorArticulo as error:
            flash(str(error), "danger")
        else:
            flash(f"Artículo «{articulo.nombre}» creado correctamente.", "success")
            return redirect(url_for("articulos.detalle", id=articulo.id))
    return render_template(
        "articulos/formulario.html",
        form=form,
        titulo="Nuevo artículo",
        subtitulo="Registre un equipo individual o un lote de consumibles.",
        url_cancelar=url_for("articulos.listar"),
        articulo=None,
    )


@bp.route("/<int:id>/editar", methods=["GET", "POST"])
@roles_requeridos(*GESTION)
def editar(id):
    articulo = db.get_or_404(Articulo, id)
    if articulo.estado == EstadoArticulo.DADO_DE_BAJA:
        flash(servicio.MSG_ARTICULO_BAJA, "warning")
        return redirect(url_for("articulos.detalle", id=articulo.id))

    form = ArticuloForm(obj=articulo, articulo_id=articulo.id)
    if form.validate_on_submit():
        try:
            servicio.actualizar_articulo(
                articulo,
                codigo_inventario=form.codigo_inventario.data,
                nombre=form.nombre.data,
                descripcion=form.descripcion.data,
                marca=form.marca.data,
                modelo=form.modelo.data,
                numero_serie=form.numero_serie.data,
                categoria_id=form.categoria_id.data,
                stock_minimo=form.stock_minimo.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorArticulo as error:
            flash(str(error), "danger")
        else:
            flash(f"Artículo «{articulo.nombre}» actualizado correctamente.", "success")
            return redirect(url_for("articulos.detalle", id=articulo.id))
    return render_template(
        "articulos/formulario.html",
        form=form,
        titulo="Editar artículo",
        subtitulo="Actualice los datos del artículo.",
        url_cancelar=url_for("articulos.detalle", id=articulo.id),
        articulo=articulo,
    )


@bp.route("/<int:id>/eliminar", methods=["POST"])
@roles_requeridos(*GESTION)
def eliminar(id):
    articulo = db.get_or_404(Articulo, id)
    try:
        servicio.eliminar_logicamente(
            articulo,
            usuario=current_user,
            motivo="Baja registrada desde el listado de artículos.",
        )
    except servicio.ErrorArticulo as error:
        flash(str(error), "warning")
    else:
        flash(
            f"Artículo «{articulo.nombre}» dado de baja correctamente. "
            "El registro y el movimiento se conservan para el historial.",
            "success",
        )
    return redirect(url_for("articulos.listar"))
