from extensions import db


class Ubicacion(db.Model):
    __tablename__ = "ubicaciones"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    descripcion = db.Column(db.String(200))
    activo = db.Column(db.Boolean, nullable=False, default=True)

    articulos = db.relationship("Articulo", back_populates="ubicacion")
    movimientos_origen = db.relationship(
        "Movimiento", foreign_keys="Movimiento.ubicacion_origen_id",
        back_populates="ubicacion_origen",
    )
    movimientos_destino = db.relationship(
        "Movimiento", foreign_keys="Movimiento.ubicacion_destino_id",
        back_populates="ubicacion_destino",
    )

    def __repr__(self):
        return f"<Ubicacion {self.nombre}>"
