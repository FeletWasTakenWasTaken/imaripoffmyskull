from flask_login import UserMixin
from sqlalchemy import true
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db, login_manager
from models.base import ahora_utc


class Usuario(UserMixin, db.Model):
    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    username = db.Column(db.String(50), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)
    rol_id = db.Column(
        db.Integer, db.ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    activo = db.Column(db.Boolean, nullable=False, default=True, server_default=true())
    fecha_creacion = db.Column(db.DateTime, nullable=False, default=ahora_utc)
    ultimo_acceso = db.Column(db.DateTime)  # lo actualiza el módulo de autenticación

    rol = db.relationship("Rol", back_populates="usuarios")
    movimientos = db.relationship("Movimiento", back_populates="usuario")

    # --- Contraseñas (nunca se guarda texto plano) ---
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    # --- Flask-Login: una cuenta desactivada no puede iniciar sesión ---
    @property
    def is_active(self):
        return bool(self.activo)

    # --- Ayudas de rol (comparan por código, no por nombre visible) ---
    @property
    def rol_codigo(self):
        return self.rol.codigo if self.rol else None

    def tiene_rol(self, *codigos):
        return self.rol_codigo in codigos

    def __repr__(self):
        return f"<Usuario {self.username}>"


@login_manager.user_loader
def cargar_usuario(user_id):
    """Única definición del user_loader. Una cuenta desactivada pierde la sesión."""
    usuario = db.session.get(Usuario, int(user_id))
    if usuario is None or not usuario.activo:
        return None
    return usuario
