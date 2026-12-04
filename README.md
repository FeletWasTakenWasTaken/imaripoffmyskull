# Inventario del Laboratorio Informático

Sistema web de gestión de existencias. Stack: Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, SQLite, Jinja2, HTML/CSS y Bootstrap 5.

> Este repositorio contiene la base de arquitectura y los módulos implementados (autenticación, catálogos, artículos y movimientos de inventario). Cada módulo respeta `CONTRATO_INTEGRACION.md`.

## Estructura

```
inventario_lab/
├── app.py                  # create_app() — Application Factory
├── config.py               # Config por entorno (desarrollo / pruebas / produccion)
├── extensions.py           # db, login_manager, csrf (instancias ÚNICAS)
├── comandos.py             # CLI: init-db, migrate-db, reset-db
├── migraciones.py          # actualización segura de bases SQLite existentes
├── requirements.txt
├── pytest.ini
├── .env.example
├── CONTRATO_INTEGRACION.md # reglas y contratos entre módulos
├── CAMBIOS_ARQUITECTURA.md # registro obligatorio de cambios
├── INTEGRACION_AUTENTICACION.md
├── INTEGRACION_MOVIMIENTOS.md
├── models/
│   ├── __init__.py         # exporta modelos y constantes
│   ├── constantes.py       # RolCodigo, EstadoArticulo, TipoArticulo, TipoMovimiento
│   ├── base.py             # ahora_utc()
│   ├── rol.py  usuario.py  categoria.py  ubicacion.py  articulo.py  movimiento.py
├── routes/
│   ├── __init__.py         # registrar_blueprints(app)
│   ├── main.py  auth.py  usuarios.py  catalogos.py  articulos.py  movimientos.py
├── forms/                  # Flask-WTF, un archivo por módulo
├── services/               # lógica de negocio, un archivo por módulo
├── utils/                  # utilidades transversales
├── templates/
│   ├── base.html           # layout Bootstrap con bloques
│   ├── errores/            # 403, 404, 500
│   └── <blueprint>/        # una carpeta por Blueprint
├── static/css  static/js
├── instance/               # base SQLite (no se versiona)
└── tests/                  # conftest.py + pruebas por módulo
```

## Ejecución

```bash
# 1. Entorno virtual
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

# 2. Dependencias
pip install -r requirements.txt

# 3. Configuración (opcional en desarrollo)
cp .env.example .env              # Windows: copy .env.example .env

# 4. Crear tablas y sembrar los 4 roles (se puede repetir sin riesgo)
flask --app app init-db

# 4b. Sólo si la base ya existía antes de CA-008/CA-015: actualizarla sin borrar datos
flask --app app migrate-db

# 5. Levantar el servidor
flask --app app run --debug       # http://127.0.0.1:5000  (alternativa: python app.py)
```

Comprobación rápida: `http://127.0.0.1:5000/salud` responde `{"estado": "ok"}`.

### Módulos disponibles
- Autenticación y usuarios (`/auth/login`, `/usuarios/`).
- Catálogos (`/catalogos/`).
- Artículos (`/articulos/`).
- Movimientos de inventario (`/movimientos/`): entrada, salida, préstamo, devolución, traslado, reparación,
  retorno de reparación y baja definitiva; historial inmutable con filtros y consulta de préstamos pendientes/vencidos.
  Ver `INTEGRACION_MOVIMIENTOS.md`.

### Pruebas
```bash
python -m pytest -q
```
Resultado de referencia de esta entrega: **214 passed** (161 previas + 53 del módulo de movimientos).

### Reiniciar la base (solo desarrollo/pruebas)
El comando comprueba el entorno antes de borrar y **se niega a ejecutarse en `produccion`**.
```bash
flask --app app reset-db
```

### Entornos
`APP_ENTORNO` = `desarrollo` (por defecto) · `pruebas` · `produccion` (exige `SECRET_KEY`).

## Nota sobre cambios de esquema
No se usa Flask-Migrate. Para instalaciones nuevas, `db.create_all()` (vía `init-db`) crea el esquema actual.
Para una base existente **no se debe usar `reset-db`** (borra datos): ejecutar
```bash
flask --app app migrate-db
```
El comando hace una copia en `instance/backups/`, agrega las columnas que falten, completa datos históricos, crea
índices y triggers, reconstruye la tabla `movimientos` sólo si su CHECK no admite `retorno_reparacion` (verificando
el conteo de filas antes de confirmar) y es idempotente. Detalle en `INTEGRACION_MOVIMIENTOS.md`.
