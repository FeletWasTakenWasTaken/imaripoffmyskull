# Registro de cambios de arquitectura

Ningún modelo, campo, relación, extensión, Blueprint, dependencia o carpeta puede cambiarse sin
una entrada aquí **antes** de implementarlo y aprobada por el arquitecto principal.

## Plantilla
```
### CA-NNN — título
- Solicita:
- Fecha:
- Qué cambia (archivos / modelos / campos):
- Justificación (qué problema real resuelve):
- Impacto en otros módulos:
- Alternativas descartadas:
- Estado: propuesta | aprobada | rechazada | implementada
```

## Historial
### CA-000 — Línea base v1.0
- Estado: implementada. Estructura, modelos, constantes y Blueprints descritos en `CONTRATO_INTEGRACION.md`.

### CA-001 — Protección de `reset-db` en producción
- Solicita: revisión de arquitectura (usuario).
- Fecha: 2026-11-30
- Qué cambia: `comandos.py` (`reset-db` comprueba el entorno antes de borrar y falla cerrado; la confirmación interactiva pasa a ejecutarse después de la comprobación);
  `config.py` (nuevo atributo `ENTORNO` en cada clase de configuración, necesario para saber el entorno en tiempo de ejecución);
  `tests/test_arquitectura.py` (pruebas de bloqueo y de permiso); `README.md`.
- Justificación: evitar el borrado accidental de datos reales en producción.
- Impacto en otros módulos: ninguno. Modelos, extensiones, `app.py` y estructura de carpetas sin cambios.
- Alternativas descartadas: lista negra solo de `produccion` (un entorno desconocido pasaría); mantener solo la confirmación interactiva (no impide el error humano).
- Estado: implementada.

### CA-002 — Nombre visible del rol `Consulta / Docente`
- Solicita: revisión de arquitectura (usuario).
- Fecha: 2026-11-30
- Qué cambia: `models/constantes.py` (`ROLES_INICIALES`: nombre `Consulta/Docente` → `Consulta / Docente`); prueba en `tests/test_arquitectura.py`.
- Justificación: unificar con la grafía del resto de la documentación del proyecto.
- Impacto en otros módulos: ninguno si comparan por `codigo` (`consulta_docente`, sin cambios). Bases existentes conservan el nombre anterior hasta `reset-db` o actualización manual.
- Alternativas descartadas: ninguna.
- Estado: implementada.

### CA-003 — Aclaración del modelo de `Articulo` (sin cambios de código)
- Solicita: revisión de arquitectura (usuario).
- Fecha: 2026-11-30
- Qué cambia: solo documentación (`CONTRATO_INTEGRACION.md` sección 7). Se **mantienen** `cantidad` y `stock_minimo` en `Articulo` y `cantidad` en `Movimiento`.
- Regla confirmada: un registro por equipo individual (`cantidad = 1`) y un registro por lote de consumibles; el estado aplica al registro completo.
- Impacto en otros módulos: ninguno; los módulos de artículos y movimientos deben seguir esta regla.
- Estado: implementada.

### CA-004 — Botón de cierre de sesión global en `base.html`
- Solicita: módulo de autenticación y usuarios.
- Fecha: 2026-11-30
- Qué cambia: `templates/base.html`: el bloque `nav_usuario` incluye por defecto `auth/_nav_usuario.html`. El botón "Cerrar sesión" se muestra únicamente con sesión iniciada, envía por POST y lleva `csrf_token`.
  Ajustes asociados (archivos del módulo de autenticación): `templates/auth/_nav_usuario.html` ya no muestra nada a usuarios anónimos (se quitó el enlace "Iniciar sesión") y es la única definición del botón;
  `templates/auth/layout.html` dejó de redefinir `nav_usuario` (evita duplicados).
- Justificación: hoy solo las páginas que extienden `auth/layout.html` muestran "Cerrar sesión"; los demás módulos deberían repetir el include.
- Impacto en otros módulos: ninguno (pueden seguir sobrescribiendo el bloque). Depende de que el módulo de autenticación esté instalado (endpoint `auth.logout`).
- Alternativas descartadas: que cada módulo incluya el parcial (funciona hoy, pero es fácil de olvidar).
- Estado: aprobada e implementada (aprobación: arquitecto principal, 2026-12-02). Pruebas: `tests/test_navegacion_sesion.py`. Revisión de duplicados: una sola definición del formulario de logout en `templates/`; el recuento por página (autenticado = 1, anónimo = 0) se comprobó renderizando las plantillas reales.

### CA-005 — Proteger la portada `main.index` con inicio de sesión
- Solicita: módulo de autenticación y usuarios.
- Fecha: 2026-11-30
- Qué cambia: `routes/main.py`: `index()` pasa a requerir sesión con `@login_required`; sin sesión redirige a `auth.login` conservando `?next=`. `/salud` sigue público.
- Justificación: el sistema es interno; la portada es hoy accesible sin sesión.
- Impacto en otros módulos: ninguno.
- Estado: aprobada e implementada (aprobación: arquitecto principal, 2026-12-02). Pruebas: `tests/test_navegacion_sesion.py`.

### CA-006 — Aislamiento de contexto por petición en el cliente de pruebas (`tests/conftest.py`)
- Solicita: módulo de autenticación y usuarios, a raíz de la primera ejecución completa de la suite (105 pruebas: 100 pasaron, 5 fallaron).
- Fecha: 2026-12-02
- Qué cambia: solo `tests/conftest.py`. Se agrega `ClienteAislado` (subclase de `FlaskClient` que abre un contexto de aplicación propio en cada petición) y se asigna como `app.test_client_class`. El fixture `app` conserva el contexto externo abierto durante la prueba, de modo que las pruebas siguen usando `db.session` directamente. No se tocó código de producción, modelos, extensiones ni plantillas.
- Justificación: Flask reutiliza el contexto de aplicación ya activo al procesar una petición. Con un contexto abierto durante toda la prueba, `g` (donde Flask-Login cachea `current_user`) y la sesión de Flask-SQLAlchemy quedaban compartidos entre clientes: el login de un segundo cliente redirigía sin validar credenciales y los cambios de rol o desactivaciones no se detectaban. Era un defecto del arnés de pruebas, no de la lógica de autenticación.
- Impacto en otros módulos: las pruebas que lean datos modificados por una petición deben releerlos (`db.session.expire_all()`), porque la sesión de la prueba y la de cada petición ahora son distintas. Se agregó una prueba de regresión en `tests/test_navegacion_sesion.py`.
- Alternativas descartadas: (B) sacar el `yield` fuera del contexto y reescribir helpers y pruebas — más invasiva; dejar el `yield` fuera del `with` sin más cambios — las pruebas perderían el contexto y fallarían al usar `db.session`.
- Estado: implementada. Pendiente de re-ejecución de la suite completa por el arquitecto principal.

### CA-007 — Navegación del inventario en la portada
- Solicita: usuario, al detectar que la portada seguía mostrando solo el texto de la base de arquitectura y no daba acceso visible al módulo.
- Fecha: 2026-12-02
- Qué cambia: `templates/main/index.html` (bloque `nav_modulos` con la navegación del inventario y tarjetas de acceso rápido a Artículos, Categorías y Ubicaciones). `templates/articulos/_nav.html` (comentario generalizado para indicar que también se incluye desde la portada). No se tocan modelos, rutas, extensiones, configuración ni dependencias.
- Justificación: la portada es el punto de entrada tras el inicio de sesión y no ofrecía ningún enlace a los módulos; la UI parecía no haber cambiado aunque `/articulos/` y `/catalogos/` ya funcionaban.
- Impacto en otros módulos: ninguno; solo se usan endpoints existentes (`articulos.listar`, `catalogos.listar_categorias`, `catalogos.listar_ubicaciones`, `usuarios.listar`). No cambia el contrato de datos ni de permisos.
- Alternativas descartadas: dejar solo URLs directas (mala descubribilidad); modificar `templates/base.html` (prohibido por el contrato).
- Estado: implementada (cambio de UI, sin cambio estructural).
