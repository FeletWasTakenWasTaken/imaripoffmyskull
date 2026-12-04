"""Migraciones seguras para SQLite (CA-008 a CA-015).

El proyecto no usa Flask-Migrate. Este módulo implementa una actualización
idempotente y conservadora para instalaciones existentes:

1. Copia de seguridad del archivo SQLite.
2. Agrega las columnas nuevas con ALTER TABLE.
3. Completa valores para datos existentes.
4. Reconstruye **sólo** ``movimientos`` si su CHECK antiguo no admite el nuevo
   tipo ``retorno_reparacion``. La reconstrucción copia todas las filas y
   verifica el conteo antes de confirmar (SQLite no permite modificar un CHECK
   con ALTER TABLE).
5. Crea índices y triggers de integridad/inmutabilidad.

No usa ``drop_all`` ni ``reset-db``. Si algo no se puede migrar de forma
segura, aborta sin confirmar y deja el respaldo disponible.
"""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from flask import current_app

from models import EstadoArticulo, TipoArticulo, TipoMovimiento


class ErrorMigracion(Exception):
    """La migración no se pudo aplicar sin poner en riesgo los datos."""


COLUMNAS_MOVIMIENTOS = (
    "id",
    "articulo_id",
    "usuario_id",
    "tipo",
    "cantidad",
    "fecha",
    "ubicacion_origen_id",
    "ubicacion_destino_id",
    "estado_anterior",
    "estado_nuevo",
    "responsable",
    "observaciones",
    "movimiento_origen_id",
    "fecha_esperada_devolucion",
)


def ruta_sqlite_desde_uri(uri):
    if not uri or not uri.startswith("sqlite:///"):
        raise ErrorMigracion(
            "La migración automática sólo está implementada para SQLite con archivo."
        )
    ruta = uri[len("sqlite:///"):]
    if ruta == ":memory:":
        raise ErrorMigracion(
            "La base en memoria no se migra: se crea directamente con el esquema actual."
        )
    camino = Path(ruta)
    if not camino.is_absolute():
        camino = Path(current_app.instance_path) / camino
    return camino


def _tabla_existe(conn, tabla):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,)
    ).fetchone() is not None


def _columnas(conn, tabla):
    return {fila[1] for fila in conn.execute(f"PRAGMA table_info({tabla})")}


def _agregar_columna_si_falta(conn, tabla, columna, definicion):
    if columna in _columnas(conn, tabla):
        return False
    conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion}")
    return True


def _crear_respaldo(ruta):
    carpeta = ruta.parent / "backups"
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    destino = carpeta / f"{ruta.stem}-{marca}{ruta.suffix}"
    shutil.copy2(ruta, destino)
    return destino


def _sql_movimientos_nuevo():
    tipos = ", ".join(repr(valor) for valor in TipoMovimiento.VALORES)
    estados = ", ".join(repr(valor) for valor in EstadoArticulo.VALORES)
    return f"""
    CREATE TABLE movimientos_nuevo (
        id INTEGER NOT NULL,
        articulo_id INTEGER NOT NULL,
        usuario_id INTEGER NOT NULL,
        tipo VARCHAR(20) NOT NULL,
        cantidad INTEGER DEFAULT '1' NOT NULL,
        fecha DATETIME NOT NULL,
        ubicacion_origen_id INTEGER,
        ubicacion_destino_id INTEGER,
        estado_anterior VARCHAR(20),
        estado_nuevo VARCHAR(20),
        responsable VARCHAR(100),
        observaciones TEXT,
        movimiento_origen_id INTEGER,
        fecha_esperada_devolucion DATETIME,
        CONSTRAINT pk_movimientos PRIMARY KEY (id),
        CONSTRAINT ck_movimientos_tipo_valido CHECK (tipo IN ({tipos})),
        CONSTRAINT ck_movimientos_cantidad_positiva CHECK (cantidad > 0),
        CONSTRAINT ck_movimientos_estado_anterior_valido
            CHECK (estado_anterior IS NULL OR estado_anterior IN ({estados})),
        CONSTRAINT ck_movimientos_estado_nuevo_valido
            CHECK (estado_nuevo IS NULL OR estado_nuevo IN ({estados})),
        CONSTRAINT ck_movimientos_origen_distinto_destino
            CHECK (ubicacion_origen_id IS NULL OR ubicacion_destino_id IS NULL
                   OR ubicacion_origen_id <> ubicacion_destino_id),
        CONSTRAINT ck_movimientos_origen_no_es_el_mismo
            CHECK (movimiento_origen_id IS NULL OR movimiento_origen_id <> id),
        CONSTRAINT ck_movimientos_origen_requerido_segun_tipo CHECK (
            (tipo IN ('devolucion', 'retorno_reparacion')
             AND movimiento_origen_id IS NOT NULL)
            OR (tipo NOT IN ('devolucion', 'retorno_reparacion')
                AND movimiento_origen_id IS NULL)
        ),
        CONSTRAINT ck_movimientos_prestamo_fecha_esperada_requerida
            CHECK (tipo <> 'prestamo' OR fecha_esperada_devolucion IS NOT NULL),
        CONSTRAINT ck_movimientos_fecha_esperada_solo_prestamo
            CHECK (fecha_esperada_devolucion IS NULL OR tipo = 'prestamo'),
        CONSTRAINT fk_movimientos_articulo_id_articulos
            FOREIGN KEY(articulo_id) REFERENCES articulos (id) ON DELETE RESTRICT,
        CONSTRAINT fk_movimientos_usuario_id_usuarios
            FOREIGN KEY(usuario_id) REFERENCES usuarios (id) ON DELETE RESTRICT,
        CONSTRAINT fk_movimientos_ubicacion_origen_id_ubicaciones
            FOREIGN KEY(ubicacion_origen_id) REFERENCES ubicaciones (id) ON DELETE RESTRICT,
        CONSTRAINT fk_movimientos_ubicacion_destino_id_ubicaciones
            FOREIGN KEY(ubicacion_destino_id) REFERENCES ubicaciones (id) ON DELETE RESTRICT,
        CONSTRAINT fk_movimientos_movimiento_origen_id_movimientos
            FOREIGN KEY(movimiento_origen_id) REFERENCES movimientos (id) ON DELETE RESTRICT
    )
    """


def _reconstruir_movimientos(conn):
    """Copia filas a una tabla nueva y reemplaza la vieja (sin perder datos)."""
    antes = conn.execute("SELECT COUNT(*) FROM movimientos").fetchone()[0]
    conn.execute(_sql_movimientos_nuevo())
    columnas = ", ".join(COLUMNAS_MOVIMIENTOS)
    conn.execute(
        f"INSERT INTO movimientos_nuevo ({columnas}) "
        f"SELECT {columnas} FROM movimientos"
    )
    despues = conn.execute("SELECT COUNT(*) FROM movimientos_nuevo").fetchone()[0]
    if antes != despues:
        raise ErrorMigracion(
            f"La copia de movimientos no coincide: {antes} filas antes, {despues} después."
        )
    conn.execute("DROP TABLE movimientos")
    conn.execute("ALTER TABLE movimientos_nuevo RENAME TO movimientos")
    return antes


def _vincular_devoluciones_historicas(conn):
    """Intenta vincular devoluciones antiguas con su préstamo más reciente."""
    filas = conn.execute(
        "SELECT id, articulo_id, fecha FROM movimientos "
        "WHERE tipo IN ('devolucion', 'retorno_reparacion') "
        "AND movimiento_origen_id IS NULL"
    ).fetchall()
    for movimiento_id, articulo_id, fecha in filas:
        tipo_origen = (
            TipoMovimiento.PRESTAMO
            if conn.execute(
                "SELECT tipo FROM movimientos WHERE id=?", (movimiento_id,)
            ).fetchone()[0] == TipoMovimiento.DEVOLUCION
            else TipoMovimiento.REPARACION
        )
        origen = conn.execute(
            """
            SELECT id FROM movimientos
            WHERE tipo = ?
              AND articulo_id = ?
              AND fecha <= ?
              AND id NOT IN (
                  SELECT movimiento_origen_id FROM movimientos
                  WHERE movimiento_origen_id IS NOT NULL
              )
            ORDER BY fecha DESC, id DESC
            LIMIT 1
            """,
            (tipo_origen, articulo_id, fecha),
        ).fetchone()
        if origen is None:
            raise ErrorMigracion(
                "No se pudo vincular un movimiento de cierre histórico "
                f"(id={movimiento_id}) con su movimiento de origen. "
                "Corrija la relación antes de migrar."
            )
        conn.execute(
            "UPDATE movimientos SET movimiento_origen_id=? WHERE id=?",
            (origen[0], movimiento_id),
        )


def _crear_indices(conn):
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_articulos_tipo_articulo "
        "ON articulos (tipo_articulo)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_movimientos_articulo_id "
        "ON movimientos (articulo_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_movimientos_usuario_id "
        "ON movimientos (usuario_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_movimientos_tipo ON movimientos (tipo)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_movimientos_fecha ON movimientos (fecha)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_movimientos_fecha_esperada_devolucion "
        "ON movimientos (fecha_esperada_devolucion)"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_movimientos_movimiento_origen_id "
        "ON movimientos (movimiento_origen_id) "
        "WHERE movimiento_origen_id IS NOT NULL"
    )


def _crear_triggers(conn):
    # Inmutabilidad del historial (CA-011)
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_movimientos_inmutable_update
        BEFORE UPDATE ON movimientos
        BEGIN
            SELECT RAISE(ABORT, 'El historial de movimientos es inmutable');
        END
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_movimientos_inmutable_delete
        BEFORE DELETE ON movimientos
        BEGIN
            SELECT RAISE(ABORT, 'El historial de movimientos es inmutable');
        END
        """
    )

    # Invariantes de CA-009 para instalaciones que no pueden recibir CHECK nuevos.
    for evento in ("INSERT", "UPDATE"):
        conn.execute(
            f"""
            CREATE TRIGGER IF NOT EXISTS trg_articulos_tipo_cantidad_{evento.lower()}
            BEFORE {evento} ON articulos
            WHEN NEW.tipo_articulo NOT IN ('equipo', 'consumible')
              OR (NEW.tipo_articulo = 'equipo' AND NEW.cantidad NOT IN (0, 1))
              OR (NEW.tipo_articulo = 'equipo' AND NEW.cantidad = 0
                  AND NEW.estado NOT IN ('fuera_de_servicio', 'dado_de_baja'))
              OR (NEW.tipo_articulo = 'consumible'
                  AND NEW.estado IN ('prestado', 'en_reparacion'))
            BEGIN
                SELECT RAISE(ABORT, 'Tipo o cantidad incompatible con el artículo');
            END
            """
        )

    # Refuerzo de las reglas de origen/fecha para bases actualizadas.
    for evento in ("INSERT", "UPDATE"):
        conn.execute(
            f"""
            CREATE TRIGGER IF NOT EXISTS trg_movimientos_origen_{evento.lower()}
            BEFORE {evento} ON movimientos
            WHEN (
                (NEW.tipo IN ('devolucion', 'retorno_reparacion')
                 AND NEW.movimiento_origen_id IS NULL)
                OR (NEW.tipo NOT IN ('devolucion', 'retorno_reparacion')
                    AND NEW.movimiento_origen_id IS NOT NULL)
                OR (NEW.movimiento_origen_id = NEW.id)
                OR (NEW.tipo <> 'prestamo' AND NEW.fecha_esperada_devolucion IS NOT NULL)
                OR (NEW.tipo = 'prestamo' AND NEW.fecha_esperada_devolucion IS NULL)
            )
            BEGIN
                SELECT RAISE(ABORT, 'Movimiento incompatible con su origen o fecha esperada');
            END
            """
        )


def migrar_esquema(ruta, hacer_respaldo=True):
    """Aplica la migración. Devuelve un resumen para la CLI."""
    ruta = Path(ruta)
    if not ruta.exists():
        raise ErrorMigracion(f"No existe el archivo de base de datos: {ruta}")

    respaldo = _crear_respaldo(ruta) if hacer_respaldo else None
    conn = sqlite3.connect(ruta)
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("BEGIN IMMEDIATE")

        if not _tabla_existe(conn, "articulos") or not _tabla_existe(conn, "movimientos"):
            raise ErrorMigracion(
                "Faltan tablas base. Ejecute 'flask --app app init-db' antes de migrar."
            )

        agregada_tipo = _agregar_columna_si_falta(
            conn, "articulos", "tipo_articulo",
            "VARCHAR(20) NOT NULL DEFAULT 'equipo'",
        )
        agregada_origen = _agregar_columna_si_falta(
            conn, "movimientos", "movimiento_origen_id",
            "INTEGER REFERENCES movimientos(id) ON DELETE RESTRICT",
        )
        agregada_esperada = _agregar_columna_si_falta(
            conn, "movimientos", "fecha_esperada_devolucion", "DATETIME",
        )

        if agregada_tipo:
            # Dato histórico sin tipo: un registro con cantidad != 1 es un lote.
            conn.execute(
                "UPDATE articulos SET tipo_articulo = "
                "CASE WHEN cantidad = 1 THEN 'equipo' ELSE 'consumible' END"
            )
        # Normaliza valores inválidos si una migración previa quedó a medias.
        conn.execute(
            "UPDATE articulos SET tipo_articulo='consumible' "
            "WHERE tipo_articulo NOT IN ('equipo', 'consumible')"
        )

        conn.execute(
            "UPDATE movimientos SET fecha_esperada_devolucion = "
            "datetime(fecha, '+7 days') "
            "WHERE tipo = 'prestamo' AND fecha_esperada_devolucion IS NULL"
        )
        _vincular_devoluciones_historicas(conn)

        sql_movimientos = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='movimientos'"
        ).fetchone()[0]
        reconstruida = False
        if "retorno_reparacion" not in (sql_movimientos or ""):
            _reconstruir_movimientos(conn)
            reconstruida = True

        _crear_indices(conn)
        _crear_triggers(conn)

        problemas = conn.execute("PRAGMA foreign_key_check").fetchall()
        if problemas:
            raise ErrorMigracion(
                f"La verificación de claves foráneas encontró {len(problemas)} problema(s)."
            )

        conn.commit()
        conn.execute("PRAGMA foreign_keys=ON")
        integridad = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integridad != "ok":
            raise ErrorMigracion(f"integrity_check devolvió: {integridad}")

        return {
            "ruta": str(ruta),
            "respaldo": str(respaldo) if respaldo else None,
            "tipo_articulo_agregado": agregada_tipo,
            "movimiento_origen_agregado": agregada_origen,
            "fecha_esperada_agregada": agregada_esperada,
            "movimientos_reconstruidos": reconstruida,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def migrar_base():
    """Wrapper para la CLI: usa la base configurada en la aplicación."""
    return migrar_esquema(ruta_sqlite_desde_uri(current_app.config["SQLALCHEMY_DATABASE_URI"]))
