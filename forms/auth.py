"""Formularios de autenticación. Propietario: módulo de autenticación y usuarios."""
from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField
from wtforms.validators import DataRequired, Length


class LoginForm(FlaskForm):
    identificador = StringField(
        "Usuario o correo electrónico",
        validators=[
            DataRequired(message="Ingrese su usuario o correo electrónico."),
            Length(max=120, message="El dato ingresado es demasiado largo."),
        ],
        render_kw={"autofocus": True, "autocomplete": "username"},
    )
    password = PasswordField(
        "Contraseña",
        validators=[
            DataRequired(message="Ingrese su contraseña."),
            Length(max=128, message="La contraseña ingresada es demasiado larga."),
        ],
        render_kw={"autocomplete": "current-password"},
    )
    recordarme = BooleanField("Mantener la sesión iniciada")
