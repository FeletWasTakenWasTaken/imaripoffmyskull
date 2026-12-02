"""Ayudas de prueba del módulo de autenticación y usuarios."""
from extensions import db
from models import Rol, RolCodigo, Usuario

CLAVE = "Clave12345"


def crear_usuario_prueba(username, rol_codigo=RolCodigo.ADMINISTRADOR, activo=True,
                         password=CLAVE, email=None, nombre=None):
    rol = db.session.scalar(db.select(Rol).filter_by(codigo=rol_codigo))
    usuario = Usuario(
        nombre=nombre or username.capitalize(),
        email=email or f"{username}@laboratorio.com",
        username=username,
        rol_id=rol.id,
        activo=activo,
    )
    usuario.set_password(password)
    db.session.add(usuario)
    db.session.commit()
    return usuario


def iniciar_sesion(client, identificador, password=CLAVE, **kwargs):
    return client.post(
        "/auth/login", data={"identificador": identificador, "password": password}, **kwargs
    )


def texto(respuesta):
    return respuesta.get_data(as_text=True)


def rol_id(codigo):
    return db.session.scalar(db.select(Rol).filter_by(codigo=codigo)).id


def recargar(modelo, id_):
    """Vuelve a leer de la BD (el cliente de pruebas usa otra sesión)."""
    db.session.expire_all()
    return db.session.get(modelo, id_)
