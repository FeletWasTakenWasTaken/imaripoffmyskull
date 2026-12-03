"""Formularios de catálogos. Propietario: módulo de catálogos."""
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from services import catalogos as servicio


class _CatalogoBaseForm(FlaskForm):
    nombre = StringField(
        "Nombre",
        validators=[DataRequired(message="Ingrese el nombre.")],
    )
    descripcion = TextAreaField(
        "Descripción",
        validators=[
            Optional(),
            Length(max=200, message="La descripción no puede superar los 200 caracteres."),
        ],
        render_kw={"rows": 3},
    )


class CategoriaForm(_CatalogoBaseForm):
    nombre = StringField(
        "Nombre",
        validators=[
            DataRequired(message="Ingrese el nombre de la categoría."),
            Length(max=80, message="El nombre no puede superar los 80 caracteres."),
        ],
    )

    def __init__(self, *args, categoria_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._categoria_id = categoria_id

    def validate_nombre(self, campo):
        valor = servicio.normalizar_nombre(campo.data)
        if servicio.nombre_categoria_en_uso(valor, self._categoria_id):
            raise ValidationError(servicio.MSG_CATEGORIA_DUPLICADA)


class UbicacionForm(_CatalogoBaseForm):
    nombre = StringField(
        "Nombre",
        validators=[
            DataRequired(message="Ingrese el nombre de la ubicación."),
            Length(max=100, message="El nombre no puede superar los 100 caracteres."),
        ],
    )

    def __init__(self, *args, ubicacion_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._ubicacion_id = ubicacion_id

    def validate_nombre(self, campo):
        valor = servicio.normalizar_nombre(campo.data)
        if servicio.nombre_ubicacion_en_uso(valor, self._ubicacion_id):
            raise ValidationError(servicio.MSG_UBICACION_DUPLICADA)
