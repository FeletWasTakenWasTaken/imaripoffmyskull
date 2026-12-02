"""Decoradores de autorización. Propietario: módulo de autenticación y usuarios.

Uso en cualquier módulo:

    from models import RolCodigo
    from utils.decoradores import roles_requeridos, administrador_requerido

    @bp.route("/algo")
    @roles_requeridos(RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO)
    def vista(): ...

Comportamiento:
  - sin sesión   -> redirige a auth.login (conserva ?next=)
  - rol no listado -> 403 (plantilla errores/403.html)
"""
from functools import wraps

from flask import abort
from flask_login import current_user

from extensions import login_manager
from models import RolCodigo


def roles_requeridos(*codigos):
    """Exige sesión iniciada y que el usuario tenga alguno de los roles indicados."""
    if not codigos:
        raise ValueError("roles_requeridos necesita al menos un código de rol.")
    desconocidos = [c for c in codigos if c not in RolCodigo.TODOS]
    if desconocidos:
        raise ValueError(f"Códigos de rol desconocidos: {', '.join(map(str, desconocidos))}")

    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if not current_user.tiene_rol(*codigos):
                abort(403)
            return vista(*args, **kwargs)

        return envoltura

    return decorador


# Atajo para las vistas de administración de usuarios
administrador_requerido = roles_requeridos(RolCodigo.ADMINISTRADOR)
