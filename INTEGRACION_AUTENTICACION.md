# Módulo de autenticación y usuarios — instrucciones de integración

Entrega del desarrollador backend de autenticación. Trabaja sobre la arquitectura v1.1 sin modificar
`app.py`, `extensions.py`, `config.py`, `models/`, `routes/__init__.py` ni archivos de otros módulos.
Únicas excepciones, aprobadas por el arquitecto principal: **CA-004** (`templates/base.html`) y **CA-005** (`routes/main.py`).
Los Blueprints `auth` y `usuarios` ya estaban registrados por `registrar_blueprints()`: **no hay que registrar nada nuevo**.

## 1. Archivos entregados (todos propiedad del módulo, según CONTRATO_INTEGRACION.md §3)
```
routes/auth.py            login, logout, destino_seguro(), CLI `auth crear-admin`, context processor RolCodigo
routes/usuarios.py        listar, crear, editar, activar, desactivar, eliminar
services/usuarios.py      reglas de negocio (autenticar, CRUD, política de contraseñas)
forms/auth.py             LoginForm
forms/usuarios.py         UsuarioCrearForm, UsuarioEditarForm
utils/decoradores.py      roles_requeridos(*codigos), administrador_requerido
templates/auth/           login.html, layout.html, _nav_usuario.html, _macros.html
templates/usuarios/       lista.html, formulario.html
tests/test_auth.py  tests/test_usuarios.py  tests/test_navegacion_sesion.py  tests/helpers_auth.py
                          (test_navegacion_sesion.py: CA-004 y CA-005; helpers_auth.py: ayudas de prueba del módulo)
```
No se agregan dependencias ni modelos. Se usan `Usuario`, `Rol`, `RolCodigo`, `Movimiento` (solo para contar historial) de `models`.

## 2. Puesta en marcha
```bash
flask --app app init-db                  # tablas + 4 roles
flask --app app auth crear-admin         # primer administrador (pide nombre, correo, usuario y contraseña oculta)
flask --app app run --debug              # http://127.0.0.1:5000/auth/login
pytest tests/test_auth.py tests/test_usuarios.py
```
`crear-admin` también sirve para recuperar el acceso si se perdiera la cuenta administradora.

## 3. Endpoints
| Endpoint | URL | Métodos | Acceso |
|---|---|---|---|
| `auth.login` | `/auth/login` (`?next=` ruta interna) | GET, POST | público |
| `auth.logout` | `/auth/logout` | **POST** (con CSRF) | público (sin sesión solo redirige) |
| `usuarios.listar` | `/usuarios/` (`q`, `rol`, `estado`, `pagina`) | GET | Administrador |
| `usuarios.crear` | `/usuarios/nuevo` | GET, POST | Administrador |
| `usuarios.editar` | `/usuarios/<id>/editar` | GET, POST | Administrador |
| `usuarios.activar` / `desactivar` | `/usuarios/<id>/activar` · `/desactivar` | POST | Administrador |
| `usuarios.eliminar` | `/usuarios/<id>/eliminar` | POST | Administrador |

Cualquier otro rol recibe **403**; sin sesión, redirección a `auth.login`.

También cambia `main.index` (`/`, CA-005): **requiere sesión** (cualquier rol); sin sesión redirige a `auth.login?next=/`. `main.salud` (`/salud`) sigue público.

## 3 bis. Cómo usarlo desde otros módulos
```python
from models import RolCodigo
from utils.decoradores import roles_requeridos, administrador_requerido
from flask_login import current_user

@bp.route("/")                                           # lectura: cualquier usuario con sesión
@roles_requeridos(*RolCodigo.TODOS)
def listar(): ...

@bp.route("/nuevo", methods=["GET", "POST"])             # escritura de inventario
@roles_requeridos(RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO)
def crear(): ...
```
Política sugerida (cada módulo decide la suya y la documenta):
| Rol | Sugerencia |
|---|---|
| Administrador | todo |
| Encargado de laboratorio | escritura de inventario y movimientos |
| Técnico | lectura + diagnósticos y reparaciones |
| Consulta / Docente | solo lectura |

En plantillas está disponible `RolCodigo` (context processor global) y `current_user`:
`{% if current_user.tiene_rol(RolCodigo.ADMINISTRADOR, RolCodigo.ENCARGADO) %}…{% endif %}`.

**Navegación con "Cerrar sesión" (CA-004):** `templates/base.html` incluye por defecto `auth/_nav_usuario.html` en el bloque `nav_usuario`: nombre, rol y un botón que envía por **POST** con `csrf_token`, visible **solo con sesión iniciada**. Consecuencias para los demás módulos:
- Basta con `{% extends "base.html" %}`: el botón aparece solo. **No dupliquen** el botón ni el formulario de logout; si un módulo redefine `{% block nav_usuario %}` lo reemplaza por completo.
- `auth/layout.html` es opcional: solo agrega el enlace "Usuarios" para administradores en `nav_modulos`.
- Mientras el módulo de autenticación esté instalado, `base.html` depende de que exista el endpoint `auth.logout`.

Para formularios: `{% from "auth/_macros.html" import campo, casilla %}`. Todo `<form method="post">` propio debe llevar `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` (o `form.hidden_tag()`).

## 4. Medidas de seguridad implementadas
- Contraseñas con hash de Werkzeug (`Usuario.set_password/check_password`); nunca se guardan ni se registran en claro.
- Política de contraseña: 8–128 caracteres con al menos una letra y un número.
- Mensaje único para usuario inexistente o contraseña errónea y verificación con hash señuelo (no revela qué cuentas existen ni por tiempo de respuesta). "Cuenta desactivada" solo se informa tras acertar la contraseña.
- Cuenta desactivada: no ingresa y **pierde la sesión abierta** en la siguiente petición (el `user_loader` de la arquitectura devuelve `None`). Los cambios de rol también rigen en la siguiente petición.
- `?next=` solo acepta rutas internas (bloquea `//host`, `http://…`, `\`, caracteres de control).
- Logout solo por POST con CSRF; CSRF global en todos los formularios.
- Autorización en dos capas: decorador en cada ruta y verificación del actor en `services/usuarios.py`.
- Reglas: nadie se desactiva, elimina ni cambia el rol a sí mismo (así siempre queda un administrador activo); no se elimina a quien tenga movimientos (se desactiva).
- Usuario y correo se guardan en minúsculas; unicidad sin distinguir mayúsculas (la base solo la garantiza con distinción).
- Mensajes de error en español, en el campo correspondiente o como aviso (`danger`).

## 5. Limitaciones conocidas y recomendaciones
- **Sin bloqueo por intentos fallidos:** requeriría un campo nuevo en `Usuario` o una dependencia (p. ej. Flask-Limiter). Queda como mejora (CA futura).
- Cambiar una contraseña no cierra otras sesiones ya abiertas de esa cuenta (Flask-Login estándar). Desactivar la cuenta sí las cierra.
- No hay recuperación de contraseña por correo: un administrador la restablece desde "Editar".
- `email-validator` rechaza dominios reservados (p. ej. `.test`); usar dominios normales en datos de prueba.
- Las bases creadas antes de CA-002 conservan el nombre visible anterior del rol hasta `reset-db`.
- Estado de verificación: primera ejecución completa de la suite por el arquitecto principal (`python -m pytest -q`): 105 pruebas, 100 pasaron y 5 fallaron por un defecto de aislamiento del arnés de pruebas (`tests/conftest.py`), no por la lógica de producción. Se corrigió en **CA-006**; la corrección se comprobó con Flask real en un caso reducido, pero **falta volver a ejecutar la suite completa** para confirmar los 106 en verde.
- Para escribir pruebas nuevas: cada petición del cliente corre en su propio contexto (otra sesión SQLAlchemy y otro `g`). Tras una petición, releer con `db.session.expire_all()` (o `helpers_auth.recargar`) antes de comprobar cambios en la BD.
- La portada (`main/index.html`) extiende `base.html` y no `auth/layout.html`, por lo que el enlace "Usuarios" para administradores no aparece en ella (sí en las páginas de usuarios). Cambiarlo es decisión de arquitectura.

## 6. Solicitudes de cambio de arquitectura
- **CA-004** — botón de cierre de sesión en `base.html`: aprobada e implementada.
- **CA-005** — `main.index` protegido por sesión: aprobada e implementada.
Detalle y justificación en `CAMBIOS_ARQUITECTURA.md`.
- **CA-006** — aislamiento de contexto por petición en `tests/conftest.py` (corrección del arnés de pruebas): implementada, pendiente de re-ejecución.
