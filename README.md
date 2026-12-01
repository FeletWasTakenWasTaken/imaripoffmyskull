# Inventario del Laboratorio Informático

Sistema web de gestión de existencias. Stack: Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, SQLite, Jinja2, HTML/CSS y Bootstrap 5.

> Este repositorio contiene **solo la base de arquitectura**. Las funcionalidades las implementa cada módulo respetando `CONTRATO_INTEGRACION.md`.

## Estructura

```
inventario_lab/
├── app.py                  # create_app() — Application Factory
├── config.py               # Config por entorno (desarrollo / pruebas / produccion)
├── extensions.py           # db, login_manager, csrf (instancias ÚNICAS)
├── comandos.py             # CLI: init-db, reset-db
├── requirements.txt
├── pytest.ini
├── .env.example
├── CONTRATO_INTEGRACION.md # reglas y contratos entre módulos
├── CAMBIOS_ARQUITECTURA.md # registro obligatorio de cambios
├── models/
│   ├── __init__.py         # exporta modelos y constantes
│   ├── constantes.py       # RolCodigo, EstadoArticulo, TipoMovimiento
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
└── tests/                  # conftest.py + test_arquitectura.py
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

# 5. Levantar el servidor
flask --app app run --debug       # http://127.0.0.1:5000  (alternativa: python app.py)
```

Comprobación rápida: `http://127.0.0.1:5000/salud` responde `{"estado": "ok"}`.

### Pruebas
```bash
pytest
```

### Reiniciar la base (solo desarrollo/pruebas)
El comando comprueba el entorno antes de borrar y **se niega a ejecutarse en `produccion`**.
```bash
flask --app app reset-db
```

### Entornos
`APP_ENTORNO` = `desarrollo` (por defecto) · `pruebas` · `produccion` (exige `SECRET_KEY`).

## Nota sobre cambios de esquema
No se usa Flask-Migrate: el esquema se crea con `db.create_all()`. Si un modelo cambia, hay que
registrar el cambio en `CAMBIOS_ARQUITECTURA.md` y ejecutar `reset-db` en desarrollo.
