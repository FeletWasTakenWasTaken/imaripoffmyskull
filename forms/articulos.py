"""Formularios del módulo de artículos. Propietario: módulo de artículos."""
from flask_wtf import FlaskForm
from wtforms import IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from models import EstadoArticulo
from services import articulos as servicio


class ArticuloForm(FlaskForm):
    codigo_inventario = StringField(
        "Código de inventario",
        validators=[
            DataRequired(message="Ingrese el código de inventario."),
            Length(max=30, message="El código no puede superar los 30 caracteres."),
        ],
    )
    nombre = StringField(
        "Nombre",
        validators=[
            DataRequired(message="Ingrese el nombre del artículo."),
            Length(max=120, message="El nombre no puede superar los 120 caracteres."),
        ],
    )
    descripcion = TextAreaField(
        "Descripción",
        validators=[Optional()],
        render_kw={"rows": 3},
    )
    marca = StringField(
        "Marca",
        validators=[Optional(), Length(max=60, message="La marca no puede superar los 60 caracteres.")],
    )
    modelo = StringField(
        "Modelo",
        validators=[Optional(), Length(max=60, message="El modelo no puede superar los 60 caracteres.")],
    )
    numero_serie = StringField(
        "Número de serie",
        validators=[
            Optional(),
            Length(max=80, message="El número de serie no puede superar los 80 caracteres."),
        ],
    )
    categoria_id = SelectField(
        "Categoría",
        coerce=int,
        validators=[DataRequired(message="Seleccione una categoría.")],
    )
    ubicacion_id = SelectField(
        "Ubicación",
        coerce=int,
        validators=[DataRequired(message="Seleccione una ubicación.")],
    )
    estado = SelectField(
        "Estado",
        default=EstadoArticulo.DISPONIBLE,
        validators=[DataRequired(message="Seleccione un estado.")],
    )
    cantidad = IntegerField(
        "Cantidad",
        default=1,
        validators=[
            InputRequired(message="Ingrese la cantidad."),
            NumberRange(min=0, message="La cantidad debe ser mayor o igual a 0."),
        ],
    )
    stock_minimo = IntegerField(
        "Stock mínimo",
        default=0,
        validators=[
            InputRequired(message="Ingrese el stock mínimo."),
            NumberRange(min=0, message="El stock mínimo debe ser mayor o igual a 0."),
        ],
    )
    observaciones = TextAreaField(
        "Observaciones",
        validators=[Optional()],
        render_kw={"rows": 3},
    )

    def __init__(self, *args, articulo_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._articulo_id = articulo_id
        self.estado.choices = list(servicio.ESTADOS_FORMULARIO)
        self.categoria_id.choices = [
            (categoria.id, categoria.nombre)
            for categoria in servicio.listar_categorias_activas()
        ]
        self.ubicacion_id.choices = [
            (ubicacion.id, ubicacion.nombre)
            for ubicacion in servicio.listar_ubicaciones_activas()
        ]

    def validate_codigo_inventario(self, campo):
        codigo = servicio.normalizar_codigo(campo.data)
        mensaje = servicio.validar_codigo(codigo)
        if mensaje:
            raise ValidationError(mensaje)
        if servicio.codigo_en_uso(codigo, self._articulo_id):
            raise ValidationError(servicio.MSG_CODIGO_DUPLICADO)

    def validate_numero_serie(self, campo):
        numero_serie = servicio.normalizar_texto(campo.data) or None
        if numero_serie and servicio.numero_serie_en_uso(numero_serie, self._articulo_id):
            raise ValidationError(servicio.MSG_SERIE_DUPLICADA)
