from extensions import db
from models.base import ahora_utc
from models.constantes import EstadoArticulo, TipoArticulo, sql_en


class Articulo(db.Model):
    __tablename__ = "articulos"
    __table_args__ = (
        db.CheckConstraint(sql_en("estado", EstadoArticulo.VALORES), name="estado_valido"),
        db.CheckConstraint("cantidad >= 0", name="cantidad_no_negativa"),
        db.CheckConstraint("stock_minimo >= 0", name="stock_minimo_no_negativo"),
        db.CheckConstraint(
            sql_en("tipo_articulo", TipoArticulo.VALORES),
            name="tipo_articulo_valido",
        ),
        # CA-009: un equipo es un elemento individual. 0 solo es válido cuando
        # salió del inventario (fuera de servicio) o fue dado de baja.
        db.CheckConstraint(
            "tipo_articulo <> 'equipo' OR cantidad IN (0, 1)",
            name="equipo_cantidad_valida",
        ),
        db.CheckConstraint(
            "tipo_articulo <> 'equipo' OR cantidad <> 0 "
            "OR estado IN ('fuera_de_servicio', 'dado_de_baja')",
            name="equipo_sin_stock_estado_valido",
        ),
        # Los consumibles no se prestan ni se reparan individualmente (CA-009).
        db.CheckConstraint(
            "tipo_articulo <> 'consumible' OR estado NOT IN ('prestado', 'en_reparacion')",
            name="consumible_estado_valido",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    codigo_inventario = db.Column(db.String(30), nullable=False, unique=True)
    nombre = db.Column(db.String(120), nullable=False)
    descripcion = db.Column(db.Text)
    marca = db.Column(db.String(60))
    modelo = db.Column(db.String(60))
    numero_serie = db.Column(db.String(80), unique=True)  # NULL permitido y repetible
    categoria_id = db.Column(
        db.Integer, db.ForeignKey("categorias.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    ubicacion_id = db.Column(
        db.Integer, db.ForeignKey("ubicaciones.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    tipo_articulo = db.Column(
        db.String(20), nullable=False, index=True,
        default=TipoArticulo.EQUIPO, server_default=TipoArticulo.EQUIPO,
    )
    estado = db.Column(
        db.String(20), nullable=False, index=True,
        default=EstadoArticulo.DISPONIBLE, server_default=EstadoArticulo.DISPONIBLE,
    )
    cantidad = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    stock_minimo = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    observaciones = db.Column(db.Text)
    fecha_alta = db.Column(db.DateTime, nullable=False, default=ahora_utc)
    fecha_actualizacion = db.Column(
        db.DateTime, nullable=False, default=ahora_utc, onupdate=ahora_utc
    )

    categoria = db.relationship("Categoria", back_populates="articulos")
    ubicacion = db.relationship("Ubicacion", back_populates="articulos")
    movimientos = db.relationship(
        "Movimiento", back_populates="articulo", order_by="Movimiento.fecha.desc()"
    )

    @property
    def estado_etiqueta(self):
        return EstadoArticulo.ETIQUETAS.get(self.estado, self.estado)

    @property
    def tipo_articulo_etiqueta(self):
        return TipoArticulo.ETIQUETAS.get(self.tipo_articulo, self.tipo_articulo)

    @property
    def es_equipo(self):
        return self.tipo_articulo == TipoArticulo.EQUIPO

    @property
    def es_consumible(self):
        return self.tipo_articulo == TipoArticulo.CONSUMIBLE

    @property
    def tiene_existencias(self):
        return (self.cantidad or 0) > 0

    def __repr__(self):
        return f"<Articulo {self.codigo_inventario}>"
