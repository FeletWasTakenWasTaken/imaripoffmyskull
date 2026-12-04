"""Pruebas del módulo de movimientos (CA-008 a CA-015).

Se combinan pruebas de servicio (rápidas, sin HTTP) con pruebas de rutas,
permisos e integridad. La base de pruebas es SQLite en memoria y cada prueba
recibe una base limpia desde ``tests/conftest.py``.
"""
from datetime import date, timedelta
import sqlite3

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from extensions import db
from helpers_auth import crear_usuario_prueba, iniciar_sesion, texto
from migraciones import migrar_esquema
from models import (
    Articulo,
    Categoria,
    EstadoArticulo,
    HistorialInmutableError,
    Movimiento,
    Rol,
    RolCodigo,
    TipoArticulo,
    TipoMovimiento,
    Ubicacion,
    Usuario,
)
from services import articulos as sa
from services import movimientos as sm


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
@pytest.fixture
def base(app):
    rol = db.session.scalar(db.select(Rol).filter_by(codigo=RolCodigo.ENCARGADO))
    usuario = Usuario(
        nombre="Encargado",
        email="encargado@laboratorio.com",
        username="encargado",
        rol_id=rol.id,
    )
    usuario.set_password("Clave12345")
    categoria = Categoria(nombre="Equipos")
    ubicacion_1 = Ubicacion(nombre="Laboratorio 1")
    ubicacion_2 = Ubicacion(nombre="Depósito")
    ubicacion_3 = Ubicacion(nombre="Laboratorio 2")
    ubicacion_inactiva = Ubicacion(nombre="Depósito viejo", activo=False)
    db.session.add_all(
        [usuario, categoria, ubicacion_1, ubicacion_2, ubicacion_3, ubicacion_inactiva]
    )
    db.session.commit()
    return {
        "usuario": usuario,
        "categoria": categoria,
        "u1": ubicacion_1,
        "u2": ubicacion_2,
        "u3": ubicacion_3,
        "inactiva": ubicacion_inactiva,
    }


def _articulo(
    base,
    *,
    codigo="EQ-1",
    tipo=TipoArticulo.EQUIPO,
    cantidad=1,
    estado=EstadoArticulo.DISPONIBLE,
    ubicacion=None,
):
    articulo = Articulo(
        codigo_inventario=codigo,
        nombre=f"Artículo {codigo}",
        categoria_id=base["categoria"].id,
        ubicacion_id=(ubicacion or base["u1"]).id,
        tipo_articulo=tipo,
        cantidad=cantidad,
        estado=estado,
    )
    db.session.add(articulo)
    db.session.commit()
    return articulo


def _recargar_articulo(articulo):
    db.session.expire_all()
    return db.session.get(Articulo, articulo.id)


def _movimientos_de(articulo):
    db.session.expire_all()
    return db.session.scalars(
        db.select(Movimiento)
        .where(Movimiento.articulo_id == articulo.id)
        .order_by(Movimiento.id)
    ).all()


def _hoy():
    """Fecha de referencia del servicio (UTC), para no mezclar zonas horarias."""
    return sm.hoy_utc()


# ---------------------------------------------------------------------------
# A. Entrada
# ---------------------------------------------------------------------------
def test_entrada_consumible_suma_y_registra_movimiento(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)

    movimiento = sm.registrar_entrada(articulo, base["usuario"], 3)

    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 8
    assert articulo.estado == EstadoArticulo.DISPONIBLE
    assert movimiento.tipo == TipoMovimiento.ENTRADA
    assert movimiento.cantidad == 3
    assert movimiento.estado_anterior == EstadoArticulo.DISPONIBLE
    assert movimiento.estado_nuevo == EstadoArticulo.DISPONIBLE


def test_entrada_inicial_de_equipo_crea_movimiento_y_no_duplica(base):
    articulo = sa.crear_articulo(
        codigo_inventario="EQ-INICIAL",
        nombre="Equipo inicial",
        categoria_id=base["categoria"].id,
        ubicacion_id=base["u1"].id,
        tipo_articulo=TipoArticulo.EQUIPO,
        cantidad=1,
        usuario=base["usuario"],
    )

    movimientos = _movimientos_de(articulo)
    assert len(movimientos) == 1
    assert movimientos[0].tipo == TipoMovimiento.ENTRADA
    assert movimientos[0].cantidad == 1
    assert _recargar_articulo(articulo).cantidad == 1

    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_entrada(articulo, base["usuario"], 1)
    assert len(_movimientos_de(articulo)) == 1


def test_entrada_inicial_de_consumible_registra_la_cantidad(base):
    articulo = sa.crear_articulo(
        codigo_inventario="LOTE-INICIAL",
        nombre="Lote inicial",
        categoria_id=base["categoria"].id,
        ubicacion_id=base["u1"].id,
        tipo_articulo=TipoArticulo.CONSUMIBLE,
        cantidad=7,
        usuario=base["usuario"],
    )

    assert _recargar_articulo(articulo).cantidad == 7
    movimientos = _movimientos_de(articulo)
    assert len(movimientos) == 1
    assert movimientos[0].cantidad == 7


def test_crear_articulo_con_stock_sin_usuario_no_deja_articulo(base):
    with pytest.raises(sa.ErrorArticulo):
        sa.crear_articulo(
            codigo_inventario="SIN-USER",
            nombre="Sin usuario",
            categoria_id=base["categoria"].id,
            ubicacion_id=base["u1"].id,
            tipo_articulo=TipoArticulo.CONSUMIBLE,
            cantidad=2,
            usuario=None,
        )
    assert db.session.scalar(db.select(db.func.count(Articulo.id))) == 0


def test_rollback_si_falla_el_movimiento_inicial(base, monkeypatch):
    def fallar(*_args, **_kwargs):
        raise sm.ErrorMovimiento("Fallo simulado del movimiento")

    monkeypatch.setattr(sm, "registrar_entrada", fallar)

    with pytest.raises(sa.ErrorArticulo):
        sa.crear_articulo(
            codigo_inventario="ROLLBACK-1",
            nombre="Debe revertirse",
            categoria_id=base["categoria"].id,
            ubicacion_id=base["u1"].id,
            tipo_articulo=TipoArticulo.CONSUMIBLE,
            cantidad=4,
            usuario=base["usuario"],
        )

    assert db.session.scalar(db.select(db.func.count(Articulo.id))) == 0
    assert db.session.scalar(db.select(db.func.count(Movimiento.id))) == 0


@pytest.mark.parametrize("cantidad", [0, -1])
def test_entrada_rechaza_cantidades_no_positivas(base, cantidad):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_entrada(articulo, base["usuario"], cantidad)
    assert _recargar_articulo(articulo).cantidad == 5


def test_entrada_rechaza_articulo_dado_de_baja(base):
    articulo = _articulo(
        base,
        tipo=TipoArticulo.CONSUMIBLE,
        cantidad=0,
        estado=EstadoArticulo.DADO_DE_BAJA,
    )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_entrada(articulo, base["usuario"], 1)


# ---------------------------------------------------------------------------
# B. Salida
# ---------------------------------------------------------------------------
def test_salida_parcial_y_sin_stock_no_confunde_con_baja(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)

    sm.registrar_salida(articulo, base["usuario"], 2)
    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 3
    assert articulo.estado == EstadoArticulo.DISPONIBLE

    sm.registrar_salida(articulo, base["usuario"], 3)
    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 0
    assert articulo.estado == EstadoArticulo.FUERA_DE_SERVICIO
    assert articulo.estado != EstadoArticulo.DADO_DE_BAJA


def test_salida_rechaza_stock_insuficiente(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=2)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_salida(articulo, base["usuario"], 3)
    assert _recargar_articulo(articulo).cantidad == 2


def test_salida_de_equipo_disponible_lo_deja_fuera_de_servicio(base):
    articulo = _articulo(base)
    movimiento = sm.registrar_salida(articulo, base["usuario"], 1)
    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 0
    assert articulo.estado == EstadoArticulo.FUERA_DE_SERVICIO
    assert movimiento.tipo == TipoMovimiento.SALIDA
    assert movimiento.cantidad == 1


def test_salida_rechaza_equipo_prestado_o_en_reparacion(base):
    prestado = _articulo(base, codigo="EQ-P", estado=EstadoArticulo.PRESTADO)
    reparacion = _articulo(
        base, codigo="EQ-R", estado=EstadoArticulo.EN_REPARACION
    )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_salida(prestado, base["usuario"], 1)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_salida(reparacion, base["usuario"], 1)


# ---------------------------------------------------------------------------
# C. Préstamo
# ---------------------------------------------------------------------------
def test_prestamo_exitoso_guarda_fecha_esperada(base):
    articulo = _articulo(base)
    movimiento = sm.registrar_prestamo(
        articulo,
        base["usuario"],
        "Juan Pérez",
        fecha=_hoy(),
        fecha_esperada_devolucion=_hoy() + timedelta(days=3),
    )

    articulo = _recargar_articulo(articulo)
    assert articulo.estado == EstadoArticulo.PRESTADO
    assert movimiento.tipo == TipoMovimiento.PRESTAMO
    assert movimiento.fecha_esperada_devolucion is not None
    assert movimiento.responsable == "Juan Pérez"


def test_prestamo_rechaza_consumibles(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_prestamo(
            articulo,
            base["usuario"],
            "Juan",
            fecha_esperada_devolucion=_hoy() + timedelta(days=1),
        )


def test_prestamo_duplicado_mientras_hay_uno_pendiente(base):
    articulo = _articulo(base)
    sm.registrar_prestamo(
        articulo,
        base["usuario"],
        "Juan",
        fecha_esperada_devolucion=_hoy() + timedelta(days=1),
    )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_prestamo(
            articulo,
            base["usuario"],
            "Ana",
            fecha_esperada_devolucion=_hoy() + timedelta(days=1),
        )


def test_prestamo_sin_fecha_esperada_o_con_fecha_invalida(base):
    articulo = _articulo(base)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_prestamo(
            articulo,
            base["usuario"],
            "Juan",
            fecha=_hoy(),
            fecha_esperada_devolucion=None,
        )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_prestamo(
            articulo,
            base["usuario"],
            "Juan",
            fecha=_hoy(),
            fecha_esperada_devolucion=_hoy() - timedelta(days=1),
        )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_prestamo(
            articulo,
            base["usuario"],
            "   ",
            fecha_esperada_devolucion=_hoy() + timedelta(days=1),
        )


# ---------------------------------------------------------------------------
# D. Devolución
# ---------------------------------------------------------------------------
def test_devolucion_cierra_el_prestamo_y_conserva_la_relacion(base):
    articulo = _articulo(base)
    prestamo = sm.registrar_prestamo(
        articulo,
        base["usuario"],
        "Juan",
        fecha=_hoy(),
        fecha_esperada_devolucion=_hoy() + timedelta(days=2),
    )

    devolucion = sm.registrar_devolucion(
        prestamo,
        base["usuario"],
        fecha=_hoy(),
        responsable="Juan",
        observaciones="Devuelto en buen estado",
    )

    articulo = _recargar_articulo(articulo)
    assert articulo.estado == EstadoArticulo.DISPONIBLE
    assert devolucion.tipo == TipoMovimiento.DEVOLUCION
    assert devolucion.movimiento_origen_id == prestamo.id
    db.session.expire_all()
    assert db.session.get(Movimiento, prestamo.id).movimiento_retorno.id == devolucion.id


def test_devolucion_duplicada_es_rechazada(base):
    articulo = _articulo(base)
    prestamo = sm.registrar_prestamo(
        articulo,
        base["usuario"],
        "Juan",
        fecha_esperada_devolucion=_hoy() + timedelta(days=1),
    )
    sm.registrar_devolucion(prestamo, base["usuario"], fecha=_hoy())

    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_devolucion(prestamo, base["usuario"], fecha=_hoy())

    devoluciones = db.session.scalars(
        db.select(Movimiento).where(Movimiento.tipo == TipoMovimiento.DEVOLUCION)
    ).all()
    assert len(devoluciones) == 1


def test_devolucion_de_prestamo_inexistente_es_rechazada(base):
    with pytest.raises(sm.ErrorMovimiento):
        sm.obtener_prestamo(9999)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_devolucion(None, base["usuario"])


def test_devolucion_no_puede_ser_anterior_al_prestamo(base):
    articulo = _articulo(base)
    prestamo = sm.registrar_prestamo(
        articulo,
        base["usuario"],
        "Juan",
        fecha=_hoy(),
        fecha_esperada_devolucion=_hoy() + timedelta(days=1),
    )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_devolucion(
            prestamo, base["usuario"], fecha=_hoy() - timedelta(days=1)
        )


# ---------------------------------------------------------------------------
# E. Traslado
# ---------------------------------------------------------------------------
def test_traslado_total_de_consumible_cambia_la_ubicacion(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)
    movimiento = sm.registrar_traslado(
        articulo, base["u2"], base["usuario"], 5
    )
    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 5
    assert articulo.ubicacion_id == base["u2"].id
    assert movimiento.tipo == TipoMovimiento.TRASLADO
    assert movimiento.ubicacion_origen_id == base["u1"].id
    assert movimiento.ubicacion_destino_id == base["u2"].id


def test_traslado_parcial_divide_el_lote_sin_cambiar_su_significado(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=10)
    movimiento = sm.registrar_traslado(articulo, base["u2"], base["usuario"], 4)

    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 6
    assert articulo.ubicacion_id == base["u1"].id

    db.session.expire_all()
    lotes = db.session.scalars(
        db.select(Articulo).where(
            Articulo.codigo_inventario.like(f"{articulo.codigo_inventario}-T%")
        )
    ).all()
    assert len(lotes) == 1
    lote = lotes[0]
    assert lote.cantidad == 4
    assert lote.ubicacion_id == base["u2"].id
    assert lote.tipo_articulo == TipoArticulo.CONSUMIBLE
    assert lote.codigo_inventario in (movimiento.observaciones or "")
    assert articulo.cantidad + lote.cantidad == 10


def test_traslado_de_equipo(base):
    articulo = _articulo(base)
    sm.registrar_traslado(articulo, base["u2"], base["usuario"], 1)
    assert _recargar_articulo(articulo).ubicacion_id == base["u2"].id


def test_traslado_rechaza_origen_destino_iguales(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_traslado(articulo, base["u1"], base["usuario"], 1)
    assert _recargar_articulo(articulo).cantidad == 5


def test_traslado_rechaza_ubicacion_inactiva(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_traslado(articulo, base["inactiva"], base["usuario"], 1)


def test_traslado_rechaza_origen_que_no_es_el_actual(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_traslado(
            articulo, base["u2"], base["usuario"], 1, ubicacion_origen=base["u3"]
        )


def test_traslado_rechaza_cantidad_mayor_al_lote(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=2)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_traslado(articulo, base["u2"], base["usuario"], 3)
    assert _recargar_articulo(articulo).cantidad == 2


def test_traslado_de_equipo_exige_cantidad_uno(base):
    articulo = _articulo(base)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_traslado(articulo, base["u2"], base["usuario"], 2)


# ---------------------------------------------------------------------------
# F/G. Reparación y retorno
# ---------------------------------------------------------------------------
def test_reparacion_y_retorno_conservan_la_relacion(base):
    articulo = _articulo(base)
    reparacion = sm.registrar_reparacion(
        articulo, base["usuario"], observaciones="No enciende"
    )
    assert _recargar_articulo(articulo).estado == EstadoArticulo.EN_REPARACION

    retorno = sm.registrar_retorno_reparacion(
        reparacion,
        base["usuario"],
        resultado=EstadoArticulo.DISPONIBLE,
        observaciones="Se reemplazó la fuente",
    )

    articulo = _recargar_articulo(articulo)
    assert articulo.estado == EstadoArticulo.DISPONIBLE
    assert retorno.tipo == TipoMovimiento.RETORNO_REPARACION
    assert retorno.movimiento_origen_id == reparacion.id
    assert retorno.observaciones == "Se reemplazó la fuente"


def test_retorno_de_reparacion_fuera_de_servicio(base):
    articulo = _articulo(base)
    reparacion = sm.registrar_reparacion(articulo, base["usuario"])
    sm.registrar_retorno_reparacion(
        reparacion, base["usuario"], resultado=EstadoArticulo.FUERA_DE_SERVICIO
    )
    assert _recargar_articulo(articulo).estado == EstadoArticulo.FUERA_DE_SERVICIO


def test_reparacion_rechaza_consumibles_y_equipos_no_disponibles(base):
    consumible = _articulo(
        base, codigo="C-R", tipo=TipoArticulo.CONSUMIBLE, cantidad=5
    )
    prestado = _articulo(base, codigo="EQ-PR", estado=EstadoArticulo.PRESTADO)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_reparacion(consumible, base["usuario"])
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_reparacion(prestado, base["usuario"])


def test_reparacion_duplicada_es_rechazada(base):
    articulo = _articulo(base)
    sm.registrar_reparacion(articulo, base["usuario"])
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_reparacion(articulo, base["usuario"])


def test_retorno_de_reparacion_duplicado_o_sin_origen(base):
    articulo = _articulo(base)
    reparacion = sm.registrar_reparacion(articulo, base["usuario"])
    sm.registrar_retorno_reparacion(reparacion, base["usuario"])

    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_retorno_reparacion(reparacion, base["usuario"])
    with pytest.raises(sm.ErrorMovimiento):
        sm.obtener_reparacion(9999)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_retorno_reparacion(None, base["usuario"])


def test_retorno_reparacion_no_puede_ser_anterior_al_envio(base):
    articulo = _articulo(base)
    reparacion = sm.registrar_reparacion(
        articulo, base["usuario"], fecha=_hoy()
    )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_retorno_reparacion(
            reparacion,
            base["usuario"],
            fecha=_hoy() - timedelta(days=1),
        )


# ---------------------------------------------------------------------------
# H. Baja definitiva
# ---------------------------------------------------------------------------
def test_baja_de_equipo_conserva_el_registro(base):
    articulo = _articulo(base)
    movimiento = sm.registrar_baja(
        articulo, base["usuario"], motivo="Placa madre irreparable"
    )
    articulo = _recargar_articulo(articulo)
    assert articulo.estado == EstadoArticulo.DADO_DE_BAJA
    assert articulo.cantidad == 0
    assert movimiento.tipo == TipoMovimiento.BAJA
    assert movimiento.cantidad == 1
    assert movimiento.observaciones == "Placa madre irreparable"


def test_baja_rechaza_equipo_prestado_o_en_reparacion(base):
    prestado = _articulo(base, codigo="EQ-BP", estado=EstadoArticulo.PRESTADO)
    reparacion = _articulo(
        base, codigo="EQ-BR", estado=EstadoArticulo.EN_REPARACION
    )
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_baja(prestado, base["usuario"], motivo="x")
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_baja(reparacion, base["usuario"], motivo="x")


def test_baja_duplicada_es_rechazada(base):
    articulo = _articulo(base)
    sm.registrar_baja(articulo, base["usuario"], motivo="x")
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_baja(articulo, base["usuario"], motivo="otra")


def test_baja_parcial_y_total_de_consumible(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=10)

    sm.registrar_baja(articulo, base["usuario"], cantidad=3, motivo="Rotura")
    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 7
    assert articulo.estado == EstadoArticulo.DISPONIBLE

    sm.registrar_baja(articulo, base["usuario"], cantidad=7, motivo="Descarte")
    articulo = _recargar_articulo(articulo)
    assert articulo.cantidad == 0
    assert articulo.estado == EstadoArticulo.DADO_DE_BAJA

    bajas = db.session.scalars(
        db.select(Movimiento).where(Movimiento.tipo == TipoMovimiento.BAJA)
    ).all()
    assert [baja.cantidad for baja in bajas] == [3, 7]


@pytest.mark.parametrize("cantidad", [0, -1, 11])
def test_baja_de_consumible_rechaza_cantidades_invalidas(base, cantidad):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=10)
    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_baja(articulo, base["usuario"], cantidad=cantidad, motivo="x")
    assert _recargar_articulo(articulo).cantidad == 10


# ---------------------------------------------------------------------------
# Integridad, historial y concurrencia lógica
# ---------------------------------------------------------------------------
def test_historial_es_inmutable_por_orm_y_por_sql(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=1)
    movimiento = sm.registrar_entrada(articulo, base["usuario"], 1)

    movimiento.observaciones = "intento de edición"
    with pytest.raises(HistorialInmutableError):
        db.session.commit()
    db.session.rollback()

    movimiento = db.session.get(Movimiento, movimiento.id)
    db.session.delete(movimiento)
    with pytest.raises(HistorialInmutableError):
        db.session.commit()
    db.session.rollback()

    with pytest.raises(IntegrityError):
        db.session.execute(
            db.text("UPDATE movimientos SET observaciones = 'sql directo'")
        )
        db.session.commit()
    db.session.rollback()

    with pytest.raises(IntegrityError):
        db.session.execute(db.text("DELETE FROM movimientos"))
        db.session.commit()
    db.session.rollback()

    assert db.session.get(Movimiento, movimiento.id).observaciones is None


def test_movimiento_corresponde_al_articulo_operado(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=2)
    sm.registrar_entrada(articulo, base["usuario"], 1)
    articulo_2 = _articulo(
        base, codigo="EQ-2", tipo=TipoArticulo.CONSUMIBLE, cantidad=2
    )
    sm.registrar_salida(articulo_2, base["usuario"], 1)

    for movimiento in _movimientos_de(articulo):
        assert movimiento.articulo_id == articulo.id
    assert all(
        movimiento.articulo_id == articulo_2.id
        for movimiento in _movimientos_de(articulo_2)
    )


def test_guarda_condicional_impide_usar_estado_desactualizado(base):
    """Simula una lectura vieja: el UPDATE condicional no debe pisar el estado real."""
    articulo = _articulo(base)
    db.session.execute(
        update(Articulo)
        .where(Articulo.id == articulo.id)
        .values(estado=EstadoArticulo.PRESTADO)
        .execution_options(synchronize_session=False)
    )
    db.session.flush()

    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_prestamo(
            articulo,
            base["usuario"],
            "Juan",
            fecha_esperada_devolucion=_hoy() + timedelta(days=1),
        )
    assert db.session.scalar(db.select(db.func.count(Movimiento.id))) == 0


def test_guarda_condicional_de_cantidad_no_sobrepasa_stock(base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=5)
    db.session.execute(
        update(Articulo)
        .where(Articulo.id == articulo.id)
        .values(cantidad=1)
        .execution_options(synchronize_session=False)
    )
    db.session.flush()

    with pytest.raises(sm.ErrorMovimiento):
        sm.registrar_salida(articulo, base["usuario"], 5)


# ---------------------------------------------------------------------------
# Permisos (servidor)
# ---------------------------------------------------------------------------
OPERACIONES = (
    ("/movimientos/entrada", {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO}),
    ("/movimientos/salida", {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO}),
    ("/movimientos/prestamo", {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO}),
    ("/movimientos/devolucion", {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO}),
    ("/movimientos/traslado", {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO}),
    (
        "/movimientos/reparacion",
        {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO, RolCodigo.TECNICO},
    ),
    (
        "/movimientos/retorno-reparacion",
        {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO, RolCodigo.TECNICO},
    ),
    ("/movimientos/baja", {RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO}),
)


def test_permisos_de_cada_operacion_por_rol(app, base):
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=1)
    movimiento = sm.registrar_entrada(articulo, base["usuario"], 1)

    for rol in RolCodigo.TODOS:
        crear_usuario_prueba(f"rol_{rol}", rol)
        # Un cliente nuevo por rol: el login no se reevalúa si ya hay sesión.
        cliente = app.test_client()
        iniciar_sesion(cliente, f"rol_{rol}")

        # Consulta abierta a todos los roles autenticados.
        assert cliente.get("/movimientos/").status_code == 200
        assert cliente.get(f"/movimientos/{movimiento.id}").status_code == 200
        assert cliente.get("/movimientos/prestamos").status_code == 200

        for url, permitidos in OPERACIONES:
            permitido = rol in permitidos
            assert cliente.get(url).status_code == (200 if permitido else 403)
            # POST vacío: el rol autorizado recibe el formulario con errores (200);
            # el no autorizado es bloqueado antes de validar (403).
            assert cliente.post(url, data={}).status_code == (200 if permitido else 403)


def test_movimientos_requieren_sesion(client):
    assert client.get("/movimientos/").status_code == 302
    assert client.get("/movimientos/entrada").status_code == 302
    assert client.get("/movimientos/prestamos").status_code == 302


# ---------------------------------------------------------------------------
# Rutas, formularios, filtros y consultas de préstamos
# ---------------------------------------------------------------------------
def test_flujo_http_de_prestamo_y_devolucion(client, base):
    crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    articulo = _articulo(base, codigo="HTTP-EQ")

    respuesta = client.post(
        "/movimientos/prestamo",
        data={
            "articulo_id": articulo.id,
            "responsable": "María",
            "fecha": _hoy().isoformat(),
            "fecha_esperada_devolucion": (_hoy() + timedelta(days=2)).isoformat(),
            "observaciones": "Préstamo de prueba",
        },
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "Préstamo registrado correctamente" in texto(respuesta)
    assert _recargar_articulo(articulo).estado == EstadoArticulo.PRESTADO

    db.session.expire_all()
    prestamo = db.session.scalar(
        db.select(Movimiento).where(Movimiento.tipo == TipoMovimiento.PRESTAMO)
    )
    respuesta = client.post(
        "/movimientos/devolucion",
        data={
            "prestamo_id": prestamo.id,
            "fecha": _hoy().isoformat(),
            "responsable": "María",
            "observaciones": "Devuelto",
        },
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "Devolución registrada correctamente" in texto(respuesta)
    assert _recargar_articulo(articulo).estado == EstadoArticulo.DISPONIBLE


def test_flujo_http_de_traslado_parcial(client, base):
    crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    articulo = _articulo(base, tipo=TipoArticulo.CONSUMIBLE, cantidad=8)

    respuesta = client.post(
        "/movimientos/traslado",
        data={
            "articulo_id": articulo.id,
            "ubicacion_origen_id": base["u1"].id,
            "ubicacion_destino_id": base["u2"].id,
            "cantidad": 3,
            "fecha": _hoy().isoformat(),
            "observaciones": "",
        },
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "Traslado registrado correctamente" in texto(respuesta)
    db.session.expire_all()
    articulo = db.session.get(Articulo, articulo.id)
    assert articulo.cantidad == 5
    lote = db.session.scalar(
        db.select(Articulo).where(Articulo.ubicacion_id == base["u2"].id)
    )
    assert lote is not None and lote.cantidad == 3


def test_listado_filtra_por_articulo_tipo_usuario_y_fechas(client, base):
    usuario_2 = crear_usuario_prueba("otro", RolCodigo.ENCARGADO)
    articulo_1 = _articulo(
        base, codigo="FILTRO-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=1
    )
    articulo_2 = _articulo(
        base, codigo="FILTRO-2", tipo=TipoArticulo.CONSUMIBLE, cantidad=1
    )
    sm.registrar_entrada(
        articulo_1, base["usuario"], 1, fecha=date(2026, 1, 10)
    )
    sm.registrar_entrada(
        articulo_2, usuario_2, 1, fecha=date(2026, 2, 10)
    )

    crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")

    cuerpo = texto(client.get(f"/movimientos/?articulo_id={articulo_1.id}"))
    assert "FILTRO-1" in cuerpo and "FILTRO-2" not in cuerpo

    cuerpo = texto(
        client.get(
            f"/movimientos/?usuario={usuario_2.id}&tipo=entrada"
            "&desde=2026-02-01&hasta=2026-02-28"
        )
    )
    assert "FILTRO-2" in cuerpo and "FILTRO-1" not in cuerpo

    cuerpo = texto(client.get("/movimientos/?tipo=prestamo"))
    assert "No se encontraron movimientos" in cuerpo


def test_consulta_de_prestamos_pendientes_vencidos_y_devueltos(client, base):
    crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")

    vencido = _articulo(base, codigo="PRE-VENCIDO")
    pendiente = _articulo(base, codigo="PRE-PENDIENTE")
    devuelto = _articulo(base, codigo="PRE-DEVUELTO")

    sm.registrar_prestamo(
        vencido,
        base["usuario"],
        "Uno",
        fecha=_hoy() - timedelta(days=10),
        fecha_esperada_devolucion=_hoy() - timedelta(days=5),
    )
    sm.registrar_prestamo(
        pendiente,
        base["usuario"],
        "Dos",
        fecha=_hoy(),
        fecha_esperada_devolucion=_hoy() + timedelta(days=5),
    )
    prestamo_devuelto = sm.registrar_prestamo(
        devuelto,
        base["usuario"],
        "Tres",
        fecha=_hoy(),
        fecha_esperada_devolucion=_hoy() + timedelta(days=5),
    )
    sm.registrar_devolucion(prestamo_devuelto, base["usuario"], fecha=_hoy())

    cuerpo_vencidos = texto(client.get("/movimientos/prestamos?estado=vencidos"))
    assert "PRE-VENCIDO" in cuerpo_vencidos
    assert "PRE-PENDIENTE" not in cuerpo_vencidos
    assert "PRE-DEVUELTO" not in cuerpo_vencidos

    cuerpo_pendientes = texto(client.get("/movimientos/prestamos?estado=pendientes"))
    assert "PRE-VENCIDO" in cuerpo_pendientes
    assert "PRE-PENDIENTE" in cuerpo_pendientes
    assert "PRE-DEVUELTO" not in cuerpo_pendientes

    cuerpo_devueltos = texto(client.get("/movimientos/prestamos?estado=devueltos"))
    assert "PRE-DEVUELTO" in cuerpo_devueltos
    assert "PRE-PENDIENTE" not in cuerpo_devueltos


def test_detalle_de_articulo_enlaza_al_historial(client, base):
    crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    articulo = _articulo(base, codigo="EQ-1", tipo=TipoArticulo.CONSUMIBLE, cantidad=1)
    sm.registrar_entrada(articulo, base["usuario"], 1)

    cuerpo = texto(client.get(f"/articulos/{articulo.id}"))
    assert "Historial" in cuerpo
    assert f"articulo_id={articulo.id}" in cuerpo

    cuerpo = texto(client.get(f"/movimientos/?articulo_id={articulo.id}"))
    assert "EQ-1" in cuerpo


# ---------------------------------------------------------------------------
# Migración
# ---------------------------------------------------------------------------
def test_migracion_preserva_datos_y_admite_el_nuevo_tipo(tmp_path):
    ruta = tmp_path / "inventario_viejo.db"
    conn = sqlite3.connect(ruta)
    conn.executescript(
        """
        CREATE TABLE categorias (id INTEGER PRIMARY KEY, nombre TEXT);
        CREATE TABLE ubicaciones (id INTEGER PRIMARY KEY, nombre TEXT);
        CREATE TABLE roles (id INTEGER PRIMARY KEY, codigo TEXT);
        CREATE TABLE usuarios (id INTEGER PRIMARY KEY, nombre TEXT);
        CREATE TABLE articulos (
            id INTEGER PRIMARY KEY,
            codigo_inventario TEXT NOT NULL UNIQUE,
            nombre TEXT NOT NULL,
            categoria_id INTEGER NOT NULL,
            ubicacion_id INTEGER NOT NULL,
            estado TEXT NOT NULL DEFAULT 'disponible',
            cantidad INTEGER NOT NULL DEFAULT 1,
            stock_minimo INTEGER NOT NULL DEFAULT 0,
            fecha_alta TEXT,
            fecha_actualizacion TEXT
        );
        CREATE TABLE movimientos (
            id INTEGER PRIMARY KEY,
            articulo_id INTEGER NOT NULL,
            usuario_id INTEGER NOT NULL,
            tipo TEXT NOT NULL,
            cantidad INTEGER NOT NULL DEFAULT 1,
            fecha TEXT NOT NULL,
            ubicacion_origen_id INTEGER,
            ubicacion_destino_id INTEGER,
            estado_anterior TEXT,
            estado_nuevo TEXT,
            responsable TEXT,
            observaciones TEXT,
            CONSTRAINT ck_tipo CHECK (tipo IN
                ('entrada','salida','prestamo','devolucion','traslado','reparacion','baja'))
        );
        INSERT INTO categorias VALUES (1, 'Equipos');
        INSERT INTO ubicaciones VALUES (1, 'Lab');
        INSERT INTO roles VALUES (1, 'encargado');
        INSERT INTO usuarios VALUES (1, 'Ana');
        INSERT INTO articulos
            (id, codigo_inventario, nombre, categoria_id, ubicacion_id, cantidad)
            VALUES (1, 'LOTE-VIEJO', 'Lote viejo', 1, 1, 5);
        INSERT INTO movimientos
            (id, articulo_id, usuario_id, tipo, cantidad, fecha)
            VALUES (1, 1, 1, 'entrada', 5, '2026-01-01');
        """
    )
    conn.commit()
    conn.close()

    resumen = migrar_esquema(ruta, hacer_respaldo=False)
    assert resumen["movimientos_reconstruidos"] is True

    conn = sqlite3.connect(ruta)
    assert conn.execute("SELECT COUNT(*) FROM movimientos").fetchone()[0] == 1
    assert conn.execute(
        "SELECT tipo_articulo FROM articulos WHERE id=1"
    ).fetchone()[0] == "consumible"
    columnas = {fila[1] for fila in conn.execute("PRAGMA table_info(movimientos)")}
    assert {"movimiento_origen_id", "fecha_esperada_devolucion"} <= columnas

    conn.execute(
        "INSERT INTO movimientos "
        "(id, articulo_id, usuario_id, tipo, cantidad, fecha) "
        "VALUES (2, 1, 1, 'reparacion', 1, '2026-01-02')"
    )
    conn.execute(
        "INSERT INTO movimientos "
        "(id, articulo_id, usuario_id, tipo, cantidad, fecha, movimiento_origen_id) "
        "VALUES (3, 1, 1, 'retorno_reparacion', 1, '2026-01-03', 2)"
    )
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM movimientos").fetchone()[0] == 3
    conn.close()
