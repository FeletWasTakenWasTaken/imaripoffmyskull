"""CA-004 (botón de cierre de sesión en base.html) y CA-005 (portada protegida)."""
import re

import pytest

from helpers_auth import CLAVE, crear_usuario_prueba, iniciar_sesion, texto
from models import RolCodigo
from services import usuarios as servicio

FORMULARIO_LOGOUT = 'action="/auth/logout"'


def _entrar(client, username="admin", rol=RolCodigo.ADMINISTRADOR):
    usuario = crear_usuario_prueba(username, rol)
    iniciar_sesion(client, username)
    return usuario


# ================================================================== CA-005
def test_portada_sin_sesion_redirige_al_login(client):
    respuesta = client.get("/")
    assert respuesta.status_code == 302
    ubicacion = respuesta.headers["Location"]
    assert "/auth/login" in ubicacion and "next=" in ubicacion


def test_portada_sin_sesion_termina_en_el_login_con_aviso(client):
    respuesta = client.get("/", follow_redirects=True)
    cuerpo = texto(respuesta)
    assert respuesta.status_code == 200
    assert "Ingresar" in cuerpo  # botón del formulario de login
    assert "Debe iniciar sesión para acceder a esta página." in cuerpo


@pytest.mark.parametrize("rol", RolCodigo.TODOS)
def test_portada_con_sesion_la_ven_todos_los_roles(client, rol):
    _entrar(client, "usuario", rol)
    respuesta = client.get("/")
    assert respuesta.status_code == 200
    assert "Sistema de gestión de existencias" in texto(respuesta)


def test_login_exitoso_aterriza_en_una_portada_que_carga(client):
    crear_usuario_prueba("admin")
    respuesta = iniciar_sesion(client, "admin", follow_redirects=True)
    cuerpo = texto(respuesta)
    assert respuesta.status_code == 200
    assert "Bienvenido/a" in cuerpo and "Sistema de gestión de existencias" in cuerpo


def test_login_con_next_de_la_portada_vuelve_a_la_portada(client):
    crear_usuario_prueba("admin")
    respuesta = client.post(
        "/auth/login", query_string={"next": "/"},
        data={"identificador": "admin", "password": CLAVE},
    )
    assert respuesta.status_code == 302 and respuesta.headers["Location"] == "/"


def test_portada_con_cuenta_desactivada_redirige_al_login(app, client):
    from extensions import db

    usuario = _entrar(client)
    assert client.get("/").status_code == 200
    usuario.activo = False
    db.session.commit()
    assert client.get("/").status_code == 302


def test_salud_sigue_siendo_publica(client):
    respuesta = client.get("/salud")
    assert respuesta.status_code == 200 and respuesta.json == {"estado": "ok"}


# ================================================================== CA-004
def test_boton_no_aparece_sin_sesion(client):
    for ruta in ("/auth/login", "/pagina-inexistente"):
        cuerpo = texto(client.get(ruta))
        assert "Cerrar sesión" not in cuerpo
        assert FORMULARIO_LOGOUT not in cuerpo


def test_boton_aparece_con_sesion(client):
    _entrar(client)
    cuerpo = texto(client.get("/"))
    assert "Cerrar sesión" in cuerpo
    assert "Admin" in cuerpo and "Administrador" in cuerpo  # nombre y rol en la barra


def test_boton_usa_post_y_lleva_token_csrf(client):
    _entrar(client)
    cuerpo = texto(client.get("/"))
    assert re.search(r'<form[^>]*method="post"[^>]*action="/auth/logout"', cuerpo)
    assert re.search(r'name="csrf_token" value="[^"]+"', cuerpo)


@pytest.mark.parametrize("ruta", ["/", "/usuarios/", "/usuarios/nuevo", "/pagina-inexistente"])
def test_un_solo_boton_de_cierre_de_sesion_por_pagina(client, ruta):
    _entrar(client)
    respuesta = client.get(ruta)
    assert respuesta.status_code in (200, 404)
    assert texto(respuesta).count(FORMULARIO_LOGOUT) == 1
    assert texto(respuesta).count("Cerrar sesión") == 1


def test_un_solo_boton_en_la_edicion_y_en_la_pagina_403(client):
    admin = _entrar(client)
    assert texto(client.get(f"/usuarios/{admin.id}/editar")).count(FORMULARIO_LOGOUT) == 1

    otro = client.application.test_client()
    crear_usuario_prueba("consulta", RolCodigo.CONSULTA)
    iniciar_sesion(otro, "consulta")
    prohibida = otro.get("/usuarios/")
    assert prohibida.status_code == 403
    assert texto(prohibida).count(FORMULARIO_LOGOUT) == 1


def test_cerrar_sesion_desde_el_boton_funciona_de_punta_a_punta(app, client):
    _entrar(client)
    app.config["WTF_CSRF_ENABLED"] = True  # el resto de las pruebas lo desactiva

    # sin token: rechazado y la sesión sigue activa
    assert client.post("/auth/logout").status_code == 400
    assert client.get("/").status_code == 200

    # con el token que trae el propio botón: cierra la sesión
    token = re.search(r'name="csrf_token" value="([^"]+)"', texto(client.get("/"))).group(1)
    respuesta = client.post("/auth/logout", data={"csrf_token": token})
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/auth/login")
    assert client.get("/").status_code == 302  # CA-005: ya no hay sesión


# ============================================================ aislamiento de pruebas
def test_los_clientes_de_prueba_no_comparten_la_sesion(app, client):
    """Regresión de CA-006: un segundo cliente no debe heredar la sesión del primero."""
    _entrar(client)
    assert client.get("/").status_code == 200

    otro = app.test_client()
    assert otro.get("/").status_code == 302          # sin sesión propia
    crear_usuario_prueba("consulta", RolCodigo.CONSULTA)
    iniciar_sesion(otro, "consulta")
    assert otro.get("/usuarios/").status_code == 403  # su propio usuario, no el del primero
    assert client.get("/usuarios/").status_code == 200
