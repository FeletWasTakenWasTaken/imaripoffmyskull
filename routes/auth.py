"""Blueprint `auth`: inicio y cierre de sesión. Propietario: módulo de autenticación y usuarios.

Endpoints (reservados por el contrato): auth.login, auth.logout
CLI de arranque: flask --app app auth crear-admin
"""
from urllib.parse import urlparse

import click
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user

from extensions import db
from forms.auth import LoginForm
from models import Rol, RolCodigo
from services import usuarios as servicio

bp = Blueprint("auth", __name__, url_prefix="/auth")


def destino_seguro(destino):
    """Devuelve `destino` solo si es una ruta interna (evita open redirect); si no, None."""
    if not destino or any(ord(caracter) < 32 for caracter in destino):
        return None
    partes = urlparse(destino)
    if partes.scheme or partes.netloc:
        return None
    if not destino.startswith("/") or destino.startswith("//") or "\\" in destino:
        return None
    return destino


@bp.app_context_processor
def _inyectar_roles():
    """Expone `RolCodigo` en todas las plantillas (evita literales de rol en el HTML)."""
    return {"RolCodigo": RolCodigo}


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        try:
            usuario = servicio.autenticar(form.identificador.data, form.password.data)
        except servicio.ErrorUsuario as error:
            flash(str(error), "danger")
        else:
            login_user(usuario, remember=form.recordarme.data)
            servicio.registrar_acceso(usuario)
            flash(f"Bienvenido/a, {usuario.nombre}.", "success")
            return redirect(destino_seguro(request.args.get("next")) or url_for("main.index"))
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
def logout():
    """Solo POST (con token CSRF) para que un enlace ajeno no pueda cerrar la sesión."""
    if current_user.is_authenticated:
        logout_user()
        flash("Sesión cerrada correctamente.", "info")
    return redirect(url_for("auth.login"))


@bp.cli.command("crear-admin")
@click.option("--nombre", prompt="Nombre completo", help="Nombre completo del administrador.")
@click.option("--email", prompt="Correo electrónico", help="Correo electrónico.")
@click.option("--username", prompt="Nombre de usuario", help="Nombre de usuario.")
@click.password_option("--password", prompt="Contraseña", help="Contraseña (se pide oculta).")
def crear_admin(nombre, email, username, password):
    """Crea un Administrador activo (primer arranque o recuperación de acceso)."""
    rol = db.session.scalar(db.select(Rol).filter_by(codigo=RolCodigo.ADMINISTRADOR))
    if rol is None:
        raise click.ClickException("No existen los roles. Ejecute primero: flask --app app init-db")
    try:
        usuario = servicio.crear_usuario(
            nombre=nombre, email=email, username=username, password=password, rol_id=rol.id
        )
    except servicio.ErrorUsuario as error:
        raise click.ClickException(str(error))
    click.echo(f"Administrador «{usuario.username}» creado correctamente.")
