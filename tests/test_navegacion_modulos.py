"""Regresión de CA-016: navegación central y enlaces visibles por rol."""
import pytest

from helpers_auth import crear_usuario_prueba, iniciar_sesion, texto
from models import RolCodigo

RUTAS_INTERNAS = (
    "/",
    "/articulos/",
    "/catalogos/categorias/",
    "/catalogos/ubicaciones/",
    "/movimientos/",
    "/movimientos/prestamos",
    "/informes/",
)

ENLACES_MODULOS = (
    "/",
    "/articulos/",
    "/catalogos/categorias/",
    "/catalogos/ubicaciones/",
    "/movimientos/",
    "/movimientos/prestamos",
    "/informes/",
)

ENLACE_USUARIOS = 'href="/usuarios/"'


def _tiene_enlace(cuerpo, destino):
    return f'href="{destino}"' in cuerpo


def test_login_no_muestra_navegacion_interna(client):
    cuerpo = texto(client.get("/auth/login"))
    for destino in ENLACES_MODULOS:
        # El enlace "/" puede ser el del formulario de login; se comprueba que
        # no aparezcan los módulos internos.
        if destino != "/":
            assert not _tiene_enlace(cuerpo, destino)
    assert not _tiene_enlace(cuerpo, "/usuarios/")


@pytest.mark.parametrize("rol", RolCodigo.TODOS)
def test_todas_las_paginas_internas_enlazan_a_los_modulos(client, rol):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")

    for ruta in RUTAS_INTERNAS:
        respuesta = client.get(ruta)
        assert respuesta.status_code == 200, f"{rol} no pudo abrir {ruta}"
        cuerpo = texto(respuesta)
        for destino in ENLACES_MODULOS:
            assert _tiene_enlace(cuerpo, destino), f"Falta {destino} en {ruta}"


def test_solo_el_administrador_ve_el_enlace_de_usuarios(client):
    crear_usuario_prueba("admin", RolCodigo.ADMINISTRADOR)
    iniciar_sesion(client, "admin")

    for ruta in RUTAS_INTERNAS:
        cuerpo = texto(client.get(ruta))
        assert ENLACE_USUARIOS in cuerpo, f"Falta Usuarios en {ruta}"
    assert client.get("/usuarios/").status_code == 200


@pytest.mark.parametrize(
    "rol", [RolCodigo.ENCARGADO, RolCodigo.TECNICO, RolCodigo.CONSULTA]
)
def test_los_demas_roles_no_ven_ni_pueden_abrir_usuarios(client, rol):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")

    for ruta in RUTAS_INTERNAS:
        cuerpo = texto(client.get(ruta))
        assert ENLACE_USUARIOS not in cuerpo, f"Usuarios visible para {rol} en {ruta}"
    assert client.get("/usuarios/").status_code == 403


def test_portada_enlaza_movimientos_y_prestamos(client):
    crear_usuario_prueba("consulta", RolCodigo.CONSULTA)
    iniciar_sesion(client, "consulta")
    cuerpo = texto(client.get("/"))
    assert _tiene_enlace(cuerpo, "/movimientos/")
    assert _tiene_enlace(cuerpo, "/movimientos/prestamos")
