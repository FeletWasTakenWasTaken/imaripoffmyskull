"""Blueprint `main` (arquitectura). Inicio (requiere sesión, CA-005) y comprobación de salud (pública)."""
from flask import Blueprint, jsonify, render_template
from flask_login import login_required

bp = Blueprint("main", __name__)


@bp.route("/")
@login_required
def index():
    return render_template("main/index.html")


@bp.route("/salud")
def salud():
    return jsonify(estado="ok")
