"""Blueprint `main`: panel de control (requiere sesión, CA-005) y salud pública."""
from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required

from models import RolCodigo
from services import informes as servicio

bp = Blueprint("main", __name__)

GESTION = (RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO)
REPARACIONES = GESTION + (RolCodigo.TECNICO,)

INDICADORES = (
    (
        "registros_articulos",
        "Registros de artículos",
        "secondary",
        "Todas las filas del inventario, incluidas las dadas de baja.",
    ),
    (
        "unidades_inventario",
        "Unidades en inventario",
        "primary",
        "Suma de cantidades de artículos no dados de baja. No es la cantidad de registros.",
    ),
    (
        "disponibles",
        "Artículos disponibles",
        "success",
        "Registros no dados de baja en estado disponible.",
    ),
    (
        "stock_bajo",
        "Con stock bajo",
        "warning",
        "Registros no dados de baja con stock mínimo configurado y cantidad igual o inferior.",
    ),
    (
        "fuera_de_servicio",
        "Fuera de servicio",
        "secondary",
        "Registros no dados de baja retirados del servicio.",
    ),
    (
        "en_reparacion",
        "Equipos en reparación",
        "warning",
        "Registros no dados de baja en estado en reparación.",
    ),
    (
        "prestamos_pendientes",
        "Préstamos pendientes",
        "info",
        "Préstamos sin devolución registrada.",
    ),
    (
        "prestamos_vencidos",
        "Préstamos vencidos",
        "danger",
        "Préstamos pendientes con fecha esperada anterior a hoy.",
    ),
)


@bp.route("/")
@login_required
def index():
    resumen = servicio.resumen_panel()
    indicadores = [
        {
            "clave": clave,
            "titulo": titulo,
            "clase": clase,
            "definicion": definicion,
            "valor": resumen[clave],
        }
        for clave, titulo, clase, definicion in INDICADORES
    ]
    return render_template(
        "main/index.html",
        indicadores=indicadores,
        movimientos=servicio.movimientos_recientes(8),
        puede_gestionar=current_user.tiene_rol(*GESTION),
        puede_reparar=current_user.tiene_rol(*REPARACIONES),
    )


@bp.route("/salud")
def salud():
    return jsonify(estado="ok")
