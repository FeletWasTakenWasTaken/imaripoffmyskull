"""Blueprint `usuarios`: administración de cuentas. Propietario: módulo de autenticación y usuarios.

Todas las rutas exigen el rol Administrador (403 para cualquier otro rol).

Endpoints: usuarios.listar, usuarios.crear, usuarios.editar,
           usuarios.activar, usuarios.desactivar, usuarios.eliminar
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from forms.usuarios import UsuarioCrearForm, UsuarioEditarForm
from models import Rol, Usuario
from routes.auth import destino_seguro
from services import usuarios as servicio
from utils.decoradores import administrador_requerido

bp = Blueprint("usuarios", __name__, url_prefix="/usuarios")

POR_PAGINA = 10


def _volver():
    destino = destino_seguro(request.form.get("volver")) or url_for("usuarios.listar")
    return redirect(destino)


@bp.route("/")
@administrador_requerido
def listar():
    q = request.args.get("q", "").strip()
    rol_id = request.args.get("rol", type=int)
    estado = request.args.get("estado", "")
    pagina = request.args.get("pagina", 1, type=int)

    consulta = servicio.consultar_usuarios(q=q, rol_id=rol_id, estado=estado)
    paginacion = db.paginate(consulta, page=pagina, per_page=POR_PAGINA, error_out=False)
    roles = db.session.scalars(db.select(Rol).order_by(Rol.id)).all()
    return render_template(
        "usuarios/lista.html",
        paginacion=paginacion, roles=roles, q=q, rol_id=rol_id, estado=estado,
    )


@bp.route("/nuevo", methods=["GET", "POST"])
@administrador_requerido
def crear():
    form = UsuarioCrearForm()
    if form.validate_on_submit():
        try:
            usuario = servicio.crear_usuario(
                nombre=form.nombre.data,
                email=form.email.data,
                username=form.username.data,
                password=form.password.data,
                rol_id=form.rol_id.data,
                activo=form.activo.data,
            )
        except servicio.ErrorUsuario as error:
            flash(str(error), "danger")
        else:
            flash(f"Usuario «{usuario.username}» creado correctamente.", "success")
            return redirect(url_for("usuarios.listar"))
    return render_template(
        "usuarios/formulario.html",
        form=form, modo="crear", usuario=None, titulo_pagina="Nuevo usuario",
    )


@bp.route("/<int:usuario_id>/editar", methods=["GET", "POST"])
@administrador_requerido
def editar(usuario_id):
    usuario = db.get_or_404(Usuario, usuario_id)
    form = UsuarioEditarForm(obj=usuario, usuario_id=usuario.id)
    es_propio = usuario.id == current_user.id
    if es_propio:
        # Nadie puede cambiarse su propio rol: el selector se muestra bloqueado.
        form.rol_id.render_kw = {"disabled": True}

    if form.validate_on_submit():
        try:
            servicio.actualizar_usuario(
                usuario,
                actor=current_user,
                nombre=form.nombre.data,
                email=form.email.data,
                username=form.username.data,
                rol_id=form.rol_id.data,
                password=form.password.data,
            )
        except servicio.ErrorUsuario as error:
            flash(str(error), "danger")
        else:
            flash(f"Usuario «{usuario.username}» actualizado correctamente.", "success")
            return redirect(url_for("usuarios.listar"))
    return render_template(
        "usuarios/formulario.html",
        form=form, modo="editar", usuario=usuario, es_propio=es_propio,
        titulo_pagina="Editar usuario",
    )


def _cambiar_estado(usuario_id, activo):
    usuario = db.get_or_404(Usuario, usuario_id)
    try:
        servicio.cambiar_activo(usuario, activo, actor=current_user)
    except servicio.ErrorUsuario as error:
        flash(str(error), "danger")
    else:
        estado = "activada" if activo else "desactivada"
        flash(f"La cuenta de «{usuario.username}» fue {estado}.", "success")
    return _volver()


@bp.route("/<int:usuario_id>/activar", methods=["POST"])
@administrador_requerido
def activar(usuario_id):
    return _cambiar_estado(usuario_id, True)


@bp.route("/<int:usuario_id>/desactivar", methods=["POST"])
@administrador_requerido
def desactivar(usuario_id):
    return _cambiar_estado(usuario_id, False)


@bp.route("/<int:usuario_id>/eliminar", methods=["POST"])
@administrador_requerido
def eliminar(usuario_id):
    usuario = db.get_or_404(Usuario, usuario_id)
    username = usuario.username
    try:
        servicio.eliminar_usuario(usuario, actor=current_user)
    except servicio.ErrorUsuario as error:
        flash(str(error), "danger")
    else:
        flash(f"La cuenta de «{username}» fue eliminada.", "success")
    return _volver()
