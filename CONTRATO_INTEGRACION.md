# Contrato de integración — v1.1

Documento oficial para todos los desarrolladores. La arquitectura **no se modifica unilateralmente**
(ver `CAMBIOS_ARQUITECTURA.md`).

## 1. Reglas inviolables
1. Una sola instancia de `db`, `login_manager` y `csrf`: se importan **solo** de `extensions.py`.
2. No crear modelos fuera de `models/`, ni otra `Flask()` / `SQLAlchemy()` / `LoginManager()`.
3. No modificar `app.py`, `extensions.py`, `config.py`, `models/*`, `routes/__init__.py` ni `templates/base.html`
   (en `base.html` solo se rellenan los bloques desde plantillas hijas).
4. Cada módulo trabaja solo en **sus** archivos (sección 3).
5. Los modelos **no** hacen `commit`. Lo hacen las rutas/servicios.
6. Nombres en español y consistentes. Valores de dominio: solo desde `models.constantes`, nunca literales.
7. Para comparar roles se usa `codigo` (`RolCodigo`), nunca `nombre`. El nombre visible puede cambiar (ver CA-002); el código no.

## 2. Importaciones canónicas
```python
from extensions import db, login_manager, csrf
from models import (Usuario, Rol, Categoria, Ubicacion, Articulo, Movimiento,
                    RolCodigo, EstadoArticulo, TipoMovimiento)
from flask import Blueprint
from flask_login import login_user, logout_user, login_required, current_user

bp = Blueprint("<nombre>", __name__, url_prefix="/<prefijo>")   # en routes/<modulo>.py
```
Consulta típica (estilo 2.0):
```python
articulos = db.session.scalars(
    db.select(Articulo).filter_by(estado=EstadoArticulo.DISPONIBLE)
).all()
```

## 3. Propiedad de archivos
| Módulo | Archivos |
|---|---|
| Arquitectura | `app.py`, `config.py`, `extensions.py`, `comandos.py`, `models/`, `routes/__init__.py`, `routes/main.py`, `templates/base.html`, `templates/errores/`, `tests/conftest.py`, `tests/test_arquitectura.py` |
| Autenticación y usuarios | `routes/auth.py`, `routes/usuarios.py`, `forms/auth.py`, `forms/usuarios.py`, `services/usuarios.py`, `utils/decoradores.py`, `templates/auth/`, `templates/usuarios/`, `tests/test_auth.py`, `tests/test_usuarios.py` |
| Catálogos | `routes/catalogos.py`, `forms/catalogos.py`, `services/catalogos.py`, `templates/catalogos/`, `tests/test_catalogos.py` |
| Artículos | `routes/articulos.py`, `forms/articulos.py`, `services/articulos.py`, `templates/articulos/`, `tests/test_articulos.py` |
| Movimientos | `routes/movimientos.py`, `forms/movimientos.py`, `services/movimientos.py`, `templates/movimientos/`, `tests/test_movimientos.py` |

## 4. Blueprints
| Nombre | Archivo | Variable | Prefijo | Plantillas |
|---|---|---|---|---|
| `main` | `routes/main.py` | `bp` | `/` | `templates/main/` |
| `auth` | `routes/auth.py` | `bp` | `/auth` | `templates/auth/` |
| `usuarios` | `routes/usuarios.py` | `bp` | `/usuarios` | `templates/usuarios/` |
| `catalogos` | `routes/catalogos.py` | `bp` | `/catalogos` | `templates/catalogos/` |
| `articulos` | `routes/articulos.py` | `bp` | `/articulos` | `templates/articulos/` |
| `movimientos` | `routes/movimientos.py` | `bp` | `/movimientos` | `templates/movimientos/` |

Endpoints **reservados**: `main.index`, `main.salud`, `auth.login` (usado por `login_manager.login_view`),
`auth.logout`. El módulo de autenticación debe implementar `auth.login` y `auth.logout` con esos nombres.
Los demás endpoints los define cada módulo y los documenta en su entrega.

## 5. Modelos
Tablas: `roles`, `usuarios`, `categorias`, `ubicaciones`, `articulos`, `movimientos`.

**Rol** — `id` PK · `codigo` str(30) único · `nombre` str(50) único · `descripcion` str(200)?
→ `usuarios`

**Usuario** (`UserMixin`) — `id` PK · `nombre` str(100) · `email` str(120) único · `username` str(50) único ·
`password_hash` str(256) · `rol_id` FK→roles RESTRICT · `activo` bool (def. True) · `fecha_creacion` · `ultimo_acceso`?
→ `rol`, `movimientos`. Métodos: `set_password()`, `check_password()`, `tiene_rol(*codigos)`; propiedades `is_active`, `rol_codigo`.

**Categoria** — `id` · `nombre` str(80) único · `descripcion`? · `activo` → `articulos`

**Ubicacion** — `id` · `nombre` str(100) único · `descripcion`? · `activo`
→ `articulos`, `movimientos_origen`, `movimientos_destino`

**Articulo** — `id` · `codigo_inventario` str(30) único · `nombre` · `descripcion`? · `marca`? · `modelo`? ·
`numero_serie`? único · `categoria_id` FK RESTRICT · `ubicacion_id` FK RESTRICT · `estado` (def. `disponible`) ·
`cantidad` int ≥ 0 (def. 1) · `stock_minimo` int ≥ 0 (def. 0) · `observaciones`? · `fecha_alta` · `fecha_actualizacion`
→ `categoria`, `ubicacion`, `movimientos` (más reciente primero)

**Movimiento** — `id` · `articulo_id` FK RESTRICT · `usuario_id` FK RESTRICT (quien registra) · `tipo` · `cantidad` int > 0 (def. 1) ·
`fecha` (indexada) · `ubicacion_origen_id`? FK · `ubicacion_destino_id`? FK · `estado_anterior`? · `estado_nuevo`? ·
`responsable`? (texto libre) · `observaciones`?
→ `articulo`, `usuario`, `ubicacion_origen`, `ubicacion_destino`

```
Rol 1──N Usuario 1──N Movimiento N──1 Articulo N──1 Categoria
                          Movimiento N──0..1 Ubicacion (origen / destino)     Articulo N──1 Ubicacion
```
Restricciones CHECK: `estado`, `tipo`, `estado_anterior/nuevo` dentro de las listas oficiales; cantidades según arriba;
origen ≠ destino cuando ambos existen. Las claves foráneas se activan en SQLite (`PRAGMA foreign_keys=ON`):
no se puede borrar un registro con dependientes → usar `activo=False` en vez de borrar.

## 6. Valores oficiales
| Roles (`RolCodigo`) | `administrador`, `encargado_laboratorio`, `tecnico`, `consulta_docente` (nombre visible: `Consulta / Docente`) |
|---|---|
| Estados (`EstadoArticulo`) | `disponible`, `en_uso`, `prestado`, `en_reparacion`, `fuera_de_servicio`, `dado_de_baja` |
| Movimientos (`TipoMovimiento`) | `entrada`, `salida`, `prestamo`, `devolucion`, `traslado`, `reparacion`, `baja` |

Cada clase expone `ETIQUETAS` (texto visible), `VALORES` (tuple) y `CHOICES` (para `SelectField`).
Las reglas de qué estado resulta de cada movimiento **no** están en los modelos: las define y centraliza
`services/movimientos.py`.

## 7. Reglas transversales
- **Autenticación:** `current_user` es un `Usuario`. El `user_loader` está en `models/usuario.py` (no redefinir);
  devuelve `None` si la cuenta está desactivada, así que desactivar corta la sesión.
- **CSRF:** activo globalmente. Todo formulario HTML POST incluye `{{ form.hidden_tag() }}` o `csrf_token`.
  En pruebas está desactivado.
- **Movimientos:** historial de solo inserción (sin editar ni eliminar). Registrar un movimiento y actualizar
  `estado` / `ubicacion_id` / `cantidad` del artículo ocurre en **la misma transacción**.
- **Artículo = un registro con un estado.** Se usa **un registro por equipo individual** (`cantidad = 1`) y
  **un registro por lote de consumibles** (`cantidad` ≥ 0, con `stock_minimo` como umbral de reposición).
  El `estado` se aplica **al registro completo**: no existen estados parciales dentro de un lote. Si parte de un lote
  necesita otro estado (p. ej. unidades en reparación), se registra como un artículo separado.
- **Plantillas:** `{% extends "base.html" %}` y bloques `titulo`, `head_extra`, `nav_modulos`, `nav_usuario`,
  `contenido`, `scripts`. Mensajes con `flash(texto, "success" | "danger" | "warning" | "info")`.
- **Pruebas:** usar fixtures `app` y `client` de `tests/conftest.py` (BD en memoria, 4 roles ya sembrados).
- **Permisos:** el decorador de roles (`utils/decoradores.py`, p. ej. `roles_requeridos(*codigos)`) lo entrega el módulo de autenticación;
  los demás módulos lo importan, no lo reimplementan.
- **Comandos CLI:** `reset-db` solo corre cuando `app.config["ENTORNO"]` es `desarrollo` o `pruebas`; en `produccion`
  (o con un entorno desconocido) se niega antes de tocar la base. Ningún módulo debe borrar tablas por otro camino.
- **Bases ya creadas:** `init-db` solo crea los roles que faltan por `codigo`; no renombra roles existentes. Una base creada
  antes de CA-002 conserva el nombre visible anterior hasta ejecutar `reset-db` (desarrollo) o actualizarlo a mano.
