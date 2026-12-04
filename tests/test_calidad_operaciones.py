"""Regresiones de calidad: CSRF, referencias, redirecciones, errores y lectura segura."""
from datetime import date

import pytest

from extensions import db
from helpers_auth import crear_usuario_prueba, iniciar_sesion, texto
from models import (
    Articulo,
    Categoria,
    EstadoArticulo,
    Movimiento,
    RolCodigo,
    TipoArticulo,
    TipoMovimiento,
    Ubicacion,
    Usuario,
)


@pytest.fixture
def admin(client):
    usuario = crear_usuario_prueba("admin", RolCodigo.ADMINISTRADOR)
    iniciar_sesion(client, "admin")
    return usuario


@pytest.fixture
def base(app):
    categoria = Categoria(nombre="Equipos", activo=True)
    ubicacion = Ubicacion(nombre="Laboratorio 1", activo=True)
    db.session.add_all([categoria, ubicacion])
    db.session.commit()
    return {"categoria": categoria, "ubicacion": ubicacion}


def _articulo(base, *, codigo="CAL-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=1):
    articulo = Articulo(
        codigo_inventario=codigo,
        nombre=f"Artículo {codigo}",
        categoria_id=base["categoria"].id,
        ubicacion_id=base["ubicacion"].id,
        tipo_articulo=tipo,
        cantidad=cantidad,
        estado=EstadoArticulo.DISPONIBLE,
    )
    db.session.add(articulo)
    db.session.commit()
    return articulo


def _recargar(modelo, id_):
    db.session.expire_all()
    return db.session.get(modelo, id_)


def _datos_articulo(base, **extra):
    datos = {
        "codigo_inventario": "NUEVO-1",
        "nombre": "Artículo nuevo",
        "descripcion": "",
        "marca": "",
        "modelo": "",
        "numero_serie": "",
        "categoria_id": base["categoria"].id,
        "ubicacion_id": base["ubicacion"].id,
        "tipo_articulo": TipoArticulo.CONSUMIBLE,
        "cantidad": "2",
        "stock_minimo": "0",
        "observaciones": "",
    }
    datos.update(extra)
    return datos


# --------------------------------------------------------------------------- CSRF
def test_post_sin_csrf_no_modifica_articulos_catalogos_usuarios_ni_stock(
    app, client, admin, base
):
    articulo = _articulo(base, cantidad=2)
    objetivo = crear_usuario_prueba("objetivo", RolCodigo.CONSULTA)
    app.config["WTF_CSRF_ENABLED"] = True

    assert client.post(f"/articulos/{articulo.id}/eliminar").status_code == 400
    assert client.post(
        f"/catalogos/categorias/{base['categoria'].id}/desactivar"
    ).status_code == 400
    assert client.post(f"/usuarios/{objetivo.id}/desactivar").status_code == 400
    assert client.post(
        "/movimientos/entrada",
        data={
            "articulo_id": articulo.id,
            "cantidad": 1,
            "fecha": date.today().isoformat(),
            "observaciones": "",
        },
    ).status_code == 400

    assert _recargar(Articulo, articulo.id).estado == EstadoArticulo.DISPONIBLE
    assert _recargar(Articulo, articulo.id).cantidad == 2
    assert _recargar(Categoria, base["categoria"].id).activo is True
    assert _recargar(Usuario, objetivo.id).activo is True
    db.session.expire_all()
    assert db.session.scalar(db.select(db.func.count(Movimiento.id))) == 0


# --------------------------------------------------- referencias inexistentes
def test_movimiento_con_articulo_inexistente_no_crea_historial(client, admin, base):
    articulo = _articulo(base, cantidad=2)

    respuesta = client.post(
        "/movimientos/entrada",
        data={
            "articulo_id": 9999,
            "cantidad": 1,
            "fecha": date.today().isoformat(),
            "observaciones": "",
        },
    )

    assert respuesta.status_code == 200
    assert "Seleccione un artículo válido." in texto(respuesta)
    assert _recargar(Articulo, articulo.id).cantidad == 2
    db.session.expire_all()
    assert db.session.scalar(db.select(db.func.count(Movimiento.id))) == 0


def test_devolucion_con_prestamo_inexistente_muestra_error_en_espanol(client, admin):
    respuesta = client.post(
        "/movimientos/devolucion",
        data={
            "prestamo_id": 9999,
            "fecha": date.today().isoformat(),
            "responsable": "",
            "observaciones": "",
        },
    )

    assert respuesta.status_code == 200
    assert "Seleccione un préstamo pendiente válido." in texto(respuesta)
    db.session.expire_all()
    assert db.session.scalar(db.select(db.func.count(Movimiento.id))) == 0


def test_articulo_con_categoria_inexistente_no_se_crea(client, admin, base):
    respuesta = client.post(
        "/articulos/nuevo",
        data=_datos_articulo(base, categoria_id=9999),
    )

    assert respuesta.status_code == 200
    assert "Seleccione una categoría activa válida." in texto(respuesta)
    db.session.expire_all()
    assert db.session.scalar(db.select(db.func.count(Articulo.id))) == 0


# ------------------------------------------------------- opciones vacías / UX
def test_formulario_de_movimiento_avisa_si_no_hay_articulos(client, admin):
    respuesta = client.get("/movimientos/entrada")
    assert respuesta.status_code == 200
    assert "No hay registros disponibles para esta operación." in texto(respuesta)


def test_formulario_de_articulo_avisa_si_faltan_catalogos(client, admin):
    respuesta = client.get("/articulos/nuevo")
    assert respuesta.status_code == 200
    assert "debe existir al menos una categoría y una ubicación activas" in texto(
        respuesta
    )


# --------------------------------------------------------------- redirecciones
def test_alta_de_articulo_redirige_al_detalle_y_registra_entrada(client, admin, base):
    respuesta = client.post("/articulos/nuevo", data=_datos_articulo(base))

    assert respuesta.status_code == 302
    db.session.expire_all()
    articulo = db.session.scalar(
        db.select(Articulo).where(Articulo.codigo_inventario == "NUEVO-1")
    )
    assert articulo is not None
    assert respuesta.headers["Location"].endswith(f"/articulos/{articulo.id}")
    assert articulo.cantidad == 2

    movimiento = db.session.scalar(
        db.select(Movimiento).where(Movimiento.articulo_id == articulo.id)
    )
    assert movimiento is not None
    assert movimiento.tipo == TipoMovimiento.ENTRADA
    assert movimiento.cantidad == 2


def test_movimiento_redirige_al_detalle_y_actualiza_el_stock(client, admin, base):
    articulo = _articulo(base, cantidad=2)

    respuesta = client.post(
        "/movimientos/entrada",
        data={
            "articulo_id": articulo.id,
            "cantidad": 3,
            "fecha": date.today().isoformat(),
            "observaciones": "Compra",
        },
    )

    assert respuesta.status_code == 302
    db.session.expire_all()
    movimiento = db.session.scalar(
        db.select(Movimiento).where(Movimiento.articulo_id == articulo.id)
    )
    assert movimiento is not None
    assert respuesta.headers["Location"].endswith(f"/movimientos/{movimiento.id}")
    assert db.session.get(Articulo, articulo.id).cantidad == 5


# --------------------------------------------------- lectura sin efectos laterales
def test_rutas_de_accion_solo_aceptan_post_y_la_lectura_no_modifica(
    client, admin, base
):
    articulo = _articulo(base)
    objetivo = crear_usuario_prueba("objetivo", RolCodigo.CONSULTA)

    assert client.get(f"/articulos/{articulo.id}/eliminar").status_code == 405
    assert client.get(
        f"/catalogos/categorias/{base['categoria'].id}/desactivar"
    ).status_code == 405
    assert client.get(f"/usuarios/{objetivo.id}/desactivar").status_code == 405
    assert client.post(f"/articulos/{articulo.id}").status_code == 405

    # La preselección por GET tampoco mueve stock ni crea historial.
    assert client.get(f"/movimientos/entrada?articulo_id={articulo.id}").status_code == 200

    assert _recargar(Articulo, articulo.id).estado == EstadoArticulo.DISPONIBLE
    assert _recargar(Articulo, articulo.id).cantidad == 1
    assert _recargar(Categoria, base["categoria"].id).activo is True
    assert _recargar(Usuario, objetivo.id).activo is True
    db.session.expire_all()
    assert db.session.scalar(db.select(db.func.count(Movimiento.id))) == 0


# ------------------------------------------------------------------- error 500
def test_error_interno_muestra_la_plantilla_500(app, client, admin, monkeypatch):
    def fallar(*_args, **_kwargs):
        raise RuntimeError("fallo simulado")

    app.config["PROPAGATE_EXCEPTIONS"] = False
    monkeypatch.setattr("services.movimientos.consultar_movimientos", fallar)

    respuesta = client.get("/movimientos/")
    assert respuesta.status_code == 500
    assert "Ocurrió un problema inesperado" in texto(respuesta)
