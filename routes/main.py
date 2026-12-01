"""Blueprint `main` (arquitectura). Solo inicio y comprobación de salud."""
from flask import Blueprint, jsonify, render_template

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    return render_template("main/index.html")


@bp.route("/salud")
def salud():
    return jsonify(estado="ok")
