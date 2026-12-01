from extensions import db


class Rol(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), nullable=False, unique=True)  # clave estable p/ permisos
    nombre = db.Column(db.String(50), nullable=False, unique=True)  # texto visible
    descripcion = db.Column(db.String(200))

    usuarios = db.relationship("Usuario", back_populates="rol")

    def __repr__(self):
        return f"<Rol {self.codigo}>"
