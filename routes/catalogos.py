"""Blueprint `catalogos`: gestión de categorías y ubicaciones.

La lectura está disponible para todos los roles autenticados. La gestión
(alta, edición, activación y desactivación lógica) corresponde a Administrador
y Encargado de laboratorio. La eliminación es lógica: nunca se borran filas.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from forms.catalogos import CategoriaForm, UbicacionForm
from models import Categoria, RolCodigo, Ubicacion
from services import catalogos as servicio
from utils.decoradores import roles_requeridos

bp = Blueprint("catalogos", __name__, url_prefix="/catalogos")

POR_PAGINA = 10
GESTION = (RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO)


def _listar_catalogo(
    *,
    tipo,
    titulo,
    endpoint_listar,
    endpoint_crear,
    endpoint_editar,
    endpoint_activar,
    endpoint_desactivar,
):
    q = request.args.get("q", "").strip()
    estado = request.args.get("estado", "")
    pagina = request.args.get("pagina", 1, type=int)

    if tipo == "categorias":
        consulta = servicio.consultar_categorias(q=q, estado=estado)
        conteos = servicio.contar_articulos_por_categoria()
    else:
        consulta = servicio.consultar_ubicaciones(q=q, estado=estado)
        conteos = servicio.contar_articulos_por_ubicacion()

    paginacion = db.paginate(
        consulta, page=pagina, per_page=POR_PAGINA, error_out=False
    )
    return render_template(
        "catalogos/lista.html",
        tipo=tipo,
        titulo=titulo,
        paginacion=paginacion,
        conteos=conteos,
        q=q,
        estado=estado,
        endpoint_listar=endpoint_listar,
        url_crear=url_for(endpoint_crear),
        endpoint_editar=endpoint_editar,
        endpoint_activar=endpoint_activar,
        endpoint_desactivar=endpoint_desactivar,
        puede_gestionar=current_user.tiene_rol(*GESTION),
    )


@bp.route("/")
@roles_requeridos(*RolCodigo.TODOS)
def index():
    return redirect(url_for("catalogos.listar_categorias"))


# ----------------------------------------------------------------- categorías
@bp.route("/categorias/")
@roles_requeridos(*RolCodigo.TODOS)
def listar_categorias():
    return _listar_catalogo(
        tipo="categorias",
        titulo="Categorías",
        endpoint_listar="catalogos.listar_categorias",
        endpoint_crear="catalogos.crear_categoria",
        endpoint_editar="catalogos.editar_categoria",
        endpoint_activar="catalogos.activar_categoria",
        endpoint_desactivar="catalogos.desactivar_categoria",
    )


@bp.route("/categorias/nueva", methods=["GET", "POST"])
@roles_requeridos(*GESTION)
def crear_categoria():
    form = CategoriaForm()
    if form.validate_on_submit():
        try:
            categoria = servicio.crear_categoria(
                form.nombre.data, form.descripcion.data
            )
        except servicio.ErrorCatalogo as error:
            flash(str(error), "danger")
        else:
            flash(f"Categoría «{categoria.nombre}» creada correctamente.", "success")
            return redirect(url_for("catalogos.listar_categorias"))
    return render_template(
        "catalogos/formulario.html",
        form=form,
        titulo="Nueva categoría",
        subtitulo="Las categorías agrupan artículos del inventario.",
        url_cancelar=url_for("catalogos.listar_categorias"),
        entidad=None,
        tipo="categoría",
    )


@bp.route("/categorias/<int:id>/editar", methods=["GET", "POST"])
@roles_requeridos(*GESTION)
def editar_categoria(id):
    categoria = db.get_or_404(Categoria, id)
    form = CategoriaForm(obj=categoria, categoria_id=categoria.id)
    if form.validate_on_submit():
        try:
            servicio.actualizar_categoria(
                categoria, form.nombre.data, form.descripcion.data
            )
        except servicio.ErrorCatalogo as error:
            flash(str(error), "danger")
        else:
            flash(f"Categoría «{categoria.nombre}» actualizada correctamente.", "success")
            return redirect(url_for("catalogos.listar_categorias"))
    return render_template(
        "catalogos/formulario.html",
        form=form,
        titulo="Editar categoría",
        subtitulo="Los artículos existentes conservan esta categoría.",
        url_cancelar=url_for("catalogos.listar_categorias"),
        entidad=categoria,
        tipo="categoría",
    )


@bp.route("/categorias/<int:id>/desactivar", methods=["POST"])
@roles_requeridos(*GESTION)
def desactivar_categoria(id):
    categoria = db.get_or_404(Categoria, id)
    servicio.cambiar_activo_categoria(categoria, False)
    total = servicio.contar_articulos_de_categoria(categoria.id)
    if total:
        flash(
            f"Categoría «{categoria.nombre}» desactivada. "
            f"{total} artículo(s) la conservan; no podrá usarse en nuevos artículos.",
            "warning",
        )
    else:
        flash(f"Categoría «{categoria.nombre}» desactivada correctamente.", "success")
    return redirect(url_for("catalogos.listar_categorias"))


@bp.route("/categorias/<int:id>/activar", methods=["POST"])
@roles_requeridos(*GESTION)
def activar_categoria(id):
    categoria = db.get_or_404(Categoria, id)
    servicio.cambiar_activo_categoria(categoria, True)
    flash(f"Categoría «{categoria.nombre}» activada correctamente.", "success")
    return redirect(url_for("catalogos.listar_categorias"))


# ----------------------------------------------------------------- ubicaciones
@bp.route("/ubicaciones/")
@roles_requeridos(*RolCodigo.TODOS)
def listar_ubicaciones():
    return _listar_catalogo(
        tipo="ubicaciones",
        titulo="Ubicaciones",
        endpoint_listar="catalogos.listar_ubicaciones",
        endpoint_crear="catalogos.crear_ubicacion",
        endpoint_editar="catalogos.editar_ubicacion",
        endpoint_activar="catalogos.activar_ubicacion",
        endpoint_desactivar="catalogos.desactivar_ubicacion",
    )


@bp.route("/ubicaciones/nueva", methods=["GET", "POST"])
@roles_requeridos(*GESTION)
def crear_ubicacion():
    form = UbicacionForm()
    if form.validate_on_submit():
        try:
            ubicacion = servicio.crear_ubicacion(
                form.nombre.data, form.descripcion.data
            )
        except servicio.ErrorCatalogo as error:
            flash(str(error), "danger")
        else:
            flash(f"Ubicación «{ubicacion.nombre}» creada correctamente.", "success")
            return redirect(url_for("catalogos.listar_ubicaciones"))
    return render_template(
        "catalogos/formulario.html",
        form=form,
        titulo="Nueva ubicación",
        subtitulo="Las ubicaciones indican dónde se encuentra cada artículo.",
        url_cancelar=url_for("catalogos.listar_ubicaciones"),
        entidad=None,
        tipo="ubicación",
    )


@bp.route("/ubicaciones/<int:id>/editar", methods=["GET", "POST"])
@roles_requeridos(*GESTION)
def editar_ubicacion(id):
    ubicacion = db.get_or_404(Ubicacion, id)
    form = UbicacionForm(obj=ubicacion, ubicacion_id=ubicacion.id)
    if form.validate_on_submit():
        try:
            servicio.actualizar_ubicacion(
                ubicacion, form.nombre.data, form.descripcion.data
            )
        except servicio.ErrorCatalogo as error:
            flash(str(error), "danger")
        else:
            flash(f"Ubicación «{ubicacion.nombre}» actualizada correctamente.", "success")
            return redirect(url_for("catalogos.listar_ubicaciones"))
    return render_template(
        "catalogos/formulario.html",
        form=form,
        titulo="Editar ubicación",
        subtitulo="Los artículos existentes conservan esta ubicación.",
        url_cancelar=url_for("catalogos.listar_ubicaciones"),
        entidad=ubicacion,
        tipo="ubicación",
    )


@bp.route("/ubicaciones/<int:id>/desactivar", methods=["POST"])
@roles_requeridos(*GESTION)
def desactivar_ubicacion(id):
    ubicacion = db.get_or_404(Ubicacion, id)
    servicio.cambiar_activo_ubicacion(ubicacion, False)
    total = servicio.contar_articulos_de_ubicacion(ubicacion.id)
    if total:
        flash(
            f"Ubicación «{ubicacion.nombre}» desactivada. "
            f"{total} artículo(s) la conservan; no podrá usarse en nuevos artículos.",
            "warning",
        )
    else:
        flash(f"Ubicación «{ubicacion.nombre}» desactivada correctamente.", "success")
    return redirect(url_for("catalogos.listar_ubicaciones"))


@bp.route("/ubicaciones/<int:id>/activar", methods=["POST"])
@roles_requeridos(*GESTION)
def activar_ubicacion(id):
    ubicacion = db.get_or_404(Ubicacion, id)
    servicio.cambiar_activo_ubicacion(ubicacion, True)
    flash(f"Ubicación «{ubicacion.nombre}» activada correctamente.", "success")
    return redirect(url_for("catalogos.listar_ubicaciones"))
