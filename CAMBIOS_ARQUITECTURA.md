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

### CA-004 — Navegación de usuario global en `base.html` (PROPUESTA — no implementada)
- Solicita: módulo de autenticación y usuarios.
- Fecha: 2026-11-30
- Qué cambia: en `templates/base.html`, el bloque `nav_usuario` incluiría por defecto `auth/_nav_usuario.html` (nombre, rol y botón "Cerrar sesión" por POST).
- Justificación: hoy solo las páginas que extienden `auth/layout.html` muestran "Cerrar sesión"; los demás módulos deberían repetir el include.
- Impacto en otros módulos: ninguno (pueden seguir sobrescribiendo el bloque). Dependería de que el módulo de autenticación esté instalado.
- Alternativas descartadas: que cada módulo incluya el parcial (funciona hoy, pero es fácil de olvidar).
- Estado: propuesta — pendiente de aprobación del arquitecto principal.

### CA-005 — Proteger la portada `main.index` con inicio de sesión (PROPUESTA — no implementada)
- Solicita: módulo de autenticación y usuarios.
- Fecha: 2026-11-30
- Qué cambia: en `routes/main.py`, `index()` usaría `@login_required` (o `@roles_requeridos(*RolCodigo.TODOS)`); `/salud` seguiría público.
- Justificación: el sistema es interno; la portada es hoy accesible sin sesión.
- Impacto en otros módulos: ninguno.
- Estado: propuesta — pendiente de aprobación del arquitecto principal.
