"""Blueprint `movimientos`: historial y operaciones de inventario.

La autorización se aplica en el servidor con el decorador del módulo de
autenticación. Las rutas sólo orquestan formularios y delegan las reglas en
``services/movimientos.py``.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from forms.movimientos import (
    BajaForm,
    DevolucionForm,
    EntradaForm,
    PrestamoForm,
    ReparacionForm,
    RetornoReparacionForm,
    SalidaForm,
    TrasladoForm,
)
from models import Articulo, Movimiento, RolCodigo, TipoMovimiento, Ubicacion
from services import movimientos as servicio
from utils.decoradores import roles_requeridos

bp = Blueprint("movimientos", __name__, url_prefix="/movimientos")

POR_PAGINA = 20

ESCRITURA = (RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO)
REPARACIONES = (
    RolCodigo.ADMINISTRADOR,
    RolCodigo.ENCARGADO,
    RolCodigo.TECNICO,
)


def _render_formulario(form, *, titulo, subtitulo, ayudas=None):
    return render_template(
        "movimientos/formulario.html",
        form=form,
        titulo=titulo,
        subtitulo=subtitulo,
        url_cancelar=url_for("movimientos.listar"),
        ayudas=ayudas or {},
    )


def _preseleccionar_articulo(form, *, ajustar_cantidad=False):
    if request.method != "GET":
        return
    articulo_id = request.args.get("articulo_id", type=int)
    if not articulo_id:
        return
    form.articulo_id.data = articulo_id
    articulo = db.session.get(Articulo, articulo_id)
    if articulo is None:
        return
    if hasattr(form, "ubicacion_origen_id"):
        form.ubicacion_origen_id.data = articulo.ubicacion_id
    if ajustar_cantidad and hasattr(form, "cantidad"):
        form.cantidad.data = 1 if articulo.es_equipo else max(articulo.cantidad, 1)


def _obtener_articulo(form):
    return db.session.get(Articulo, form.articulo_id.data)


# ---------------------------------------------------------------------------
# Consulta
# ---------------------------------------------------------------------------
@bp.route("/")
@roles_requeridos(*RolCodigo.TODOS)
def listar():
    q = request.args.get("q", "").strip()
    tipo = request.args.get("tipo", "").strip()
    usuario_id = request.args.get("usuario", type=int)
    articulo_id = request.args.get("articulo_id", type=int)
    desde_texto = request.args.get("desde", "").strip()
    hasta_texto = request.args.get("hasta", "").strip()
    pagina = request.args.get("pagina", 1, type=int)

    consulta = servicio.consultar_movimientos(
        q=q,
        tipo=tipo,
        usuario_id=usuario_id,
        articulo_id=articulo_id,
        desde=servicio.parsear_fecha_filtro(desde_texto),
        hasta=servicio.parsear_fecha_filtro(hasta_texto),
    )
    paginacion = db.paginate(
        consulta, page=pagina, per_page=POR_PAGINA, error_out=False
    )
    return render_template(
        "movimientos/lista.html",
        paginacion=paginacion,
        q=q,
        tipo=tipo,
        usuario_id=usuario_id,
        articulo_id=articulo_id,
        desde=desde_texto,
        hasta=hasta_texto,
        tipos=TipoMovimiento.CHOICES,
        usuarios=servicio.listar_usuarios(),
        articulo=db.session.get(Articulo, articulo_id) if articulo_id else None,
        puede_escribir=current_user.tiene_rol(*ESCRITURA),
        puede_reparar=current_user.tiene_rol(*REPARACIONES),
    )


@bp.route("/<int:id>")
@roles_requeridos(*RolCodigo.TODOS)
def detalle(id):
    movimiento = db.get_or_404(Movimiento, id)
    return render_template(
        "movimientos/detalle.html",
        movimiento=movimiento,
        puede_escribir=current_user.tiene_rol(*ESCRITURA),
        puede_reparar=current_user.tiene_rol(*REPARACIONES),
    )


@bp.route("/prestamos")
@roles_requeridos(*RolCodigo.TODOS)
def prestamos():
    estado = request.args.get("estado", "pendientes").strip()
    if estado not in ("pendientes", "vencidos", "devueltos"):
        estado = "pendientes"
    q = request.args.get("q", "").strip()
    pagina = request.args.get("pagina", 1, type=int)
    consulta = servicio.consultar_prestamos(estado=estado, q=q)
    paginacion = db.paginate(
        consulta, page=pagina, per_page=POR_PAGINA, error_out=False
    )
    return render_template(
        "movimientos/prestamos.html",
        paginacion=paginacion,
        estado=estado,
        q=q,
        hoy=servicio.hoy_utc(),
        puede_escribir=current_user.tiene_rol(*ESCRITURA),
    )


# ---------------------------------------------------------------------------
# Operaciones
# ---------------------------------------------------------------------------
@bp.route("/entrada", methods=["GET", "POST"])
@roles_requeridos(*ESCRITURA)
def entrada():
    form = EntradaForm()
    _preseleccionar_articulo(form, ajustar_cantidad=True)
    if form.validate_on_submit():
        try:
            movimiento = servicio.registrar_entrada(
                articulo=_obtener_articulo(form),
                usuario=current_user,
                cantidad=form.cantidad.data,
                fecha=form.fecha.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Entrada registrada correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Registrar entrada",
        subtitulo="Incorpore existencias o registre la incorporación inicial de un equipo.",
        ayudas={
            "cantidad": "En un equipo debe ser 1. En consumibles suma al lote.",
            "articulo": "No se admiten artículos dados de baja.",
        },
    )


@bp.route("/salida", methods=["GET", "POST"])
@roles_requeridos(*ESCRITURA)
def salida():
    form = SalidaForm()
    _preseleccionar_articulo(form, ajustar_cantidad=True)
    if form.validate_on_submit():
        try:
            movimiento = servicio.registrar_salida(
                articulo=_obtener_articulo(form),
                usuario=current_user,
                cantidad=form.cantidad.data,
                fecha=form.fecha.data,
                responsable=form.responsable.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Salida registrada correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Registrar salida",
        subtitulo=(
            "Retire existencias del inventario. No es una baja definitiva: el registro "
            "se conserva fuera de servicio y puede reingresar con una entrada."
        ),
        ayudas={
            "cantidad": (
                "No puede superar las existencias disponibles. En consumibles se "
                "admiten cantidades parciales."
            ),
            "articulo": (
                "Los equipos prestados o en reparación no pueden retirarse. "
                "Para una baja definitiva use la operación Baja."
            ),
        },
    )


@bp.route("/prestamo", methods=["GET", "POST"])
@roles_requeridos(*ESCRITURA)
def prestamo():
    form = PrestamoForm()
    _preseleccionar_articulo(form)
    if form.validate_on_submit():
        try:
            movimiento = servicio.registrar_prestamo(
                articulo=_obtener_articulo(form),
                usuario=current_user,
                responsable=form.responsable.data,
                fecha=form.fecha.data,
                fecha_esperada_devolucion=form.fecha_esperada_devolucion.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Préstamo registrado correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Registrar préstamo",
        subtitulo="Sólo equipos individuales disponibles. La fecha esperada es obligatoria.",
        ayudas={
            "fecha_esperada_devolucion": "Se usa para consultar préstamos pendientes y vencidos.",
            "responsable": "Persona que recibe físicamente el equipo.",
        },
    )


@bp.route("/devolucion", methods=["GET", "POST"])
@roles_requeridos(*ESCRITURA)
def devolucion():
    form = DevolucionForm()
    if request.method == "GET":
        prestamo_id = request.args.get("prestamo_id", type=int)
        if prestamo_id:
            form.prestamo_id.data = prestamo_id
    if form.validate_on_submit():
        try:
            prestamo = servicio.obtener_prestamo(form.prestamo_id.data)
            movimiento = servicio.registrar_devolucion(
                prestamo=prestamo,
                usuario=current_user,
                fecha=form.fecha.data,
                responsable=form.responsable.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Devolución registrada correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Registrar devolución",
        subtitulo="Seleccione el préstamo pendiente. Cada préstamo admite una única devolución.",
    )


@bp.route("/traslado", methods=["GET", "POST"])
@roles_requeridos(*ESCRITURA)
def traslado():
    form = TrasladoForm()
    _preseleccionar_articulo(form, ajustar_cantidad=True)
    if form.validate_on_submit():
        try:
            movimiento = servicio.registrar_traslado(
                articulo=_obtener_articulo(form),
                ubicacion_origen=db.session.get(
                    Ubicacion, form.ubicacion_origen_id.data
                ),
                ubicacion_destino=db.session.get(
                    Ubicacion, form.ubicacion_destino_id.data
                ),
                usuario=current_user,
                cantidad=form.cantidad.data,
                fecha=form.fecha.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Traslado registrado correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Registrar traslado",
        subtitulo="Cambie la ubicación de un equipo o de una cantidad de un lote de consumibles.",
        ayudas={
            "cantidad": (
                "En equipos debe ser 1. En consumibles, si es menor que el lote, "
                "se crea un nuevo lote en el destino."
            ),
            "ubicacion_origen_id": "Debe coincidir con la ubicación actual del artículo.",
        },
    )


@bp.route("/reparacion", methods=["GET", "POST"])
@roles_requeridos(*REPARACIONES)
def reparacion():
    form = ReparacionForm()
    _preseleccionar_articulo(form)
    if form.validate_on_submit():
        try:
            movimiento = servicio.registrar_reparacion(
                articulo=_obtener_articulo(form),
                usuario=current_user,
                fecha=form.fecha.data,
                responsable=form.responsable.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Envío a reparación registrado correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Enviar a reparación",
        subtitulo="Sólo equipos individuales disponibles. Los consumibles no se reparan por este mecanismo.",
    )


@bp.route("/retorno-reparacion", methods=["GET", "POST"])
@roles_requeridos(*REPARACIONES)
def retorno_reparacion():
    form = RetornoReparacionForm()
    if request.method == "GET":
        reparacion_id = request.args.get("reparacion_id", type=int)
        if reparacion_id:
            form.reparacion_id.data = reparacion_id
    if form.validate_on_submit():
        try:
            reparacion_origen = servicio.obtener_reparacion(form.reparacion_id.data)
            movimiento = servicio.registrar_retorno_reparacion(
                reparacion=reparacion_origen,
                usuario=current_user,
                fecha=form.fecha.data,
                resultado=form.resultado.data,
                responsable=form.responsable.data,
                observaciones=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Retorno de reparación registrado correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Registrar retorno de reparación",
        subtitulo="Cierra un envío a reparación pendiente y registra el diagnóstico en observaciones.",
        ayudas={
            "resultado": "Disponible si el equipo vuelve a operar; fuera de servicio si no.",
        },
    )


@bp.route("/baja", methods=["GET", "POST"])
@roles_requeridos(*ESCRITURA)
def baja():
    form = BajaForm()
    _preseleccionar_articulo(form, ajustar_cantidad=True)
    if form.validate_on_submit():
        try:
            movimiento = servicio.registrar_baja(
                articulo=_obtener_articulo(form),
                usuario=current_user,
                cantidad=form.cantidad.data,
                fecha=form.fecha.data,
                motivo=form.observaciones.data,
            )
        except servicio.ErrorMovimiento as error:
            flash(str(error), "danger")
        else:
            flash("Baja definitiva registrada correctamente.", "success")
            return redirect(url_for("movimientos.detalle", id=movimiento.id))
    return _render_formulario(
        form,
        titulo="Registrar baja definitiva",
        subtitulo=(
            "Baja definitiva: el artículo y su historial se conservan, pero ya no vuelve "
            "al inventario. No se puede dar de baja un equipo prestado o en reparación."
        ),
        ayudas={
            "cantidad": (
                "En equipos se registra la unidad individual. En consumibles indique "
                "la cantidad afectada; el resto del lote sigue operativo."
            ),
        },
    )
