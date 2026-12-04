"""Comandos CLI de infraestructura (no son funcionalidades de negocio).

    flask --app app init-db     Crea tablas y siembra los 4 roles (idempotente)
    flask --app app migrate-db  Actualiza una base existente sin borrar datos
    flask --app app reset-db    BORRA todo y vuelve a crear (solo desarrollo/pruebas;
                                bloqueado en producción)
    flask --app app seed-demo   Crea datos de demostración (solo desarrollo)
"""
from datetime import date, timedelta

import click
from flask import current_app

from extensions import db
from models import (
    ROLES_INICIALES,
    Articulo,
    Categoria,
    Rol,
    RolCodigo,
    TipoArticulo,
    Ubicacion,
    Usuario,
)
from services import articulos as servicio_articulos
from services import catalogos as servicio_catalogos
from services import movimientos as servicio_movimientos


ENTORNOS_PERMITIDOS_RESET = ("desarrollo", "pruebas")

CATEGORIAS_DEMO = (
    ("DEMO Equipos", "Equipos de laboratorio para la demostración."),
    ("DEMO Insumos", "Consumibles de laboratorio para la demostración."),
)
UBICACIONES_DEMO = (
    ("DEMO Laboratorio", "Laboratorio principal (demostración)."),
    ("DEMO Depósito", "Depósito de insumos (demostración)."),
)


def sembrar_roles():
    """Crea los roles oficiales que falten. Devuelve cuántos creó."""
    creados = 0
    for codigo, nombre, descripcion in ROLES_INICIALES:
        existe = db.session.scalar(db.select(Rol).filter_by(codigo=codigo))
        if existe is None:
            db.session.add(Rol(codigo=codigo, nombre=nombre, descripcion=descripcion))
            creados += 1
    db.session.commit()
    return creados


# ---------------------------------------------------------------------------
# Datos de demostración (solo desarrollo)
# ---------------------------------------------------------------------------
def _categoria_demo(nombre, descripcion):
    existente = db.session.scalar(
        db.select(Categoria).filter_by(nombre=nombre)
    )
    if existente is not None:
        return existente, False
    return servicio_catalogos.crear_categoria(nombre, descripcion), True


def _ubicacion_demo(nombre, descripcion):
    existente = db.session.scalar(
        db.select(Ubicacion).filter_by(nombre=nombre)
    )
    if existente is not None:
        return existente, False
    return servicio_catalogos.crear_ubicacion(nombre, descripcion), True


def _articulo_demo(
    *,
    codigo,
    nombre,
    categoria,
    ubicacion,
    tipo,
    cantidad,
    stock_minimo,
    usuario,
):
    existente = db.session.scalar(
        db.select(Articulo).filter_by(codigo_inventario=codigo)
    )
    if existente is not None:
        return existente, False
    articulo = servicio_articulos.crear_articulo(
        codigo_inventario=codigo,
        nombre=nombre,
        categoria_id=categoria.id,
        ubicacion_id=ubicacion.id,
        tipo_articulo=tipo,
        cantidad=cantidad,
        stock_minimo=stock_minimo,
        observaciones="Dato de demostración creado por seed-demo.",
        usuario=usuario,
    )
    return articulo, True


def sembrar_datos_demo(admin):
    """Crea catálogos, artículos y movimientos DEMO sin duplicar datos.

    Devuelve un resumen con lo creado y lo que ya existía. No crea usuarios ni
    escribe movimientos directamente: usa los servicios reales.
    """
    creadas = 0
    categorias = {}
    for nombre, descripcion in CATEGORIAS_DEMO:
        categoria, creada = _categoria_demo(nombre, descripcion)
        categorias[nombre] = categoria
        creadas += int(creada)

    ubicaciones = {}
    for nombre, descripcion in UBICACIONES_DEMO:
        ubicacion, creada = _ubicacion_demo(nombre, descripcion)
        ubicaciones[nombre] = ubicacion
        creadas += int(creada)

    equipos = categorias["DEMO Equipos"]
    insumos = categorias["DEMO Insumos"]
    laboratorio = ubicaciones["DEMO Laboratorio"]
    deposito = ubicaciones["DEMO Depósito"]
    hoy = date.today()

    articulos_creados = 0

    def crear(**datos):
        nonlocal articulos_creados
        articulo, creado = _articulo_demo(usuario=admin, **datos)
        articulos_creados += int(creado)
        return articulo, creado

    # Equipos: uno disponible, uno prestado, uno en reparación, uno retirado.
    crear(
        codigo="DEMO-EQ-001",
        nombre="Notebook Lenovo ThinkPad (demo)",
        categoria=equipos,
        ubicacion=laboratorio,
        tipo=TipoArticulo.EQUIPO,
        cantidad=1,
        stock_minimo=0,
    )
    proyector, nuevo = crear(
        codigo="DEMO-EQ-002",
        nombre="Proyector Epson (demo)",
        categoria=equipos,
        ubicacion=laboratorio,
        tipo=TipoArticulo.EQUIPO,
        cantidad=1,
        stock_minimo=0,
    )
    if nuevo:
        servicio_movimientos.registrar_prestamo(
            proyector,
            admin,
            "Docente de demostración",
            fecha=hoy,
            fecha_esperada_devolucion=hoy + timedelta(days=7),
            observaciones="Préstamo pendiente de demostración.",
        )

    osciloscopio, nuevo = crear(
        codigo="DEMO-EQ-003",
        nombre="Osciloscopio digital (demo)",
        categoria=equipos,
        ubicacion=laboratorio,
        tipo=TipoArticulo.EQUIPO,
        cantidad=1,
        stock_minimo=0,
    )
    if nuevo:
        servicio_movimientos.registrar_reparacion(
            osciloscopio,
            admin,
            fecha=hoy,
            observaciones="En reparación para la demostración.",
        )

    multimetro, nuevo = crear(
        codigo="DEMO-EQ-004",
        nombre="Multímetro digital (demo)",
        categoria=equipos,
        ubicacion=laboratorio,
        tipo=TipoArticulo.EQUIPO,
        cantidad=1,
        stock_minimo=0,
    )
    if nuevo:
        servicio_movimientos.registrar_salida(
            multimetro,
            admin,
            cantidad=1,
            fecha=hoy,
            observaciones="Equipo retirado del servicio (demostración).",
        )

    camara, nuevo = crear(
        codigo="DEMO-EQ-005",
        nombre="Cámara de laboratorio (demo)",
        categoria=equipos,
        ubicacion=deposito,
        tipo=TipoArticulo.EQUIPO,
        cantidad=1,
        stock_minimo=0,
    )
    if nuevo:
        servicio_movimientos.registrar_prestamo(
            camara,
            admin,
            "Docente de demostración",
            fecha=hoy - timedelta(days=30),
            fecha_esperada_devolucion=hoy - timedelta(days=10),
            observaciones="Préstamo vencido de demostración.",
        )

    # Consumibles: stock normal, stock bajo y un lote dado de baja.
    cable, nuevo = crear(
        codigo="DEMO-CONS-001",
        nombre="Cable HDMI (demo)",
        categoria=insumos,
        ubicacion=deposito,
        tipo=TipoArticulo.CONSUMIBLE,
        cantidad=20,
        stock_minimo=5,
    )
    if nuevo:
        servicio_movimientos.registrar_salida(
            cable,
            admin,
            cantidad=3,
            fecha=hoy,
            observaciones="Consumo de demostración.",
        )

    crear(
        codigo="DEMO-CONS-002",
        nombre="Guantes de nitrilo (demo)",
        categoria=insumos,
        ubicacion=deposito,
        tipo=TipoArticulo.CONSUMIBLE,
        cantidad=10,
        stock_minimo=10,
    )

    reactivo, nuevo = crear(
        codigo="DEMO-CONS-003",
        nombre="Reactivo de limpieza (demo)",
        categoria=insumos,
        ubicacion=laboratorio,
        tipo=TipoArticulo.CONSUMIBLE,
        cantidad=5,
        stock_minimo=3,
    )
    if nuevo:
        servicio_movimientos.registrar_salida(
            reactivo,
            admin,
            cantidad=3,
            fecha=hoy,
            observaciones="Consumo que deja stock bajo (demostración).",
        )

    toner, nuevo = crear(
        codigo="DEMO-CONS-004",
        nombre="Tóner para impresora (demo)",
        categoria=insumos,
        ubicacion=deposito,
        tipo=TipoArticulo.CONSUMIBLE,
        cantidad=2,
        stock_minimo=5,
    )
    if nuevo:
        servicio_movimientos.registrar_baja(
            toner,
            admin,
            cantidad=2,
            fecha=hoy,
            motivo="Baja de demostración; no debe aparecer como stock bajo.",
        )

    crear(
        codigo="DEMO-CONS-005",
        nombre="Papel A4 (demo)",
        categoria=insumos,
        ubicacion=deposito,
        tipo=TipoArticulo.CONSUMIBLE,
        cantidad=40,
        stock_minimo=10,
    )

    return {
        "catalogos_creados": creadas,
        "articulos_creados": articulos_creados,
    }


def _administrador_activo():
    rol = db.session.scalar(
        db.select(Rol).filter_by(codigo=RolCodigo.ADMINISTRADOR)
    )
    if rol is None:
        return None
    return db.session.scalar(
        db.select(Usuario)
        .where(Usuario.rol_id == rol.id, Usuario.activo.is_(True))
        .order_by(Usuario.id)
    )


def registrar_comandos(app):
    @app.cli.command("init-db")
    def init_db():
        """Crea las tablas y siembra los roles."""
        db.create_all()
        creados = sembrar_roles()
        click.echo(f"Base de datos lista. Roles creados: {creados}.")

    @app.cli.command("migrate-db")
    def migrate_db():
        """Actualiza el esquema existente preservando los datos (SQLite)."""
        from migraciones import ErrorMigracion, migrar_base

        try:
            resumen = migrar_base()
        except ErrorMigracion as error:
            raise click.ClickException(str(error)) from error
        click.echo(
            "Migración completada. "
            f"Respaldo: {resumen['respaldo'] or 'no generado'}. "
            f"tipo_articulo agregado: {resumen['tipo_articulo_agregado']}; "
            f"movimiento_origen agregado: {resumen['movimiento_origen_agregado']}; "
            f"fecha_esperada agregada: {resumen['fecha_esperada_agregada']}; "
            f"movimientos reconstruidos: {resumen['movimientos_reconstruidos']}."
        )

    @app.cli.command("reset-db")
    def reset_db():
        """Borra y recrea la base (solo desarrollo/pruebas; bloqueado en producción)."""
        entorno = current_app.config.get("ENTORNO")
        # La comprobación va PRIMERO y falla cerrado: si el entorno no es uno permitido
        # (producción o desconocido) no se toca ninguna tabla.
        if entorno not in ENTORNOS_PERMITIDOS_RESET:
            raise click.ClickException(
                f"reset-db está bloqueado en el entorno {entorno!r}. "
                f"Solo se permite en: {', '.join(ENTORNOS_PERMITIDOS_RESET)}."
            )
        click.confirm("Esto borra TODOS los datos. ¿Continuar?", abort=True)
        db.drop_all()
        db.create_all()
        sembrar_roles()
        click.echo("Base de datos recreada.")

    @app.cli.command("seed-demo")
    def seed_demo():
        """Crea datos de demostración idempotentes (solo desarrollo)."""
        entorno = current_app.config.get("ENTORNO")
        if entorno != "desarrollo":
            raise click.ClickException(
                f"seed-demo está bloqueado en el entorno {entorno!r}. "
                "Solo se permite en desarrollo."
            )

        admin = _administrador_activo()
        if admin is None:
            raise click.ClickException(
                "No existe un administrador activo. Cree uno primero con: "
                "flask --app app auth crear-admin "
                "(si la base no tiene tablas, ejecute antes: flask --app app init-db)."
            )

        try:
            resumen = sembrar_datos_demo(admin)
        except servicio_catalogos.ErrorCatalogo as error:
            raise click.ClickException(str(error)) from error
        except servicio_articulos.ErrorArticulo as error:
            raise click.ClickException(str(error)) from error
        except servicio_movimientos.ErrorMovimiento as error:
            raise click.ClickException(str(error)) from error

        click.echo(
            "Datos de demostración listos. "
            f"Catálogos creados: {resumen['catalogos_creados']}; "
            f"artículos creados: {resumen['articulos_creados']}. "
            "Los registros existentes no se modificaron."
        )
