"""Formularios del módulo de movimientos. Propietario: módulo de movimientos."""
from datetime import timedelta

from flask_wtf import FlaskForm
from wtforms import DateField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from models import EstadoArticulo
from models.base import ahora_utc
from services import movimientos as servicio


class _SelectReferencia(SelectField):
    """SelectField con mensaje en español cuando la referencia ya no es válida.

    Evita que un POST manipulado (id inexistente, artículo dado de baja o
    préstamo ya cerrado) muestre el texto genérico "Not a valid choice.".
    """

    def __init__(self, *args, mensaje=None, **kwargs):
        self.mensaje = mensaje or "Seleccione una opción válida."
        super().__init__(*args, **kwargs)

    def pre_validate(self, form):
        if self.data not in [valor for valor, _etiqueta in self.choices]:
            raise ValidationError(self.mensaje)


def _hoy():
    return ahora_utc().date()


def _en_una_semana():
    return _hoy() + timedelta(days=7)


def _etiqueta_articulo(articulo):
    return (
        f"{articulo.codigo_inventario} — {articulo.nombre} "
        f"({articulo.tipo_articulo_etiqueta})"
    )


class _MovimientoBaseForm(FlaskForm):
    fecha = DateField(
        "Fecha",
        default=_hoy,
        validators=[DataRequired(message="Ingrese la fecha.")],
        render_kw={"type": "date"},
    )
    observaciones = TextAreaField(
        "Observaciones",
        validators=[Optional()],
        render_kw={"rows": 3},
    )


class _ConArticuloForm(_MovimientoBaseForm):
    articulo_id = _SelectReferencia(
        "Artículo",
        coerce=int,
        mensaje="Seleccione un artículo válido.",
        validators=[DataRequired(message="Seleccione un artículo.")],
    )

    def _opciones_articulo(self):
        return servicio.listar_articulos_para_movimiento()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.articulo_id.choices = [
            (articulo.id, _etiqueta_articulo(articulo))
            for articulo in self._opciones_articulo()
        ]


class EntradaForm(_ConArticuloForm):
    cantidad = IntegerField(
        "Cantidad",
        default=1,
        validators=[
            InputRequired(message="Ingrese la cantidad."),
            NumberRange(min=1, message="La cantidad debe ser mayor que cero."),
        ],
    )


class SalidaForm(_ConArticuloForm):
    cantidad = IntegerField(
        "Cantidad",
        default=1,
        validators=[
            InputRequired(message="Ingrese la cantidad."),
            NumberRange(min=1, message="La cantidad debe ser mayor que cero."),
        ],
    )
    responsable = StringField(
        "Persona que retira (opcional)",
        validators=[Optional(), Length(max=100)],
    )


class PrestamoForm(_ConArticuloForm):
    responsable = StringField(
        "Persona o responsable que recibe",
        validators=[
            DataRequired(message="Indique la persona que recibe el equipo."),
            Length(max=100, message="El responsable no puede superar los 100 caracteres."),
        ],
    )
    fecha_esperada_devolucion = DateField(
        "Fecha esperada de devolución",
        default=_en_una_semana,
        validators=[DataRequired(message="Indique la fecha esperada de devolución.")],
        render_kw={"type": "date"},
    )

    def _opciones_articulo(self):
        return [
            articulo
            for articulo in servicio.listar_articulos_para_movimiento()
            if articulo.es_equipo
            and articulo.estado == EstadoArticulo.DISPONIBLE
            and articulo.cantidad == 1
        ]


class DevolucionForm(_MovimientoBaseForm):
    prestamo_id = _SelectReferencia(
        "Préstamo pendiente",
        coerce=int,
        mensaje="Seleccione un préstamo pendiente válido.",
        validators=[DataRequired(message="Seleccione el préstamo que se devuelve.")],
    )
    responsable = StringField(
        "Persona que devuelve (opcional)",
        validators=[Optional(), Length(max=100)],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.prestamo_id.choices = [
            (
                prestamo.id,
                f"{prestamo.articulo.codigo_inventario} — "
                f"{prestamo.articulo.nombre} — {prestamo.responsable or 'sin responsable'}",
            )
            for prestamo in servicio.prestamos_pendientes()
        ]


class TrasladoForm(_ConArticuloForm):
    ubicacion_origen_id = _SelectReferencia(
        "Ubicación de origen",
        coerce=int,
        mensaje="Seleccione una ubicación de origen activa.",
        validators=[DataRequired(message="Seleccione la ubicación de origen.")],
    )
    ubicacion_destino_id = _SelectReferencia(
        "Ubicación de destino",
        coerce=int,
        mensaje="Seleccione una ubicación de destino activa.",
        validators=[DataRequired(message="Seleccione la ubicación de destino.")],
    )
    cantidad = IntegerField(
        "Cantidad a trasladar",
        default=1,
        validators=[
            InputRequired(message="Ingrese la cantidad a trasladar."),
            NumberRange(min=1, message="La cantidad debe ser mayor que cero."),
        ],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        opciones = [
            (ubicacion.id, ubicacion.nombre)
            for ubicacion in servicio.listar_ubicaciones_activas()
        ]
        self.ubicacion_origen_id.choices = opciones
        self.ubicacion_destino_id.choices = opciones


class ReparacionForm(_ConArticuloForm):
    responsable = StringField(
        "Responsable del envío (opcional)",
        validators=[Optional(), Length(max=100)],
    )

    def _opciones_articulo(self):
        return [
            articulo
            for articulo in servicio.listar_articulos_para_movimiento()
            if articulo.es_equipo
            and articulo.estado == EstadoArticulo.DISPONIBLE
            and articulo.cantidad == 1
        ]


class RetornoReparacionForm(_MovimientoBaseForm):
    reparacion_id = _SelectReferencia(
        "Reparación pendiente",
        coerce=int,
        mensaje="Seleccione un envío a reparación pendiente válido.",
        validators=[DataRequired(message="Seleccione el envío a reparación que retorna.")],
    )
    resultado = SelectField(
        "Resultado",
        choices=[
            (EstadoArticulo.DISPONIBLE, "Disponible"),
            (EstadoArticulo.FUERA_DE_SERVICIO, "Fuera de servicio"),
        ],
        default=EstadoArticulo.DISPONIBLE,
        validators=[DataRequired(message="Seleccione el resultado.")],
    )
    responsable = StringField(
        "Responsable del retorno (opcional)",
        validators=[Optional(), Length(max=100)],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reparacion_id.choices = [
            (
                reparacion.id,
                f"{reparacion.articulo.codigo_inventario} — "
                f"{reparacion.articulo.nombre} — enviado el "
                f"{reparacion.fecha.strftime('%d/%m/%Y')}",
            )
            for reparacion in servicio.reparaciones_pendientes()
        ]


class BajaForm(_ConArticuloForm):
    cantidad = IntegerField(
        "Cantidad afectada",
        default=1,
        validators=[
            InputRequired(message="Ingrese la cantidad afectada."),
            NumberRange(min=1, message="La cantidad debe ser mayor que cero."),
        ],
    )
    observaciones = TextAreaField(
        "Motivo de la baja",
        validators=[
            DataRequired(message="Indique el motivo de la baja."),
        ],
        render_kw={"rows": 3},
    )
