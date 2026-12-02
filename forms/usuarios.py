"""Formularios de administración de usuarios. Propietario: módulo de autenticación y usuarios."""
from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, SelectField, StringField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional, ValidationError

from extensions import db
from models import Rol
from services import usuarios as servicio


def _validar_password(_form, campo):
    mensaje = servicio.validar_password(campo.data or "")
    if mensaje:
        raise ValidationError(mensaje)


class _SelectRol(SelectField):
    def pre_validate(self, form):
        if self.data not in [valor for valor, _etiqueta in self.choices]:
            raise ValidationError("Seleccione un rol válido.")


class _UsuarioBaseForm(FlaskForm):
    nombre = StringField(
        "Nombre completo",
        validators=[
            DataRequired(message="Ingrese el nombre completo."),
            Length(max=100, message="El nombre no puede superar los 100 caracteres."),
        ],
    )
    email = StringField(
        "Correo electrónico",
        validators=[
            DataRequired(message="Ingrese el correo electrónico."),
            Length(max=120, message="El correo no puede superar los 120 caracteres."),
            Email(message="Ingrese un correo electrónico válido."),
        ],
        render_kw={"autocomplete": "off"},
    )
    username = StringField(
        "Nombre de usuario",
        validators=[DataRequired(message="Ingrese el nombre de usuario.")],
        render_kw={"autocomplete": "off"},
    )
    rol_id = _SelectRol("Rol", coerce=int, validators=[DataRequired(message="Seleccione un rol.")])

    def __init__(self, *args, usuario_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._usuario_id = usuario_id  # None al crear; id del usuario al editar
        roles = db.session.scalars(db.select(Rol).order_by(Rol.id)).all()
        self.rol_id.choices = [(rol.id, rol.nombre) for rol in roles]

    def validate_username(self, campo):
        valor = servicio.normalizar_username(campo.data)
        mensaje = servicio.validar_username(valor)
        if mensaje:
            raise ValidationError(mensaje)
        if servicio.username_en_uso(valor, self._usuario_id):
            raise ValidationError(servicio.MSG_USERNAME_EN_USO)

    def validate_email(self, campo):
        valor = servicio.normalizar_email(campo.data)
        if servicio.email_en_uso(valor, self._usuario_id):
            raise ValidationError(servicio.MSG_EMAIL_EN_USO)


class UsuarioCrearForm(_UsuarioBaseForm):
    password = PasswordField(
        "Contraseña",
        validators=[DataRequired(message="Ingrese una contraseña."), _validar_password],
        render_kw={"autocomplete": "new-password"},
    )
    confirmar_password = PasswordField(
        "Confirmar contraseña",
        validators=[EqualTo("password", message="Las contraseñas no coinciden.")],
        render_kw={"autocomplete": "new-password"},
    )
    activo = BooleanField("Cuenta activa", default=True)


class UsuarioEditarForm(_UsuarioBaseForm):
    password = PasswordField(
        "Nueva contraseña (opcional)",
        validators=[Optional(), _validar_password],
        render_kw={"autocomplete": "new-password"},
    )
    confirmar_password = PasswordField(
        "Confirmar nueva contraseña",
        validators=[EqualTo("password", message="Las contraseñas no coinciden.")],
        render_kw={"autocomplete": "new-password"},
    )
