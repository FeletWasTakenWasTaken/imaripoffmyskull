"""Pruebas del panel de control (CA-019): indicadores, recientes y permisos."""
from datetime import date, timedelta

import pytest

from extensions import db
from helpers_auth import crear_usuario_prueba, iniciar_sesion, texto
from models import Articulo, Categoria, EstadoArticulo, RolCodigo, TipoArticulo, Ubicacion
from services import informes as servicio
from services import movimientos as servicio_movimientos


@pytest.fixture
def admin(client):
    usuario = crear_usuario_prueba("admin", RolCodigo.ADMINISTRADOR)
    iniciar_sesion(client, "admin")
    return usuario


@pytest.fixture
def catalogos(app):
    categoria = Categoria(nombre="Equipos", activo=True)
    ubicacion = Ubicacion(nombre="Laboratorio", activo=True)
    db.session.add_all([categoria, ubicacion])
    db.session.commit()
    return categoria, ubicacion


def _articulo(catalogos, codigo, *, estado=EstadoArticulo.DISPONIBLE,
              cantidad=1, stock_minimo=0, tipo=TipoArticulo.EQUIPO):
    categoria, ubicacion = catalogos
    articulo = Articulo(
        codigo_inventario=codigo,
        nombre=f"Artículo {codigo}",
        categoria_id=categoria.id,
        ubicacion_id=ubicacion.id,
        tipo_articulo=tipo,
        estado=estado,
        cantidad=cantidad,
        stock_minimo=stock_minimo,
    )
    db.session.add(articulo)
    db.session.commit()
    return articulo


def test_dashboard_con_base_vacia_muestra_ceros(client, admin):
    respuesta = client.get("/")
    cuerpo = texto(respuesta)

    assert respuesta.status_code == 200
    assert "Sistema de gestión de existencias" in cuerpo
    assert "Todavía no hay movimientos registrados." in cuerpo
    assert "Registros de artículos" in cuerpo
    assert "Unidades en inventario" in cuerpo
    assert servicio.resumen_panel() == {
        "registros_articulos": 0,
        "unidades_inventario": 0,
        "disponibles": 0,
        "stock_bajo": 0,
        "fuera_de_servicio": 0,
        "en_reparacion": 0,
        "prestamos_pendientes": 0,
        "prestamos_vencidos": 0,
    }


def test_resumen_panel_separa_registros_unidades_y_excluye_bajas(catalogos):
    _articulo(catalogos, "EQ-OK")
    _articulo(catalogos, "EQ-PRESTADO", estado=EstadoArticulo.PRESTADO)
    _articulo(catalogos, "EQ-REPARACION", estado=EstadoArticulo.EN_REPARACION)
    _articulo(
        catalogos, "EQ-FUERA", estado=EstadoArticulo.FUERA_DE_SERVICIO, cantidad=0
    )
    _articulo(
        catalogos, "CONS-BAJO", tipo=TipoArticulo.CONSUMIBLE, cantidad=3,
        stock_minimo=5,
    )
    _articulo(
        catalogos, "CONS-IGUAL", tipo=TipoArticulo.CONSUMIBLE, cantidad=10,
        stock_minimo=10,
    )
    _articulo(
        catalogos, "CONS-NORMAL", tipo=TipoArticulo.CONSUMIBLE, cantidad=20,
        stock_minimo=5,
    )
    _articulo(
        catalogos, "CONS-BAJA", tipo=TipoArticulo.CONSUMIBLE, cantidad=0,
        stock_minimo=10, estado=EstadoArticulo.DADO_DE_BAJA,
    )

    resumen = servicio.resumen_panel()

    assert resumen["registros_articulos"] == 8          # incluye la baja
    assert resumen["unidades_inventario"] == 36         # 1+1+1+0+3+10+20, sin la baja
    assert resumen["disponibles"] == 4                  # EQ-OK + tres consumibles
    assert resumen["stock_bajo"] == 2                   # CONS-BAJO y CONS-IGUAL
    assert resumen["fuera_de_servicio"] == 1
    assert resumen["en_reparacion"] == 1
    assert resumen["prestamos_pendientes"] == 0
    assert resumen["prestamos_vencidos"] == 0


def test_resumen_panel_cuenta_prestamos_pendientes_y_vencidos(
    catalogos, admin
):
    hoy = date.today()
    pendiente = _articulo(catalogos, "EQ-PENDIENTE")
    vencido = _articulo(catalogos, "EQ-VENCIDO")

    servicio_movimientos.registrar_prestamo(
        pendiente,
        admin,
        "Ana",
        fecha=hoy,
        fecha_esperada_devolucion=hoy + timedelta(days=5),
    )
    servicio_movimientos.registrar_prestamo(
        vencido,
        admin,
        "Luis",
        fecha=hoy - timedelta(days=20),
        fecha_esperada_devolucion=hoy - timedelta(days=2),
    )

    resumen = servicio.resumen_panel()
    assert resumen["prestamos_pendientes"] == 2
    assert resumen["prestamos_vencidos"] == 1


def test_dashboard_muestra_movimientos_recientes(
    client, catalogos, admin
):
    articulo = _articulo(
        catalogos, "CONS-MOV", tipo=TipoArticulo.CONSUMIBLE, cantidad=5
    )
    servicio_movimientos.registrar_entrada(
        articulo, admin, cantidad=2, observaciones="Compra demo"
    )

    cuerpo = texto(client.get("/"))

    assert "CONS-MOV" in cuerpo
    assert "Entrada" in cuerpo
    assert admin.nombre in cuerpo
    assert "Compra demo" not in cuerpo  # el resumen no muestra observaciones


@pytest.mark.parametrize(
    "rol, ve_gestion",
    [
        (RolCodigo.ADMINISTRADOR, True),
        (RolCodigo.ENCARGADO, True),
        (RolCodigo.TECNICO, False),
        (RolCodigo.CONSULTA, False),
    ],
)
def test_dashboard_muestra_acciones_segun_rol(client, rol, ve_gestion):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")
    cuerpo = texto(client.get("/"))

    assert ("Nuevo artículo" in cuerpo) is ve_gestion
    assert ("Registrar entrada" in cuerpo) is ve_gestion
    assert "Informes" in cuerpo
    assert "Historial de movimientos" in cuerpo
