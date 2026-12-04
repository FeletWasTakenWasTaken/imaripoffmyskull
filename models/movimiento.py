from sqlalchemy import DDL, Index, event, text

from extensions import db
from models.base import ahora_utc
from models.constantes import EstadoArticulo, TipoMovimiento, sql_en


class HistorialInmutableError(RuntimeError):
    """Se intentó modificar o borrar un movimiento ya registrado (CA-011)."""


class Movimiento(db.Model):
    """Registro histórico. Es de solo inserción: no se edita ni se elimina."""

    __tablename__ = "movimientos"
    __table_args__ = (
        db.CheckConstraint(sql_en("tipo", TipoMovimiento.VALORES), name="tipo_valido"),
        db.CheckConstraint("cantidad > 0", name="cantidad_positiva"),
        db.CheckConstraint(
            "estado_anterior IS NULL OR " + sql_en("estado_anterior", EstadoArticulo.VALORES),
            name="estado_anterior_valido",
        ),
        db.CheckConstraint(
            "estado_nuevo IS NULL OR " + sql_en("estado_nuevo", EstadoArticulo.VALORES),
            name="estado_nuevo_valido",
        ),
        db.CheckConstraint(
            "ubicacion_origen_id IS NULL OR ubicacion_destino_id IS NULL "
            "OR ubicacion_origen_id <> ubicacion_destino_id",
            name="origen_distinto_destino",
        ),
        # CA-008 / CA-012: sólo las devoluciones y los retornos de reparación
        # referencian el movimiento que cierran. El resto debe dejarlo en NULL.
        db.CheckConstraint(
            "movimiento_origen_id IS NULL OR movimiento_origen_id <> id",
            name="origen_no_es_el_mismo",
        ),
        db.CheckConstraint(
            "("
            "(tipo IN ('devolucion', 'retorno_reparacion') "
            " AND movimiento_origen_id IS NOT NULL) "
            "OR (tipo NOT IN ('devolucion', 'retorno_reparacion') "
            " AND movimiento_origen_id IS NULL)"
            ")",
            name="origen_requerido_segun_tipo",
        ),
        # CA-014: la fecha esperada sólo existe en préstamos y es obligatoria.
        db.CheckConstraint(
            "tipo <> 'prestamo' OR fecha_esperada_devolucion IS NOT NULL",
            name="prestamo_fecha_esperada_requerida",
        ),
        db.CheckConstraint(
            "fecha_esperada_devolucion IS NULL OR tipo = 'prestamo'",
            name="fecha_esperada_solo_prestamo",
        ),
        # Un mismo préstamo/reparación no puede tener dos cierres.
        Index(
            "uq_movimientos_movimiento_origen_id",
            "movimiento_origen_id",
            unique=True,
            sqlite_where=text("movimiento_origen_id IS NOT NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    articulo_id = db.Column(
        db.Integer, db.ForeignKey("articulos.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    usuario_id = db.Column(  # quién registró el movimiento
        db.Integer, db.ForeignKey("usuarios.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    tipo = db.Column(db.String(20), nullable=False, index=True)
    cantidad = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    fecha = db.Column(db.DateTime, nullable=False, default=ahora_utc, index=True)
    ubicacion_origen_id = db.Column(
        db.Integer, db.ForeignKey("ubicaciones.id", ondelete="RESTRICT")
    )
    ubicacion_destino_id = db.Column(
        db.Integer, db.ForeignKey("ubicaciones.id", ondelete="RESTRICT")
    )
    estado_anterior = db.Column(db.String(20))
    estado_nuevo = db.Column(db.String(20))
    responsable = db.Column(db.String(100))  # persona que recibe/devuelve (texto libre)
    observaciones = db.Column(db.Text)
    # CA-008 / CA-012: préstamo que se devuelve o reparación que retorna.
    movimiento_origen_id = db.Column(
        db.Integer,
        db.ForeignKey("movimientos.id", ondelete="RESTRICT"),
        nullable=True,
    )
    # CA-014: sólo para préstamos.
    fecha_esperada_devolucion = db.Column(db.DateTime, nullable=True, index=True)

    articulo = db.relationship("Articulo", back_populates="movimientos")
    usuario = db.relationship("Usuario", back_populates="movimientos")
    ubicacion_origen = db.relationship(
        "Ubicacion", foreign_keys=[ubicacion_origen_id],
        back_populates="movimientos_origen",
    )
    ubicacion_destino = db.relationship(
        "Ubicacion", foreign_keys=[ubicacion_destino_id],
        back_populates="movimientos_destino",
    )
    movimiento_origen = db.relationship(
        "Movimiento",
        remote_side=[id],
        foreign_keys=[movimiento_origen_id],
        backref=db.backref("movimiento_retorno", uselist=False),
    )

    @property
    def tipo_etiqueta(self):
        return TipoMovimiento.ETIQUETAS.get(self.tipo, self.tipo)

    @property
    def es_cierre(self):
        return self.tipo in TipoMovimiento.CON_ORIGEN

    def __repr__(self):
        return f"<Movimiento {self.tipo} articulo={self.articulo_id}>"


# ---------------------------------------------------------------------------
# CA-011 — El historial es inmutable también a nivel de motor.
# Los triggers cubren sentencias directas (UPDATE/DELETE) que no pasan por el
# ORM. Los eventos del mapper dan un error legible desde la aplicación.
# ---------------------------------------------------------------------------
_TRIGGER_NO_UPDATE = DDL(
    """
    CREATE TRIGGER IF NOT EXISTS trg_movimientos_inmutable_update
    BEFORE UPDATE ON movimientos
    BEGIN
        SELECT RAISE(ABORT, 'El historial de movimientos es inmutable');
    END
    """
).execute_if(dialect="sqlite")

_TRIGGER_NO_DELETE = DDL(
    """
    CREATE TRIGGER IF NOT EXISTS trg_movimientos_inmutable_delete
    BEFORE DELETE ON movimientos
    BEGIN
        SELECT RAISE(ABORT, 'El historial de movimientos es inmutable');
    END
    """
).execute_if(dialect="sqlite")

event.listen(Movimiento.__table__, "after_create", _TRIGGER_NO_UPDATE)
event.listen(Movimiento.__table__, "after_create", _TRIGGER_NO_DELETE)


@event.listens_for(Movimiento, "before_update")
def _prohibir_actualizacion(_mapper, _connection, _target):
    raise HistorialInmutableError(
        "El historial de movimientos es inmutable: no se puede editar."
    )


@event.listens_for(Movimiento, "before_delete")
def _prohibir_eliminacion(_mapper, _connection, _target):
    raise HistorialInmutableError(
        "El historial de movimientos es inmutable: no se puede eliminar."
    )
