"""Pruebas de la administración de usuarios: permisos, CRUD, roles y estados."""
import pytest

from extensions import db
from helpers_auth import CLAVE, crear_usuario_prueba, iniciar_sesion, recargar, rol_id, texto
from models import Articulo, Categoria, Movimiento, RolCodigo, TipoMovimiento, Ubicacion, Usuario
from services import usuarios as servicio


@pytest.fixture
def admin(client):
    usuario = crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    return usuario


def _datos(rol=RolCodigo.TECNICO, **extra):
    datos = {
        "nombre": "Luis Pérez", "email": "Luis@Laboratorio.com", "username": "LuisP",
        "rol_id": rol_id(rol), "password": CLAVE, "confirmar_password": CLAVE, "activo": "y",
    }
    datos.update(extra)
    return datos


def _por_username(username):
    db.session.expire_all()
    return db.session.scalar(db.select(Usuario).filter_by(username=username))


# --------------------------------------------------------------------- permisos
def test_sin_sesion_se_redirige_al_login(client):
    assert client.get("/usuarios/").status_code == 302
    assert client.get("/usuarios/nuevo").status_code == 302
    assert client.post("/usuarios/1/desactivar").status_code == 302


@pytest.mark.parametrize("rol", [RolCodigo.ENCARGADO, RolCodigo.TECNICO, RolCodigo.CONSULTA])
def test_roles_no_administradores_reciben_403(client, rol):
    objetivo = crear_usuario_prueba("objetivo", RolCodigo.CONSULTA)
    crear_usuario_prueba("intruso", rol)
    iniciar_sesion(client, "intruso")
    base = f"/usuarios/{objetivo.id}"

    assert client.get("/usuarios/").status_code == 403
    assert client.get("/usuarios/nuevo").status_code == 403
    assert client.get(f"{base}/editar").status_code == 403
    assert client.post("/usuarios/nuevo", data=_datos()).status_code == 403
    assert client.post(f"{base}/editar", data=_datos()).status_code == 403
    for accion in ("activar", "desactivar", "eliminar"):
        assert client.post(f"{base}/{accion}").status_code == 403

    objetivo = recargar(Usuario, objetivo.id)
    assert objetivo is not None and objetivo.activo
    assert _por_username("luisp") is None


def test_pagina_403_es_comprensible(client):
    crear_usuario_prueba("consulta", RolCodigo.CONSULTA)
    iniciar_sesion(client, "consulta")
    respuesta = client.get("/usuarios/")
    assert respuesta.status_code == 403
    assert "No tiene permisos" in texto(respuesta)


# ------------------------------------------------------------------------ listar
def test_listado_filtra_por_texto_rol_y_estado(client, admin):
    crear_usuario_prueba("ana", RolCodigo.TECNICO)
    crear_usuario_prueba("beto", RolCodigo.CONSULTA, activo=False)

    todo = texto(client.get("/usuarios/"))
    assert "ana@laboratorio.com" in todo and "beto@laboratorio.com" in todo

    por_texto = texto(client.get("/usuarios/?q=ana"))
    assert "ana@laboratorio.com" in por_texto and "beto@laboratorio.com" not in por_texto

    inactivos = texto(client.get("/usuarios/?estado=inactivos"))
    assert "beto@laboratorio.com" in inactivos and "ana@laboratorio.com" not in inactivos

    por_rol = texto(client.get(f"/usuarios/?rol={rol_id(RolCodigo.TECNICO)}"))
    assert "ana@laboratorio.com" in por_rol and "beto@laboratorio.com" not in por_rol


def test_listado_sin_resultados(client, admin):
    assert "No se encontraron usuarios" in texto(client.get("/usuarios/?q=zzzz"))


# ------------------------------------------------------------------------- crear
def test_formulario_de_alta_se_muestra(client, admin):
    respuesta = client.get("/usuarios/nuevo")
    assert respuesta.status_code == 200
    assert "Nuevo usuario" in texto(respuesta)


def test_crear_usuario(client, admin):
    respuesta = client.post("/usuarios/nuevo", data=_datos(), follow_redirects=True)
    assert respuesta.status_code == 200
    assert "creado correctamente" in texto(respuesta)

    nuevo = _por_username("luisp")  # el nombre de usuario se normaliza a minúsculas
    assert nuevo.email == "luis@laboratorio.com"
    assert nuevo.password_hash != CLAVE and nuevo.check_password(CLAVE)
    assert nuevo.tiene_rol(RolCodigo.TECNICO) and nuevo.activo


def test_crear_usuario_inactivo(client, admin):
    datos = _datos()
    del datos["activo"]  # casilla sin marcar
    client.post("/usuarios/nuevo", data=datos)
    assert _por_username("luisp").activo is False


@pytest.mark.parametrize("cambios, mensaje", [
    ({"username": "ADMIN"}, "ya está en uso"),
    ({"email": "ADMIN@laboratorio.com"}, "ya está registrado"),
    ({"password": "corta1", "confirmar_password": "corta1"}, "entre 8 y 128 caracteres"),
    ({"password": "SoloLetrasAqui", "confirmar_password": "SoloLetrasAqui"}, "una letra y un número"),
    ({"confirmar_password": "Distinta12345"}, "no coinciden"),
    ({"email": "no-es-un-correo"}, "correo electrónico válido"),
    ({"username": "con espacios"}, "solo puede contener"),
    ({"nombre": ""}, "Ingrese el nombre completo"),
])
def test_crear_usuario_rechaza_datos_invalidos(client, admin, cambios, mensaje):
    respuesta = client.post("/usuarios/nuevo", data=_datos(**cambios))
    assert respuesta.status_code == 200
    assert mensaje in texto(respuesta)
    assert _por_username("luisp") is None


def test_crear_usuario_rechaza_rol_inexistente(client, admin):
    respuesta = client.post("/usuarios/nuevo", data=_datos(rol_id=9999))
    assert "rol válido" in texto(respuesta)
    assert _por_username("luisp") is None


# ------------------------------------------------------------------------ editar
def test_editar_cambia_datos_y_rol_sin_tocar_la_clave(client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.CONSULTA)
    respuesta = client.post(
        f"/usuarios/{otro.id}/editar",
        data={"nombre": "Ana María", "email": "ana.maria@laboratorio.com", "username": "anita",
              "rol_id": rol_id(RolCodigo.ENCARGADO), "password": "", "confirmar_password": ""},
        follow_redirects=True,
    )
    assert "actualizado correctamente" in texto(respuesta)
    ana = recargar(Usuario, otro.id)
    assert (ana.nombre, ana.username, ana.email) == ("Ana María", "anita", "ana.maria@laboratorio.com")
    assert ana.tiene_rol(RolCodigo.ENCARGADO)
    assert ana.check_password(CLAVE)  # la contraseña no cambió


def test_editar_con_clave_nueva_permite_ingresar_con_ella(app, client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.CONSULTA)
    client.post(
        f"/usuarios/{otro.id}/editar",
        data={"nombre": "Ana", "email": "ana@laboratorio.com", "username": "ana",
              "rol_id": rol_id(RolCodigo.CONSULTA),
              "password": "NuevaClave777", "confirmar_password": "NuevaClave777"},
    )
    segundo = app.test_client()
    assert iniciar_sesion(segundo, "ana", "NuevaClave777").status_code == 302
    assert servicio.MSG_CREDENCIALES in texto(iniciar_sesion(app.test_client(), "ana", CLAVE))


def test_editar_permite_conservar_su_propio_usuario_y_correo(client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.CONSULTA)
    respuesta = client.post(
        f"/usuarios/{otro.id}/editar",
        data={"nombre": "Ana Nueva", "email": "ana@laboratorio.com", "username": "ana",
              "rol_id": rol_id(RolCodigo.CONSULTA), "password": "", "confirmar_password": ""},
        follow_redirects=True,
    )
    assert "actualizado correctamente" in texto(respuesta)


def test_editar_rechaza_usuario_o_correo_de_otra_cuenta(client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.CONSULTA)
    respuesta = client.post(
        f"/usuarios/{otro.id}/editar",
        data={"nombre": "Ana", "email": "admin@laboratorio.com", "username": "admin",
              "rol_id": rol_id(RolCodigo.CONSULTA), "password": "", "confirmar_password": ""},
    )
    cuerpo = texto(respuesta)
    assert "ya está en uso" in cuerpo and "ya está registrado" in cuerpo
    assert recargar(Usuario, otro.id).username == "ana"


def test_nadie_puede_cambiarse_su_propio_rol(client, admin):
    respuesta = client.post(
        f"/usuarios/{admin.id}/editar",
        data={"nombre": "Admin", "email": "admin@laboratorio.com", "username": "admin",
              "rol_id": rol_id(RolCodigo.CONSULTA), "password": "", "confirmar_password": ""},
    )
    assert "No puede cambiar su propio rol" in texto(respuesta)
    assert recargar(Usuario, admin.id).tiene_rol(RolCodigo.ADMINISTRADOR)


def test_editar_usuario_inexistente_da_404(client, admin):
    assert client.get("/usuarios/9999/editar").status_code == 404


def test_cambio_de_rol_se_aplica_en_la_siguiente_peticion(app, client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.ADMINISTRADOR)
    segundo = app.test_client()
    iniciar_sesion(segundo, "ana")
    assert segundo.get("/usuarios/").status_code == 200
    client.post(
        f"/usuarios/{otro.id}/editar",
        data={"nombre": "Ana", "email": "ana@laboratorio.com", "username": "ana",
              "rol_id": rol_id(RolCodigo.CONSULTA), "password": "", "confirmar_password": ""},
    )
    assert segundo.get("/usuarios/").status_code == 403


# --------------------------------------------------------------- activar/desactivar
def test_desactivar_y_activar_otra_cuenta(app, client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.CONSULTA)

    respuesta = client.post(f"/usuarios/{otro.id}/desactivar", follow_redirects=True)
    assert "fue desactivada" in texto(respuesta)
    assert recargar(Usuario, otro.id).activo is False
    assert servicio.MSG_CUENTA_DESACTIVADA in texto(iniciar_sesion(app.test_client(), "ana"))

    respuesta = client.post(f"/usuarios/{otro.id}/activar", follow_redirects=True)
    assert "fue activada" in texto(respuesta)
    assert recargar(Usuario, otro.id).activo is True
    assert iniciar_sesion(app.test_client(), "ana").status_code == 302


def test_desactivar_cierra_la_sesion_abierta_del_afectado(app, client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.CONSULTA)
    segundo = app.test_client()
    iniciar_sesion(segundo, "ana")
    client.post(f"/usuarios/{otro.id}/desactivar")
    assert segundo.get("/usuarios/").status_code == 302  # perdió la sesión


def test_no_puede_desactivarse_a_si_mismo(client, admin):
    respuesta = client.post(f"/usuarios/{admin.id}/desactivar", follow_redirects=True)
    assert "No puede desactivar su propia cuenta" in texto(respuesta)
    assert recargar(Usuario, admin.id).activo is True


# ---------------------------------------------------------------------- eliminar
def test_eliminar_cuenta_sin_historial(client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.CONSULTA)
    respuesta = client.post(f"/usuarios/{otro.id}/eliminar", follow_redirects=True)
    assert "fue eliminada" in texto(respuesta)
    assert recargar(Usuario, otro.id) is None


def test_no_elimina_cuentas_con_movimientos(client, admin):
    otro = crear_usuario_prueba("ana", RolCodigo.ENCARGADO)
    categoria, ubicacion = Categoria(nombre="Notebooks"), Ubicacion(nombre="Lab 1")
    db.session.add_all([categoria, ubicacion])
    db.session.commit()
    articulo = Articulo(codigo_inventario="LAB-0001", nombre="Notebook",
                        categoria_id=categoria.id, ubicacion_id=ubicacion.id)
    db.session.add(articulo)
    db.session.commit()
    db.session.add(Movimiento(articulo_id=articulo.id, usuario_id=otro.id,
                              tipo=TipoMovimiento.ENTRADA))
    db.session.commit()

    respuesta = client.post(f"/usuarios/{otro.id}/eliminar", follow_redirects=True)
    assert "tiene movimientos registrados" in texto(respuesta)
    assert recargar(Usuario, otro.id) is not None


def test_no_puede_eliminarse_a_si_mismo(client, admin):
    respuesta = client.post(f"/usuarios/{admin.id}/eliminar", follow_redirects=True)
    assert "No puede eliminar su propia cuenta" in texto(respuesta)
    assert recargar(Usuario, admin.id) is not None


# ------------------------------------------------------------ capa de servicio
def test_servicio_rechaza_actor_sin_rol_administrador(app):
    consulta = crear_usuario_prueba("consulta", RolCodigo.CONSULTA)
    objetivo = crear_usuario_prueba("objetivo", RolCodigo.CONSULTA)
    with pytest.raises(servicio.SinPermiso):
        servicio.cambiar_activo(objetivo, False, actor=consulta)
    with pytest.raises(servicio.SinPermiso):
        servicio.eliminar_usuario(objetivo, actor=consulta)
    with pytest.raises(servicio.SinPermiso):
        servicio.actualizar_usuario(
            objetivo, actor=consulta, nombre="X", email="x@laboratorio.com",
            username="xxx", rol_id=rol_id(RolCodigo.ADMINISTRADOR),
        )


def test_servicio_rechaza_actor_administrador_inactivo(app):
    inactivo = crear_usuario_prueba("viejo", RolCodigo.ADMINISTRADOR, activo=False)
    objetivo = crear_usuario_prueba("objetivo", RolCodigo.CONSULTA)
    with pytest.raises(servicio.SinPermiso):
        servicio.cambiar_activo(objetivo, False, actor=inactivo)


def test_servicio_valida_la_politica_de_contrasenas(app):
    assert servicio.validar_password("Abcdefg1") is None
    assert servicio.validar_password("abc") is not None
    assert servicio.validar_password("sololetras") is not None
    assert servicio.validar_password("12345678") is not None
    assert servicio.validar_password("a1" * 70) is not None  # > 128
