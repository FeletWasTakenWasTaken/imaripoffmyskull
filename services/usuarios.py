"""Lógica de negocio de autenticación y administración de usuarios.

Propietario: módulo de autenticación y usuarios. Las rutas deben ser delgadas y
delegar aquí las reglas. Todos los errores de regla se expresan con `ErrorUsuario`
(o subclases): su mensaje es apto para mostrarse tal cual al usuario.

Garantía de "siempre queda un administrador": quien administra debe ser un
administrador activo y no puede desactivarse, eliminarse ni quitarse el rol a sí
mismo; por lo tanto el actor siempre sigue siendo un administrador activo.
Si ocurriera un bloqueo real, se recupera con `flask --app app auth crear-admin`.
"""
import re
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import Movimiento, Rol, RolCodigo, Usuario

# --- Mensajes reutilizados por formularios y pruebas ---
MSG_CREDENCIALES = "Usuario o contraseña incorrectos."
MSG_CUENTA_DESACTIVADA = "Su cuenta está desactivada. Comuníquese con un administrador."
MSG_USERNAME_EN_USO = "Ese nombre de usuario ya está en uso."
MSG_EMAIL_EN_USO = "Ese correo electrónico ya está registrado."
MSG_SIN_PERMISO = "No tiene permisos para administrar usuarios."

_USERNAME_RE = re.compile(r"^[a-z0-9_.-]+$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErrorUsuario(Exception):
    """Regla de negocio incumplida. El mensaje se muestra al usuario."""


class CredencialesInvalidas(ErrorUsuario):
    pass


class CuentaDesactivada(ErrorUsuario):
    pass


class SinPermiso(ErrorUsuario):
    pass


# ---------------------------------------------------------------- normalización
def normalizar_nombre(valor):
    return " ".join((valor or "").split())


def normalizar_email(valor):
    return (valor or "").strip().lower()


def normalizar_username(valor):
    return (valor or "").strip().lower()


# ------------------------------------------------------------------ validaciones
def validar_username(username):
    """Devuelve un mensaje de error o None. Espera el valor ya normalizado."""
    if not 3 <= len(username) <= 50:
        return "El nombre de usuario debe tener entre 3 y 50 caracteres."
    if not _USERNAME_RE.match(username):
        return "El nombre de usuario solo puede contener letras, números, punto, guion y guion bajo."
    return None


def validar_email(email):
    if not email:
        return "Ingrese el correo electrónico."
    if len(email) > 120 or not _EMAIL_RE.match(email):
        return "Ingrese un correo electrónico válido."
    return None


def validar_password(password):
    """Política: 8 a 128 caracteres, con al menos una letra y un número."""
    if not 8 <= len(password or "") <= 128:
        return "La contraseña debe tener entre 8 y 128 caracteres."
    if not (re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", password) and re.search(r"\d", password)):
        return "La contraseña debe incluir al menos una letra y un número."
    return None


def email_en_uso(email, excluir_id=None):
    consulta = db.select(Usuario.id).where(func.lower(Usuario.email) == email)
    if excluir_id is not None:
        consulta = consulta.where(Usuario.id != excluir_id)
    return db.session.scalar(consulta) is not None


def username_en_uso(username, excluir_id=None):
    consulta = db.select(Usuario.id).where(func.lower(Usuario.username) == username)
    if excluir_id is not None:
        consulta = consulta.where(Usuario.id != excluir_id)
    return db.session.scalar(consulta) is not None


def _validar_datos_basicos(nombre, email, username, excluir_id=None):
    if not nombre:
        raise ErrorUsuario("Ingrese el nombre completo.")
    if len(nombre) > 100:
        raise ErrorUsuario("El nombre no puede superar los 100 caracteres.")
    for mensaje in (validar_email(email), validar_username(username)):
        if mensaje:
            raise ErrorUsuario(mensaje)
    if email_en_uso(email, excluir_id):
        raise ErrorUsuario(MSG_EMAIL_EN_USO)
    if username_en_uso(username, excluir_id):
        raise ErrorUsuario(MSG_USERNAME_EN_USO)


def _obtener_rol(rol_id):
    rol = db.session.get(Rol, rol_id) if rol_id is not None else None
    if rol is None:
        raise ErrorUsuario("El rol seleccionado no existe.")
    return rol


def _exigir_admin(actor):
    if actor is None or not actor.activo or not actor.tiene_rol(RolCodigo.ADMINISTRADOR):
        raise SinPermiso(MSG_SIN_PERMISO)


def _guardar():
    """Confirma la transacción; ante una colisión de unicidad deshace y avisa."""
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ErrorUsuario("No se pudo guardar: el nombre de usuario o el correo ya existen.")


# --------------------------------------------------------------- autenticación
@lru_cache(maxsize=1)
def _hash_falso():
    return generate_password_hash("contraseña-que-no-existe-1")


def buscar_por_identificador(identificador):
    """Busca por nombre de usuario o correo, sin distinguir mayúsculas."""
    valor = (identificador or "").strip().lower()
    if not valor:
        return None
    return db.session.scalar(
        db.select(Usuario).where(
            or_(func.lower(Usuario.username) == valor, func.lower(Usuario.email) == valor)
        )
    )


def autenticar(identificador, password):
    """Devuelve el Usuario si las credenciales son válidas y la cuenta está activa.

    Usuario inexistente y contraseña errónea producen el mismo mensaje (no revela
    qué cuentas existen) y consumen un tiempo similar. El aviso de cuenta
    desactivada solo se da tras acertar la contraseña.
    """
    password = password or ""
    usuario = buscar_por_identificador(identificador)
    if usuario is None:
        check_password_hash(_hash_falso(), password)
        raise CredencialesInvalidas(MSG_CREDENCIALES)
    if not usuario.check_password(password):
        raise CredencialesInvalidas(MSG_CREDENCIALES)
    if not usuario.activo:
        raise CuentaDesactivada(MSG_CUENTA_DESACTIVADA)
    return usuario


def registrar_acceso(usuario):
    usuario.ultimo_acceso = datetime.now(timezone.utc)
    db.session.commit()


# ------------------------------------------------------------------------ CRUD
def consultar_usuarios(q="", rol_id=None, estado=""):
    """Devuelve un `select` listo para paginar. estado: 'activos' | 'inactivos' | ''."""
    consulta = db.select(Usuario).options(joinedload(Usuario.rol))
    if q:
        consulta = consulta.where(
            or_(
                Usuario.nombre.icontains(q, autoescape=True),
                Usuario.username.icontains(q, autoescape=True),
                Usuario.email.icontains(q, autoescape=True),
            )
        )
    if rol_id:
        consulta = consulta.where(Usuario.rol_id == rol_id)
    if estado == "activos":
        consulta = consulta.where(Usuario.activo.is_(True))
    elif estado == "inactivos":
        consulta = consulta.where(Usuario.activo.is_(False))
    return consulta.order_by(Usuario.nombre, Usuario.id)


def crear_usuario(*, nombre, email, username, password, rol_id, activo=True):
    """Crea un usuario. Solo invocar desde rutas protegidas o desde la CLI."""
    nombre = normalizar_nombre(nombre)
    email = normalizar_email(email)
    username = normalizar_username(username)
    _validar_datos_basicos(nombre, email, username)
    mensaje = validar_password(password)
    if mensaje:
        raise ErrorUsuario(mensaje)
    rol = _obtener_rol(rol_id)

    usuario = Usuario(
        nombre=nombre, email=email, username=username, rol_id=rol.id, activo=bool(activo)
    )
    usuario.set_password(password)
    db.session.add(usuario)
    _guardar()
    return usuario


def actualizar_usuario(usuario, *, actor, nombre, email, username, rol_id, password=None):
    """Actualiza datos y rol. `password` vacío/None conserva la contraseña actual."""
    _exigir_admin(actor)
    nombre = normalizar_nombre(nombre)
    email = normalizar_email(email)
    username = normalizar_username(username)
    _validar_datos_basicos(nombre, email, username, excluir_id=usuario.id)
    rol = _obtener_rol(rol_id)
    if usuario.id == actor.id and rol.id != usuario.rol_id:
        raise ErrorUsuario("No puede cambiar su propio rol. Pídale a otro administrador que lo haga.")
    if password:
        mensaje = validar_password(password)
        if mensaje:
            raise ErrorUsuario(mensaje)

    # Todas las validaciones pasaron: recién ahora se modifica el objeto.
    usuario.nombre = nombre
    usuario.email = email
    usuario.username = username
    usuario.rol_id = rol.id
    if password:
        usuario.set_password(password)
    _guardar()
    return usuario


def cambiar_activo(usuario, activo, *, actor):
    _exigir_admin(actor)
    if usuario.id == actor.id and not activo:
        raise ErrorUsuario("No puede desactivar su propia cuenta.")
    usuario.activo = bool(activo)
    _guardar()
    return usuario


def eliminar_usuario(usuario, *, actor):
    """Elimina solo cuentas sin historial. Si tiene movimientos, debe desactivarse."""
    _exigir_admin(actor)
    if usuario.id == actor.id:
        raise ErrorUsuario("No puede eliminar su propia cuenta.")
    username = usuario.username
    movimientos = db.session.scalar(
        db.select(func.count(Movimiento.id)).where(Movimiento.usuario_id == usuario.id)
    )
    if movimientos:
        raise ErrorUsuario(
            f"No se puede eliminar a «{username}» porque tiene movimientos registrados. "
            "Desactive la cuenta en su lugar."
        )
    db.session.delete(usuario)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ErrorUsuario(
            f"No se puede eliminar a «{username}» porque tiene registros asociados. "
            "Desactive la cuenta en su lugar."
        )
