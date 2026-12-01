from extensions import db


class Categoria(db.Model):
    __tablename__ = "categorias"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(80), nullable=False, unique=True)
    descripcion = db.Column(db.String(200))
    activo = db.Column(db.Boolean, nullable=False, default=True)

    articulos = db.relationship("Articulo", back_populates="categoria")

    def __repr__(self):
        return f"<Categoria {self.nombre}>"
