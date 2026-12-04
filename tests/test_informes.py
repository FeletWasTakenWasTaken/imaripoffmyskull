"""Pruebas de los informes y su exportación CSV (CA-020)."""
from datetime import date

import pytest

from extensions import db
from helpers_auth import crear_usuario_prueba, iniciar_sesion, texto
from models import Articulo, Categoria, EstadoArticulo, RolCodigo, TipoArticulo, Ubicacion
from services import movimientos as servicio_movimientos

RUTAS_INFORMES = (
    "/informes/",
    "/informes/inventario",
    "/informes/stock-bajo",
    "/informes/movimientos",
)


@pytest.fixture
def admin(client):
    usuario = crear_usuario_prueba("admin", RolCodigo.ADMINISTRADOR)
    iniciar_sesion(client, "admin")
    return usuario


@pytest.fixture
def catalogos(app):
    equipos = Categoria(nombre="Equipos", activo=True)
    insumos = Categoria(nombre="Insumos", activo=True)
    laboratorio = Ubicacion(nombre="Laboratorio", activo=True)
    deposito = Ubicacion(nombre="Depósito", activo=True)
    db.session.add_all([equipos, insumos, laboratorio, deposito])
    db.session.commit()
    return {
        "categorias": {"equipos": equipos, "insumos": insumos},
        "ubicaciones": {"laboratorio": laboratorio, "deposito": deposito},
    }


def _articulo(
    catalogos,
    codigo,
    *,
    categoria="equipos",
    ubicacion="laboratorio",
    tipo=TipoArticulo.EQUIPO,
    estado=EstadoArticulo.DISPONIBLE,
    cantidad=1,
    stock_minimo=0,
):
    articulo = Articulo(
        codigo_inventario=codigo,
        nombre=f"Artículo {codigo}",
        categoria_id=catalogos["categorias"][categoria].id,
        ubicacion_id=catalogos["ubicaciones"][ubicacion].id,
        tipo_articulo=tipo,
        estado=estado,
        cantidad=cantidad,
        stock_minimo=stock_minimo,
    )
    db.session.add(articulo)
    db.session.commit()
    return articulo


def _csv(respuesta):
    return respuesta.data.decode("utf-8-sig")


# ------------------------------------------------------------------ inventario
def test_informe_inventario_muestra_columnas_y_excluye_bajas(client, admin, catalogos):
    _articulo(catalogos, "EQ-1")
    _articulo(catalogos, "CONS-1", categoria="insumos", tipo=TipoArticulo.CONSUMIBLE,
              cantidad=10, stock_minimo=2)
    _articulo(catalogos, "BAJA-1", estado=EstadoArticulo.DADO_DE_BAJA, cantidad=0)

    cuerpo = texto(client.get("/informes/inventario"))

    for columna in ("Código", "Nombre", "Tipo", "Categoría", "Ubicación",
                    "Cantidad", "Stock mínimo", "Estado"):
        assert columna in cuerpo
    assert "EQ-1" in cuerpo and "CONS-1" in cuerpo
    assert "BAJA-1" not in cuerpo


@pytest.mark.parametrize(
    "consulta, incluido, excluido",
    [
        ("categoria=equipos", "EQ-1", "CONS-1"),
        ("categoria=insumos", "CONS-1", "EQ-1"),
        ("ubicacion=laboratorio", "EQ-1", "CONS-1"),
        ("ubicacion=deposito", "CONS-1", "EQ-1"),
        ("tipo=equipo", "EQ-1", "CONS-1"),
        ("tipo=consumible", "CONS-1", "EQ-1"),
    ],
)
def test_informe_inventario_filtra(
    client, admin, catalogos, consulta, incluido, excluido
):
    _articulo(catalogos, "EQ-1", categoria="equipos", ubicacion="laboratorio")
    _articulo(
        catalogos,
        "CONS-1",
        categoria="insumos",
        ubicacion="deposito",
        tipo=TipoArticulo.CONSUMIBLE,
        cantidad=10,
    )
    ids = {
        "equipos": catalogos["categorias"]["equipos"].id,
        "insumos": catalogos["categorias"]["insumos"].id,
        "laboratorio": catalogos["ubicaciones"]["laboratorio"].id,
        "deposito": catalogos["ubicaciones"]["deposito"].id,
    }
    clave, valor = consulta.split("=")
    if clave == "categoria":
        consulta = f"categoria={ids[valor]}"
    elif clave == "ubicacion":
        consulta = f"ubicacion={ids[valor]}"

    cuerpo = texto(client.get(f"/informes/inventario?{consulta}"))
    assert incluido in cuerpo
    assert excluido not in cuerpo


def test_informe_inventario_filtra_por_estado_baja(client, admin, catalogos):
    _articulo(catalogos, "EQ-1")
    _articulo(catalogos, "BAJA-1", estado=EstadoArticulo.DADO_DE_BAJA, cantidad=0)

    cuerpo = texto(client.get("/informes/inventario?estado=dado_de_baja"))
    assert "BAJA-1" in cuerpo
    assert "EQ-1" not in cuerpo


def test_exportacion_inventario_respeta_filtros_y_es_excel_friendly(
    client, admin, catalogos
):
    _articulo(catalogos, "EQ-1", categoria="equipos")
    _articulo(catalogos, "CONS-1", categoria="insumos",
              tipo=TipoArticulo.CONSUMIBLE, cantidad=10)

    respuesta = client.get(
        f"/informes/inventario.csv?categoria={catalogos['categorias']['equipos'].id}"
    )

    assert respuesta.status_code == 200
    assert respuesta.data.startswith(b"\xef\xbb\xbf")  # BOM UTF-8
    assert "attachment" in respuesta.headers["Content-Disposition"]
    assert "inventario_" in respuesta.headers["Content-Disposition"]
    contenido = _csv(respuesta)
    assert contenido.splitlines()[0].startswith("Código;Nombre;Tipo;")
    assert "EQ-1" in contenido and "CONS-1" not in contenido


# ------------------------------------------------------------------ stock bajo
def test_informe_stock_bajo_incluye_igual_al_minimo_y_excluye_baja(
    client, admin, catalogos
):
    _articulo(catalogos, "BAJO-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=3, stock_minimo=5)
    _articulo(catalogos, "IGUAL-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=5, stock_minimo=5)
    _articulo(catalogos, "NORMAL-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=6, stock_minimo=5)
    _articulo(catalogos, "SIN-MINIMO", tipo=TipoArticulo.CONSUMIBLE, cantidad=0, stock_minimo=0)
    _articulo(
        catalogos,
        "BAJA-1",
        estado=EstadoArticulo.DADO_DE_BAJA,
        cantidad=0,
        stock_minimo=5,
    )

    cuerpo = texto(client.get("/informes/stock-bajo"))
    assert "BAJO-1" in cuerpo and "IGUAL-1" in cuerpo
    assert "NORMAL-1" not in cuerpo
    assert "SIN-MINIMO" not in cuerpo
    assert "BAJA-1" not in cuerpo
    assert "Cantidad actual" in cuerpo and "Stock mínimo" in cuerpo


def test_exportacion_stock_bajo_contiene_solo_los_bajos(client, admin, catalogos):
    _articulo(catalogos, "BAJO-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=1, stock_minimo=2)
    _articulo(catalogos, "NORMAL-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=3, stock_minimo=2)

    respuesta = client.get("/informes/stock-bajo.csv")
    contenido = _csv(respuesta)
    assert "BAJO-1" in contenido
    assert "NORMAL-1" not in contenido
    assert respuesta.headers["Content-Disposition"].endswith('.csv"')


# ------------------------------------------------------------------ movimientos
def test_informe_movimientos_muestra_columnas_y_filtra_por_tipo(
    client, admin, catalogos
):
    articulo = _articulo(
        catalogos, "CONS-MOV", tipo=TipoArticulo.CONSUMIBLE, cantidad=10
    )
    servicio_movimientos.registrar_entrada(
        articulo, admin, cantidad=2, fecha=date(2026, 1, 10),
        observaciones="Entrada de prueba",
    )
    servicio_movimientos.registrar_salida(
        articulo, admin, cantidad=1, fecha=date(2026, 2, 10),
        responsable="Ana", observaciones="Salida de prueba",
    )

    cuerpo = texto(client.get("/informes/movimientos"))
    for columna in ("Fecha", "Tipo", "Artículo", "Cantidad", "Usuario",
                    "Responsable", "Observaciones"):
        assert columna in cuerpo
    assert "Entrada de prueba" in cuerpo
    assert "Salida de prueba" in cuerpo
    assert "Ana" in cuerpo

    solo_entradas = texto(client.get("/informes/movimientos?tipo=entrada"))
    assert "Entrada de prueba" in solo_entradas
    assert "Salida de prueba" not in solo_entradas

    solo_salidas = texto(client.get("/informes/movimientos?tipo=salida"))
    assert "Salida de prueba" in solo_salidas
    assert "Entrada de prueba" not in solo_salidas


def test_informe_movimientos_filtra_por_fechas_y_articulo(
    client, admin, catalogos
):
    enero = _articulo(
        catalogos, "CONS-ENERO", tipo=TipoArticulo.CONSUMIBLE, cantidad=5
    )
    febrero = _articulo(
        catalogos, "CONS-FEBRERO", tipo=TipoArticulo.CONSUMIBLE, cantidad=5
    )
    servicio_movimientos.registrar_entrada(
        enero, admin, cantidad=1, fecha=date(2026, 1, 10),
        observaciones="Movimiento de enero",
    )
    servicio_movimientos.registrar_entrada(
        febrero, admin, cantidad=1, fecha=date(2026, 2, 10),
        observaciones="Movimiento de febrero",
    )

    cuerpo = texto(
        client.get("/informes/movimientos?desde=2026-02-01&hasta=2026-02-28")
    )
    assert "Movimiento de febrero" in cuerpo
    assert "Movimiento de enero" not in cuerpo

    cuerpo = texto(
        client.get(f"/informes/movimientos?articulo={enero.id}")
    )
    assert "Movimiento de enero" in cuerpo
    assert "Movimiento de febrero" not in cuerpo


def test_exportacion_movimientos_respeta_el_tipo(client, admin, catalogos):
    articulo = _articulo(
        catalogos, "CONS-CSV", tipo=TipoArticulo.CONSUMIBLE, cantidad=10
    )
    servicio_movimientos.registrar_entrada(
        articulo, admin, cantidad=1, observaciones="Entrada CSV"
    )
    servicio_movimientos.registrar_salida(
        articulo, admin, cantidad=1, observaciones="Salida CSV"
    )

    respuesta = client.get("/informes/movimientos.csv?tipo=salida")
    contenido = _csv(respuesta)
    assert contenido.splitlines()[0].startswith("Fecha (UTC);Tipo;Artículo;")
    assert "Salida CSV" in contenido
    assert "Entrada CSV" not in contenido
    assert "movimientos_" in respuesta.headers["Content-Disposition"]


def test_exportacion_movimientos_respeta_fechas_y_articulo(
    client, admin, catalogos
):
    enero = _articulo(
        catalogos, "CONS-EXP-ENERO", tipo=TipoArticulo.CONSUMIBLE, cantidad=5
    )
    febrero = _articulo(
        catalogos, "CONS-EXP-FEBRERO", tipo=TipoArticulo.CONSUMIBLE, cantidad=5
    )
    servicio_movimientos.registrar_entrada(
        enero, admin, cantidad=1, fecha=date(2026, 1, 10),
        observaciones="Export enero",
    )
    servicio_movimientos.registrar_entrada(
        febrero, admin, cantidad=1, fecha=date(2026, 2, 10),
        observaciones="Export febrero",
    )

    por_articulo = _csv(
        client.get(f"/informes/movimientos.csv?articulo={enero.id}")
    )
    assert "Export enero" in por_articulo
    assert "Export febrero" not in por_articulo

    por_fecha = _csv(
        client.get("/informes/movimientos.csv?desde=2026-02-01&hasta=2026-02-28")
    )
    assert "Export febrero" in por_fecha
    assert "Export enero" not in por_fecha


# ------------------------------------------------------------------ permisos
def test_informes_requieren_sesion(client):
    for ruta in RUTAS_INFORMES:
        respuesta = client.get(ruta)
        assert respuesta.status_code == 302
        assert "/auth/login" in respuesta.headers["Location"]
    assert client.get("/informes/inventario.csv").status_code == 302


@pytest.mark.parametrize("rol", RolCodigo.TODOS)
def test_todos_los_roles_pueden_consultar_y_exportar(client, rol):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")

    for ruta in RUTAS_INFORMES:
        assert client.get(ruta).status_code == 200, ruta
    for ruta in (
        "/informes/inventario.csv",
        "/informes/stock-bajo.csv",
        "/informes/movimientos.csv",
    ):
        respuesta = client.get(ruta)
        assert respuesta.status_code == 200
        assert respuesta.data.startswith(b"\xef\xbb\xbf")


def test_los_informes_son_de_solo_lectura(client, admin):
    assert client.post("/informes/inventario").status_code == 405
    assert client.post("/informes/stock-bajo").status_code == 405
    assert client.post("/informes/movimientos").status_code == 405
