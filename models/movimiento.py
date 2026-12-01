from extensions import db
from models.base import ahora_utc
from models.constantes import EstadoArticulo, TipoMovimiento, sql_en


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

    @property
    def tipo_etiqueta(self):
        return TipoMovimiento.ETIQUETAS.get(self.tipo, self.tipo)

    def __repr__(self):
        return f"<Movimiento {self.tipo} articulo={self.articulo_id}>"
