# Módulo de autenticación y usuarios — instrucciones de integración

Entrega del desarrollador backend de autenticación. Trabaja sobre la arquitectura v1.1 sin modificar
`app.py`, `extensions.py`, `config.py`, `models/`, `routes/__init__.py` ni archivos de otros módulos.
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
tests/test_auth.py  tests/test_usuarios.py  tests/helpers_auth.py   (helpers_auth.py: ayudas de prueba del módulo)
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

**Navegación con "Cerrar sesión":** `base.html` no puede modificarse sin aprobación (ver CA-004). Mientras tanto, las plantillas
de otros módulos pueden `{% extends "auth/layout.html" %}` (trae la navegación) o incluir
`{% block nav_usuario %}{% include "auth/_nav_usuario.html" %}{% endblock %}`. Para formularios: `{% from "auth/_macros.html" import campo, casilla %}`.
Todo `<form method="post">` propio debe llevar `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` (o `form.hidden_tag()`).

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
- Estado de verificación: el código compila y las plantillas se validaron sintácticamente, pero las pruebas **no se ejecutaron** en el entorno de desarrollo del módulo (sin acceso a instalar dependencias). Ejecutar `pytest` antes de integrar.

## 6. Solicitudes de cambio de arquitectura
Registradas como **propuestas** en `CAMBIOS_ARQUITECTURA.md` (CA-004 y CA-005). No están implementadas y el módulo funciona sin ellas.
