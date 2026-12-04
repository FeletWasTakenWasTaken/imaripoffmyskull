Proyecto Escolar

---

# Inventario del Laboratorio Informático

Sistema web de gestión de existencias. Stack: Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, SQLite, Jinja2, HTML/CSS y Bootstrap 5.

> Este repositorio contiene la base de arquitectura y los módulos implementados (autenticación, catálogos, artículos, movimientos de inventario, panel de control e informes). Cada módulo respeta `CONTRATO_INTEGRACION.md`.

## Estructura

```
inventario_lab/
├── app.py                  # create_app() — Application Factory
├── config.py               # Config por entorno (desarrollo / pruebas / produccion)
├── extensions.py           # db, login_manager, csrf (instancias ÚNICAS)
├── comandos.py             # CLI: init-db, migrate-db, reset-db, seed-demo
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
│   ├── main.py  auth.py  usuarios.py  catalogos.py  articulos.py  movimientos.py  informes.py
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

## Instalación desde cero (base nueva)

Requisitos: Python 3.10 o superior.

```bash
# 1. Entorno virtual
python -m venv venv
# Windows PowerShell
.\venv\Scripts\Activate.ps1
# Linux / macOS
source venv/bin/activate

# 2. Dependencias
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Configuración local (opcional en desarrollo; no se versiona)
# Windows: Copy-Item .env.example .env
# Linux / macOS: cp .env.example .env
# En desarrollo se puede dejar el valor de ejemplo. En producción NO: ver "Entornos".

# 4. Base nueva: crear tablas y sembrar los 4 roles (se puede repetir sin riesgo)
flask --app app init-db
# Si el comando `flask` no está en el PATH: python -m flask --app app init-db

# 5. Crear el primer administrador (pide nombre, correo, usuario y contraseña oculta)
flask --app app auth crear-admin
# También sirve para recuperar el acceso si se pierde la cuenta administradora.

# 6. Levantar el servidor
flask --app app run --debug       # http://127.0.0.1:5000  (alternativa: python app.py)
```

Iniciar sesión: abrir `http://127.0.0.1:5000/auth/login` con el usuario o correo y la
contraseña creados en el paso 5. La portada (`/`) exige sesión.

Comprobación rápida: `http://127.0.0.1:5000/salud` responde `{"estado": "ok"}`.

### Base existente que necesita migración

Si la base ya tiene datos y fue creada antes de CA-008/CA-015, **no usar `reset-db`**
(borra los datos). Actualizar el esquema sin perder información:

```bash
# Hace una copia en instance/backups/ y es idempotente
flask --app app migrate-db

# Sólo si aún no existe una cuenta administradora (o se perdió el acceso)
flask --app app auth crear-admin

flask --app app run --debug
```

`init-db` es para instalaciones nuevas; en una base existente puede ejecutarse para
sembrar roles faltantes, pero la actualización de columnas/índices/triggers corresponde
a `migrate-db`.

### Ejecutar las pruebas

```bash
python -m pytest -q
```

Las pruebas usan SQLite en memoria y no tocan la base de desarrollo ni la de producción.
Resultado de referencia de esta entrega: **283 passed**.

### Módulos disponibles
- Panel de control (`/`): indicadores reales de registros, unidades, stock bajo, estados y préstamos, más los
  últimos movimientos y accesos directos. Requiere sesión.
- Autenticación y usuarios (`/auth/login`, `/usuarios/`).
- Catálogos (`/catalogos/`).
- Artículos (`/articulos/`).
- Movimientos de inventario (`/movimientos/`): entrada, salida, préstamo, devolución, traslado, reparación,
  retorno de reparación y baja definitiva; historial inmutable con filtros y consulta de préstamos pendientes/vencidos.
  Ver `INTEGRACION_MOVIMIENTOS.md`.
- Informes (`/informes/`): inventario actual, stock bajo y movimientos, con filtros y exportación CSV compatible
  con Excel. Son consultas de solo lectura disponibles para los cuatro roles autenticados.

### Datos de demostración (solo desarrollo)
Con una base inicializada y al menos un administrador activo, se pueden cargar datos representativos sin borrar
ni sobrescribir lo existente:

```bash
flask --app app seed-demo
```

El comando es idempotente (usa códigos `DEMO-`), **no crea usuarios ni contraseñas** y se niega a ejecutarse si el
entorno no es `desarrollo`. Si no hay administrador, indica cómo crearlo con `flask --app app auth crear-admin`.
Los movimientos se registran con los servicios reales del inventario, por lo que se respetan las reglas y el historial.

### Reiniciar la base (solo desarrollo/pruebas)
El comando comprueba el entorno antes de borrar y **se niega a ejecutarse en `produccion`**.
```bash
flask --app app reset-db
```

### Entornos
`APP_ENTORNO` = `desarrollo` (por defecto) · `pruebas` · `produccion`.

En `produccion` la aplicación **no arranca** si `SECRET_KEY` está vacía, es la clave de
desarrollo/pruebas, es el placeholder de `.env.example` o tiene menos de 32 caracteres.
Genere una clave aleatoria y larga, por ejemplo:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Nota sobre cambios de esquema
No se usa Flask-Migrate. Para instalaciones nuevas, `db.create_all()` (vía `init-db`) crea el esquema actual.
Para una base existente **no se debe usar `reset-db`** (borra datos): ejecutar
```bash
flask --app app migrate-db
```
El comando hace una copia en `instance/backups/`, agrega las columnas que falten, completa datos históricos, crea
índices y triggers, reconstruye la tabla `movimientos` sólo si su CHECK no admite `retorno_reparacion` (verificando
el conteo de filas antes de confirmar) y es idempotente. Detalle en `INTEGRACION_MOVIMIENTOS.md`.
