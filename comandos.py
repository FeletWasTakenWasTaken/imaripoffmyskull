"""Comandos CLI de infraestructura (no son funcionalidades de negocio).

    flask --app app init-db     Crea tablas y siembra los 4 roles (idempotente)
    flask --app app migrate-db  Actualiza una base existente sin borrar datos
    flask --app app reset-db    BORRA todo y vuelve a crear (solo desarrollo/pruebas;
                                bloqueado en producción)
"""
import click
from flask import current_app

from extensions import db
from models import ROLES_INICIALES, Rol


ENTORNOS_PERMITIDOS_RESET = ("desarrollo", "pruebas")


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
