"""Pruebas de inicio/cierre de sesión, redirecciones seguras, CLI y decoradores."""
import pytest

from extensions import db
from helpers_auth import CLAVE, crear_usuario_prueba, iniciar_sesion, recargar, texto
from models import RolCodigo, Usuario
from routes.auth import destino_seguro
from services import usuarios as servicio
from utils.decoradores import roles_requeridos


def test_pagina_login_se_muestra(client):
    respuesta = client.get("/auth/login")
    assert respuesta.status_code == 200
    assert "Iniciar sesión" in texto(respuesta)


@pytest.mark.parametrize("identificador", ["admin", "ADMIN", "  Admin  "])
def test_login_por_username_sin_distinguir_mayusculas(client, identificador):
    crear_usuario_prueba("admin")
    respuesta = iniciar_sesion(client, identificador)
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"] == "/"
    assert client.get("/usuarios/").status_code == 200


def test_login_por_email(client):
    crear_usuario_prueba("admin", email="Admin@Laboratorio.com")
    respuesta = iniciar_sesion(client, "admin@laboratorio.com")
    assert respuesta.status_code == 302
    assert client.get("/usuarios/").status_code == 200


def test_login_registra_ultimo_acceso(client):
    usuario = crear_usuario_prueba("admin")
    assert usuario.ultimo_acceso is None
    iniciar_sesion(client, "admin")
    assert recargar(Usuario, usuario.id).ultimo_acceso is not None


def test_contrasena_se_guarda_con_hash(app):
    usuario = crear_usuario_prueba("admin")
    assert usuario.password_hash != CLAVE
    assert CLAVE not in usuario.password_hash
    assert usuario.check_password(CLAVE)


@pytest.mark.parametrize("identificador, clave", [("admin", "OtraClave99"), ("fantasma", CLAVE)])
def test_credenciales_incorrectas_dan_el_mismo_mensaje(client, identificador, clave):
    crear_usuario_prueba("admin")
    respuesta = iniciar_sesion(client, identificador, clave)
    assert respuesta.status_code == 200
    assert servicio.MSG_CREDENCIALES in texto(respuesta)
    # no quedó sesión iniciada
    assert client.get("/usuarios/").status_code == 302


def test_cuenta_desactivada_no_puede_ingresar(client):
    crear_usuario_prueba("baja", RolCodigo.CONSULTA, activo=False)
    respuesta = iniciar_sesion(client, "baja")
    assert respuesta.status_code == 200
    assert servicio.MSG_CUENTA_DESACTIVADA in texto(respuesta)


def test_cuenta_desactivada_con_clave_incorrecta_no_revela_estado(client):
    crear_usuario_prueba("baja", RolCodigo.CONSULTA, activo=False)
    respuesta = iniciar_sesion(client, "baja", "ClaveEquivocada1")
    assert servicio.MSG_CREDENCIALES in texto(respuesta)
    assert servicio.MSG_CUENTA_DESACTIVADA not in texto(respuesta)


def test_campos_vacios_muestran_mensajes(client):
    respuesta = client.post("/auth/login", data={"identificador": "", "password": ""})
    cuerpo = texto(respuesta)
    assert respuesta.status_code == 200
    assert "Ingrese su usuario o correo electrónico." in cuerpo
    assert "Ingrese su contraseña." in cuerpo


@pytest.mark.parametrize("destino, esperado", [
    ("/usuarios/", "/usuarios/"),
    ("https://evil.example.com", "/"),
    ("//evil.example.com", "/"),
    ("/\\evil.example.com", "/"),
])
def test_next_solo_acepta_rutas_internas(client, destino, esperado):
    crear_usuario_prueba("admin")
    respuesta = client.post(
        "/auth/login", query_string={"next": destino},
        data={"identificador": "admin", "password": CLAVE},
    )
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"] == esperado


@pytest.mark.parametrize("valor, esperado", [
    (None, None), ("", None), ("/ok", "/ok"), ("/ok?a=1", "/ok?a=1"),
    ("http://x.com", None), ("//x.com", None), ("/\\x.com", None), ("/\t/x.com", None),
    ("javascript:alert(1)", None), ("relativo", None),
])
def test_destino_seguro(valor, esperado):
    assert destino_seguro(valor) == esperado


def test_login_redirige_si_ya_hay_sesion(client):
    crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    respuesta = client.get("/auth/login")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"] == "/"


def test_logout_cierra_la_sesion(client):
    crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    assert client.get("/usuarios/").status_code == 200
    respuesta = client.post("/auth/logout")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/auth/login")
    assert client.get("/usuarios/").status_code == 302


def test_logout_no_acepta_get(client):
    assert client.get("/auth/logout").status_code == 405


def test_logout_sin_sesion_redirige_al_login(client):
    respuesta = client.post("/auth/logout")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/auth/login")


def test_ruta_protegida_redirige_al_login_con_next(client):
    respuesta = client.get("/usuarios/")
    assert respuesta.status_code == 302
    ubicacion = respuesta.headers["Location"]
    assert "/auth/login" in ubicacion and "next=" in ubicacion


def test_cuenta_desactivada_pierde_la_sesion_activa(app, client):
    usuario = crear_usuario_prueba("tec", RolCodigo.TECNICO)
    iniciar_sesion(client, "tec")
    usuario.activo = False
    db.session.commit()
    respuesta = client.get("/usuarios/")
    assert respuesta.status_code == 302  # ya no está autenticado (no es 403)


# ----------------------------------------------------------------------- CLI
def test_cli_crear_admin(app):
    resultado = app.test_cli_runner().invoke(
        args=["auth", "crear-admin", "--nombre", "Root Admin",
              "--email", "root@laboratorio.com", "--username", "Root"],
        input=f"{CLAVE}\n{CLAVE}\n",
    )
    assert resultado.exit_code == 0, resultado.output
    admin = db.session.scalar(db.select(Usuario).filter_by(username="root"))
    assert admin is not None and admin.activo and admin.tiene_rol(RolCodigo.ADMINISTRADOR)
    assert admin.check_password(CLAVE)


def test_cli_crear_admin_rechaza_duplicados(app):
    crear_usuario_prueba("root")
    resultado = app.test_cli_runner().invoke(
        args=["auth", "crear-admin", "--nombre", "Otro", "--email", "otro@laboratorio.com",
              "--username", "root"],
        input=f"{CLAVE}\n{CLAVE}\n",
    )
    assert resultado.exit_code != 0
    assert "ya está en uso" in resultado.output


# ---------------------------------------------------------------- decoradores
def test_roles_requeridos_valida_los_codigos():
    with pytest.raises(ValueError):
        roles_requeridos("rol_inexistente")
    with pytest.raises(ValueError):
        roles_requeridos()


def test_roles_requeridos_en_una_vista_ajena(app, client):
    """El decorador sirve a cualquier módulo: 302 sin sesión, 403 sin rol, 200 con rol."""
    @app.route("/_prueba/inventario")
    @roles_requeridos(RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO)
    def _vista():
        return "ok"

    assert client.get("/_prueba/inventario").status_code == 302
    crear_usuario_prueba("consulta", RolCodigo.CONSULTA)
    iniciar_sesion(client, "consulta")
    assert client.get("/_prueba/inventario").status_code == 403
    client.post("/auth/logout")
    crear_usuario_prueba("enc", RolCodigo.ENCARGADO)
    iniciar_sesion(client, "enc")
    assert client.get("/_prueba/inventario").status_code == 200
