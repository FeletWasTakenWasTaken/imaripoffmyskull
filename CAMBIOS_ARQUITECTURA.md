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

### CA-008 — Vinculación préstamo ↔ devolución y reparación ↔ retorno
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `models/movimiento.py` (nueva columna `movimiento_origen_id` FK autorreferente, relación `movimiento_origen` / `movimiento_retorno`, CHECK de origen obligatorio para `devolucion` y `retorno_reparacion`, CHECK de origen prohibido para el resto e índice único parcial `uq_movimientos_movimiento_origen_id` que impide dos cierres del mismo origen); `services/movimientos.py`; `forms/movimientos.py`; `routes/movimientos.py`; plantillas de movimientos.
- Justificación: sin la relación no se puede saber qué préstamo se devolvió, ni impedir devoluciones duplicadas o retornos de reparación huérfanos.
- Impacto en otros módulos: el módulo de artículos sólo consulta; el historial sigue siendo inmutable.
- Alternativas descartadas: inferir el préstamo por artículo y fecha (ambigua, frágil); una tabla nueva de cierres (el contrato fija seis tablas).
- Estado: implementada.

### CA-009 — Tipo de artículo (`equipo` / `consumible`)
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `models/constantes.py` (`TipoArticulo`); `models/articulo.py` (columna `tipo_articulo` con default de servidor `'equipo'`, CHECK de tipo, CHECK de cantidad de equipo, CHECK de estado para equipos sin existencias y CHECK que prohíbe `prestado`/`en_reparacion` en consumibles); `services/articulos.py`; `forms/articulos.py`; plantillas de artículos; migración.
- Justificación: las reglas de cantidad y de operaciones permitidas dependen de si el registro es un equipo individual o un lote de consumibles; antes no había forma de distinguirlos.
- Regla confirmada: equipo = registro individual, `cantidad` 1 mientras está operativo y 0 sólo en `fuera_de_servicio` o `dado_de_baja`; consumible = lote, `cantidad` ≥ 0.
- Impacto en otros módulos: las pruebas y consultas que creaban artículos sin tipo siguen funcionando por el default; los datos existentes se clasifican en la migración (cantidad ≠ 1 → consumible).
- Alternativas descartadas: deducir el tipo por categoría (no siempre se cumple); campo booleano `es_equipo` (menos expresivo y peor para etiquetas).
- Estado: implementada.

### CA-010 — Concurrencia en las transiciones de inventario
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `services/movimientos.py` (las transiciones se aplican con `UPDATE ... WHERE` condicionales y se verifica `rowcount`; nunca se confía en el estado leído en memoria). Documentación del módulo.
- Justificación: dos usuarios podían retirar el mismo stock o devolver dos veces el mismo préstamo si ambas peticiones leían el estado anterior.
- Impacto en otros módulos: ninguno; no se agregan extensiones ni bloqueos.
- Limitación aceptada: SQLite no implementa bloqueo por filas (`with_for_update()` se ignora). La serialización de escrituras de SQLite y las guardas condicionales cubren el caso; en un motor con bloqueo real (PostgreSQL) conviene añadir `SELECT ... FOR UPDATE`.
- Alternativas descartadas: `with_for_update()` (inútil en SQLite); bloqueo en memoria con `threading.Lock` (no cubre varios procesos).
- Estado: implementada.

### CA-011 — Historial de movimientos inmutable
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `models/movimiento.py` (eventos `before_update` / `before_delete` que lanzan `HistorialInmutableError` y triggers SQLite `BEFORE UPDATE` / `BEFORE DELETE`); `migraciones.py` (crea los mismos triggers en bases existentes); pruebas de integridad.
- Justificación: el historial es la fuente de auditoría; una edición o borrado accidental lo invalida.
- Impacto en otros módulos: ningún módulo puede editar ni borrar movimientos; las correcciones se hacen con un movimiento nuevo.
- Alternativas descartadas: sólo prohibirlo en la capa de servicio (una sentencia SQL directa lo saltaría).
- Estado: implementada.

### CA-012 — Retorno de reparación (`retorno_reparacion`)
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `models/constantes.py` (nuevo valor `retorno_reparacion`); `models/movimiento.py` (CHECK de tipo, origen obligatorio); `services/movimientos.py` (cierre de la reparación con resultado `disponible` o `fuera_de_servicio`); formularios, rutas y plantillas; migración (reconstruye `movimientos` porque SQLite no permite alterar un CHECK).
- Justificación: una reparación debe cerrarse con un movimiento propio que registre el resultado; usar `devolucion` mezclaba dos flujos distintos.
- Impacto en otros módulos: las bases existentes deben ejecutar `migrate-db`; el resto de tipos no cambia.
- Alternativas descartadas: reutilizar `devolucion` con observaciones (pierde semántica y filtros); `entrada` (un equipo reparado no es una compra).
- Estado: implementada.

### CA-013 — Traslado parcial de un lote de consumibles
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `services/movimientos.py` (`registrar_traslado`): si se traslada sólo parte de un lote, se descuenta la cantidad del registro de origen y se crea un registro nuevo en la ubicación de destino con código único generado (`<código>-T<n>`), mismo nombre/categoría y cantidad trasladada. El movimiento se registra contra el artículo de origen y sus observaciones indican el código del lote creado.
- Justificación: un `Articulo` tiene una única `ubicacion_id`; no existe una tabla de existencias por ubicación y el contrato no permite añadirla. El traslado parcial debe conservar la trazabilidad sin inventar estados parciales.
- Impacto en otros módulos: aparecen artículos nuevos visibles en el listado; se documenta en `INTEGRACION_MOVIMIENTOS.md`.
- Alternativas descartadas: mover el lote completo (impide traslados parciales); cambiar el significado de `ubicacion_id` a "ubicación principal" (rompe el modelo y los filtros); tabla nueva (fuera del contrato).
- Estado: implementada.

### CA-014 — Fecha esperada de devolución en préstamos
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `models/movimiento.py` (columna `fecha_esperada_devolucion`, CHECK que la exige en `prestamo` y la prohíbe en el resto); `services/movimientos.py` (validación y consultas de pendientes/vencidos); `forms/movimientos.py`; plantillas de préstamos; migración (rellena préstamos históricos con `fecha + 7 días`).
- Justificación: sin fecha comprometida no se pueden listar préstamos vencidos.
- Impacto en otros módulos: ninguno; el campo sólo se muestra en préstamos.
- Alternativas descartadas: calcularla siempre como `fecha + N` (impide plazos distintos); guardarla en `observaciones` (no consultable).
- Estado: implementada.

### CA-015 — Entrada inicial y CRUD de artículos restringido
- Solicita: módulo de movimientos.
- Fecha: 2026-12-02
- Qué cambia: `services/articulos.py` (el alta crea el artículo con cantidad 0 y registra la entrada inicial en la misma transacción; la edición sólo acepta campos descriptivos; la baja delega en `services/movimientos.registrar_baja`); `services/movimientos.py`; `forms/articulos.py` (campo `tipo_articulo`; en edición `cantidad`, `ubicacion` y `tipo` quedan deshabilitados); `routes/articulos.py`; `templates/articulos/`; `tests/test_articulos.py` (la prueba de edición deja de esperar cambios de cantidad/estado).
- Justificación: si el CRUD puede cambiar cantidad o estado, el historial deja de explicar el inventario. Toda variación debe tener un movimiento.
- Impacto en otros módulos: ningún artículo puede cambiar cantidad, estado, ubicación ni tipo por edición directa. La ubicación sólo cambia con traslado; la cantidad con entrada/salida/traslado/baja; el estado con la operación correspondiente.
- Alternativas descartadas: permitir esos cambios y generar un movimiento automático "ajuste" (tipo no previsto en el contrato); dejar el CRUD como estaba (rompe CA-011).
- Estado: implementada.

### CA-016 — Navegación centralizada del inventario y enlaces por rol
- Solicita: revisión funcional previa a la presentación escolar.
- Fecha: 2026-12-04
- Qué cambia: `templates/articulos/_nav.html` (navegación única con Inicio, Artículos, Categorías, Ubicaciones, Movimientos, Préstamos y Usuarios sólo para Administrador); `templates/catalogos/_nav.html` (delega en la navegación central); `templates/auth/layout.html` (incluye la navegación central para todas las páginas internas); `templates/main/index.html` (la portada también la incluye). Se usan los endpoints existentes; no se agregan rutas, modelos ni dependencias.
- Justificación: las páginas de movimientos reutilizaban `articulos/_nav.html`, que no enlazaba a Movimientos ni Préstamos, y la portada no ofrecía esos accesos. Los enlaces deben ser descubribles sin escribir URLs.
- Impacto en otros módulos: ninguno en datos ni permisos. El enlace a Usuarios sigue condicionado a `RolCodigo.ADMINISTRADOR` y el servidor conserva sus propios decoradores.
- Alternativas descartadas: repetir los enlaces en cada plantilla (duplicación y olvidos); modificar `templates/base.html` (fuera del alcance permitido).
- Estado: implementada.

### CA-017 — Endurecimiento de `SECRET_KEY` en producción
- Solicita: revisión funcional previa a la presentación escolar.
- Fecha: 2026-12-04
- Qué cambia: `config.py` (constantes de claves inseguras, longitud mínima y `validar_secret_key()`); `app.py` (usa la validación al crear la aplicación); `.env.example` (aclara que el placeholder se rechaza en producción); `README.md`; pruebas de configuración.
- Justificación: la comprobación anterior sólo rechazaba la clave de desarrollo. Un `.env` copiado del ejemplo con `SECRET_KEY=cambiar-por-una-clave-larga-y-aleatoria` habría arrancado en producción.
- Impacto en otros módulos: ninguno en desarrollo ni pruebas (`EXIGIR_SECRET_KEY=False`). En producción exige una clave no vacía, distinta de las claves de ejemplo/desarrollo/pruebas y de al menos 32 caracteres.
- Alternativas descartadas: validar sólo por longitud (el placeholder cumpliría); bloquear también desarrollo (rompe el arranque local).
- Estado: implementada.

### CA-018 — Aclaración de `en_uso` y de la diferencia salida / baja
- Solicita: revisión funcional previa a la presentación escolar.
- Fecha: 2026-12-04
- Qué cambia: sólo textos de interfaz y documentación (`routes/movimientos.py` y `templates/articulos/lista.html`). No se agregan estados, operaciones ni cambios de esquema.
- Decisión: `EstadoArticulo.EN_USO` se conserva por compatibilidad con datos previos; ninguna operación actual lo asigna. `registrar_salida()` deja el registro `fuera_de_servicio` (puede reingresar con una entrada), mientras que `registrar_baja()` es la baja definitiva (`dado_de_baja`). Ambas reglas ya estaban documentadas en `INTEGRACION_MOVIMIENTOS.md`.
- Justificación: evitar que la interfaz haga creer que "Salida" equivale a una baja definitiva o que todas las operaciones pueden producir `en_uso`.
- Impacto en otros módulos: ninguno; los valores oficiales y las transiciones no cambian.
- Alternativas descartadas: inventar una operación que asigne `en_uso` (no hay requisito documentado y duplicaría el significado de préstamo/reparación); eliminar `en_uso` (rompería datos históricos y el CHECK del esquema).
- Estado: implementada.

### CA-019 — Dashboard con datos reales
- Solicita: revisión funcional previa a la presentación escolar.
- Fecha: 2026-12-04
- Qué cambia: `services/informes.py` (nuevo servicio de consultas de solo lectura y cálculo de indicadores); `routes/main.py` (la portada pasa a ser un panel de control; sigue siendo la ruta `/` y sigue exigiendo sesión); `templates/main/index.html` (indicadores, movimientos recientes y accesos directos). No se agregan tablas, columnas ni dependencias.
- Justificación: la portada solo mostraba tarjetas estáticas y no permitía ver el estado real del inventario.
- Impacto en otros módulos: ninguno; no se modifica inventario ni permisos. Las acciones directas se ocultan según el rol, pero siguen protegidas por los decoradores de cada módulo.
- Alternativas descartadas: calcular los indicadores en la plantilla (mezcla de consultas y presentación); cargar todos los artículos en Python para contarlos (coste innecesario).
- Estado: implementada.

### CA-020 — Módulo de informes y exportación CSV
- Solicita: revisión funcional previa a la presentación escolar.
- Fecha: 2026-12-04
- Qué cambia: `routes/informes.py` (Blueprint `informes`, prefijo `/informes`, solo lectura); `services/informes.py` (consultas, filas y generación de CSV); `routes/__init__.py` (registro del Blueprint); `templates/informes/`; `templates/articulos/_nav.html` (enlace Informes). Se usa la biblioteca estándar `csv`; la exportación es UTF-8 con BOM y separador `;` para Excel.
- Justificación: el sistema no ofrecía informes consultables ni descargables de inventario, stock bajo o movimientos.
- Impacto en otros módulos: ninguno en datos. Todos los roles autenticados pueden consultar y exportar; no hay acciones de escritura. Se reutilizan `services/movimientos.consultar_movimientos` y los catálogos existentes.
- Alternativas descartadas: generar el CSV en la plantilla (no es posible con la respuesta HTTP); agregar una dependencia de exportación (no es necesaria).
- Estado: implementada.

### CA-021 — Datos de demostración (`seed-demo`)
- Solicita: revisión funcional previa a la presentación escolar.
- Fecha: 2026-12-04
- Qué cambia: `comandos.py` (nuevo comando `seed-demo`, solo desarrollo, idempotente y sin usuarios). No se agregan tablas ni columnas.
- Justificación: una base vacía no permite mostrar el dashboard ni los informes en la presentación.
- Impacto en otros módulos: crea categorías, ubicaciones, artículos y movimientos DEMO usando los servicios reales; no borra ni sobrescribe datos y se detiene si no existe un administrador activo.
- Alternativas descartadas: insertar filas directamente por SQL (saltaría las reglas de inventario e historial); crear un usuario administrador automático (no debe haber credenciales predeterminadas).
- Estado: implementada.

### CA-022 — Rediseño visual integral de la interfaz
- Solicita: rediseño visual completo para presentación escolar.
- Fecha: 2026-12-04
- Qué cambia: `templates/base.html` (shell de administración con sidebar y barra superior); `templates/navegacion.html` (navegación agrupada); `templates/_componentes.html` (macros de encabezado, badges y estados vacíos); `static/css/estilos.css` (identidad visual); `static/js/app.js` (menú móvil); y todas las plantillas de módulos (presentación, sin tocar campos, filtros, mensajes ni enlaces). `templates/articulos/_nav.html` y `templates/catalogos/_nav.html` se mantienen por compatibilidad pero la navegación central vive en `navegacion.html`.
- Justificación: la interfaz actual mezclaba estilos de navbar clásica y tarjetas con sombras fuertes; se busca un panel administrativo consistente, accesible y responsive.
- Impacto en otros módulos: ninguno en datos ni permisos. La autorización sigue en el backend; el sidebar sólo oculta enlaces ya protegidos. Se conservan los textos y enlaces que verifican las pruebas de navegación y sesión.
- Alternativas descartadas: cambiar plantillas por PHP/otro motor (rompería la arquitectura); agregar una librería de componentes externa (dependencia innecesaria); reescribir rutas para el nuevo layout (riesgo funcional sin beneficio visual).
- Estado: implementada.
