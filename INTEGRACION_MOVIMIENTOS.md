# Módulo de movimientos de inventario — instrucciones de integración

Entrega del módulo de movimientos sobre la arquitectura v1.2, sin reemplazarla. Implementa
**CA-008 a CA-015** (detalle y justificación en `CAMBIOS_ARQUITECTURA.md`).
Toda la lógica de negocio vive en `services/movimientos.py`; las rutas sólo orquestan formularios y
delegan. Ninguna operación hace commits intermedios.

## 1. Archivos entregados

```
models/constantes.py        TipoArticulo; TipoMovimiento.RETORNO_REPARACION y CON_ORIGEN
models/articulo.py          tipo_articulo, CHECK de tipo/cantidad/estado, propiedades de lectura
models/movimiento.py        movimiento_origen_id, fecha_esperada_devolucion, CHECK,
                            índice único parcial y triggers de inmutabilidad
models/__init__.py          exporta HistorialInmutableError
services/movimientos.py     todas las operaciones, validaciones y consultas
services/articulos.py       alta con entrada inicial, edición descriptiva y baja delegada
forms/movimientos.py        un formulario por operación
forms/articulos.py          tipo_articulo; edición restringida (CA-015)
routes/movimientos.py       Blueprint `movimientos` (prefijo /movimientos)
routes/articulos.py         integración del alta/edición/baja con el nuevo contrato
templates/movimientos/      lista.html, detalle.html, formulario.html, prestamos.html
templates/articulos/        tipo, estado sólo lectura, enlaces a historial y operaciones
migraciones.py              actualización segura e idempotente de bases SQLite
comandos.py                 nuevo comando `migrate-db`
tests/test_movimientos.py   53 pruebas (servicio, rutas, permisos, integridad y migración)
tests/test_articulos.py     actualizada para CA-015
tests/conftest.py           desmontaje de la BD de pruebas con FK autorreferente
```

No se agregaron dependencias ni tablas: siguen siendo exactamente seis.

## 2. Puesta en marcha

```bash
flask --app app init-db        # instalación nueva
flask --app app migrate-db     # base existente anterior a esta entrega (no borra datos)
flask --app app run --debug
python -m pytest -q
```

`migrate-db` crea una copia en `instance/backups/` antes de tocar nada y puede repetirse: la segunda
ejecución informa `False` en todos los cambios y no altera los datos.

## 3. Endpoints

| Endpoint | URL | Métodos | Acceso |
|---|---|---|---|
| `movimientos.listar` | `/movimientos/` (`q`, `tipo`, `usuario`, `articulo_id`, `desde`, `hasta`, `pagina`) | GET | Administrador, Encargado, Técnico, Consulta/Docente |
| `movimientos.detalle` | `/movimientos/<id>` | GET | Todos |
| `movimientos.prestamos` | `/movimientos/prestamos` (`estado=pendientes\|vencidos\|devueltos`, `q`) | GET | Todos |
| `movimientos.entrada` | `/movimientos/entrada` | GET, POST | Administrador, Encargado |
| `movimientos.salida` | `/movimientos/salida` | GET, POST | Administrador, Encargado |
| `movimientos.prestamo` | `/movimientos/prestamo` | GET, POST | Administrador, Encargado |
| `movimientos.devolucion` | `/movimientos/devolucion` (`?prestamo_id=`) | GET, POST | Administrador, Encargado |
| `movimientos.traslado` | `/movimientos/traslado` | GET, POST | Administrador, Encargado |
| `movimientos.reparacion` | `/movimientos/reparacion` | GET, POST | Administrador, Encargado, Técnico |
| `movimientos.retorno_reparacion` | `/movimientos/retorno-reparacion` (`?reparacion_id=`) | GET, POST | Administrador, Encargado, Técnico |
| `movimientos.baja` | `/movimientos/baja` | GET, POST | Administrador, Encargado |

Cualquier rol no autorizado recibe **403**; sin sesión se redirige a `auth.login` con `?next=`.
La autorización se aplica en el servidor con `@roles_requeridos(...)`; los botones de la UI sólo
ocultan lo que el servidor ya bloquea.

Los formularios aceptan `?articulo_id=<id>` (y `?prestamo_id=` / `?reparacion_id=`) para
preseleccionar el registro desde el detalle de un artículo o de un préstamo.

## 4. API del servicio

Todas las funciones reciben el actor (`usuario`) salvo las consultas. `confirmar=True` confirma la
transacción; con `confirmar=False` el llamador controla el commit (lo usa `crear_articulo`). En error
de negocio lanzan `ErrorMovimiento` (mensaje en español) y la transacción se revierte.

```python
# Operaciones (devuelven el Movimiento creado)
registrar_entrada(articulo, usuario, cantidad, fecha=None, observaciones=None,
                  responsable=None, confirmar=True)
registrar_salida(articulo, usuario, cantidad, fecha=None, observaciones=None,
                 responsable=None, confirmar=True)
registrar_prestamo(articulo, usuario, responsable, fecha=None,
                   fecha_esperada_devolucion=None, observaciones=None, confirmar=True)
registrar_devolucion(prestamo, usuario, fecha=None, responsable=None,
                     observaciones=None, confirmar=True)
registrar_traslado(articulo, ubicacion_destino, usuario, cantidad, fecha=None,
                   observaciones=None, responsable=None, ubicacion_origen=None,
                   confirmar=True)
registrar_reparacion(articulo, usuario, fecha=None, observaciones=None,
                     responsable=None, confirmar=True)
registrar_retorno_reparacion(reparacion, usuario, fecha=None,
                             resultado=EstadoArticulo.DISPONIBLE,
                             observaciones=None, responsable=None, confirmar=True)
registrar_baja(articulo, usuario, cantidad=None, fecha=None, motivo=None,
               confirmar=True)

# Consultas
consultar_movimientos(q="", tipo="", usuario_id=None, articulo_id=None,
                      desde=None, hasta=None)          # Select ordenado
consultar_prestamos(estado="pendientes", q="")         # pendientes | vencidos | devueltos
prestamos_pendientes() / reparaciones_pendientes()
prestamo_pendiente_de(articulo_id) / reparacion_pendiente_de(articulo_id)
obtener_prestamo(id) / obtener_reparacion(id)          # lanzan ErrorMovimiento si no existen
listar_articulos_para_movimiento() / listar_ubicaciones_activas() / listar_usuarios()
```

`services/articulos.py`:

```python
crear_articulo(..., tipo_articulo=TipoArticulo.EQUIPO, cantidad=1, ..., usuario=None)
actualizar_articulo(..., stock_minimo, ...)   # ignora cantidad, estado, ubicación y tipo
eliminar_logicamente(articulo, usuario, motivo=None)  # delega en registrar_baja
```

## 5. Reglas de negocio

### Tipo de artículo (CA-009)

| Tipo | Cantidad | Estados permitidos | Operaciones |
|---|---|---|---|
| `equipo` | 1 operativo; 0 sólo en `fuera_de_servicio` o `dado_de_baja` | cualquiera | todas |
| `consumible` | lote, ≥ 0 | nunca `prestado` ni `en_reparacion` | entrada, salida, traslado, baja |

### Transiciones por operación

| Operación | Precondición | Efecto en el artículo | Movimiento |
|---|---|---|---|
| Entrada | no estar dado de baja; equipo con cantidad 0 y cantidad de movimiento 1 | equipo: cantidad 1, `disponible`; consumible: suma y `disponible` | `entrada`, cantidad indicada, destino = ubicación actual |
| Salida | equipo `disponible` con cantidad 1; consumible con stock suficiente | equipo: cantidad 0, `fuera_de_servicio`; consumible: resta; si llega a 0 queda `fuera_de_servicio` (nunca `dado_de_baja`) | `salida`, origen = ubicación actual |
| Préstamo | equipo `disponible`, cantidad 1, sin otro préstamo pendiente, responsable y fecha esperada válidos | `prestado` (la cantidad sigue en 1) | `prestamo`, 1, `fecha_esperada_devolucion` obligatoria |
| Devolución | préstamo existente, sin cierre previo, fecha ≥ préstamo, equipo `prestado` | `disponible` | `devolucion`, 1, `movimiento_origen_id` = préstamo |
| Traslado | artículo no dado de baja, ubicaciones activas y distintas; en equipo cantidad 1; si se indica origen debe coincidir con la actual | equipo: cambia `ubicacion_id`; consumible total: cambia `ubicacion_id`; consumible parcial: resta origen y crea lote nuevo en destino | `traslado`, origen/destino, cantidad |
| Reparación | equipo `disponible`, cantidad 1, sin préstamo pendiente | `en_reparacion` | `reparacion`, 1 |
| Retorno de reparación | reparación existente y abierta, fecha ≥ origen, equipo `en_reparacion` | `disponible` o `fuera_de_servicio` según resultado | `retorno_reparacion`, 1, `movimiento_origen_id` = reparación |
| Baja | no estar ya dado de baja; equipo no prestado ni en reparación; consumible con stock suficiente | equipo: cantidad 0 y `dado_de_baja`; consumible: resta; sólo pasa a `dado_de_baja` si el stock llega a 0 | `baja`, cantidad afectada, motivo en observaciones |

Notas:

- **Equipo dado de baja:** la cantidad pasa a 0 y el estado a `dado_de_baja`; el registro y su historial
  se conservan (baja lógica).
- **Consumible sin stock:** una salida total deja el artículo en `fuera_de_servicio`, no en
  `dado_de_baja`. Una entrada posterior lo devuelve a `disponible`.
- **Baja parcial de consumible:** reduce la cantidad y mantiene `disponible` mientras quede stock; el
  artículo sólo se marca `dado_de_baja` cuando se da de baja el resto.
- **Traslado parcial (CA-013):** crea un `Articulo` nuevo en el destino con código `<código>-T<n>`
  (único), misma categoría y datos descriptivos, `cantidad` trasladada y estado `disponible`. El
  movimiento queda asociado al lote de origen y sus observaciones indican el código generado.
- **Fechas:** se normalizan a UTC. Los formularios envían `date`; la comparación de cierre se hace por
  día. Las listas muestran la fecha en UTC.

## 6. Transacciones y concurrencia (CA-010)

- Artículo y movimiento se escriben en la misma transacción; no hay `commit` intermedio.
- Cada transición se aplica con `UPDATE articulos SET ... WHERE id = ? AND <guardas>` y se comprueba
  `rowcount == 1`. Si otra petición cambió el estado o la cantidad, la guarda no encuentra la fila y
  se lanza `ErrorMovimiento`; el movimiento no se inserta y la transacción se revierte.
- SQLite no implementa bloqueo por filas: `with_for_update()` se ignora. SQLite serializa las
  escrituras, y las guardas cubren el caso de dos lecturas concurrentes. En PostgreSQL conviene
  añadir `SELECT ... FOR UPDATE` además de las guardas.
- Los errores de integridad de SQLAlchemy se traducen a un mensaje de negocio y se revierte la
  transacción; nunca queda stock modificado sin movimiento.

## 7. Historial inmutable (CA-011)

Tres capas:

1. El servicio no expone funciones de edición ni borrado.
2. Eventos del mapper (`before_update` / `before_delete`) lanzan `HistorialInmutableError` con mensaje
   legible.
3. Triggers SQLite `trg_movimientos_inmutable_update` / `_delete` abortan `UPDATE` y `DELETE` directos.

Las correcciones se registran con un movimiento nuevo. Los triggers se crean con `db.create_all()` y
la migración los agrega a bases existentes.

## 8. Migración (sin Flask-Migrate)

`flask --app app migrate-db` ejecuta `migraciones.migrar_base()`:

1. Copia el archivo SQLite a `instance/backups/<nombre>-AAAAMMDD-HHMMSS.db`.
2. `ALTER TABLE articulos ADD COLUMN tipo_articulo` (default `'equipo'`) y backfill:
   `cantidad = 1` → `equipo`; cualquier otra cantidad → `consumible`.
3. `ALTER TABLE movimientos ADD COLUMN movimiento_origen_id` y `fecha_esperada_devolucion`.
4. Rellena `fecha_esperada_devolucion` de préstamos históricos con `fecha + 7 días`.
5. Vincula devoluciones/retornos históricos sin origen con el préstamo/reparación abierto más reciente
   del mismo artículo; si no puede, aborta sin confirmar.
6. Reconstruye `movimientos` **sólo** si su CHECK no admite `retorno_reparacion`: crea la tabla nueva,
   copia todas las filas, verifica el conteo y recién entonces reemplaza la vieja.
7. Crea índices (incluido el único parcial de `movimiento_origen_id`) y triggers.
8. Ejecuta `PRAGMA foreign_key_check` e `integrity_check` antes de confirmar.

Es idempotente. No usa `drop_all` ni `reset-db`. Si la base es en memoria o el motor no es SQLite con
archivo, el comando falla explícitamente.

## 9. Interfaz

- `templates/movimientos/lista.html`: historial con filtros por artículo, tipo, usuario y rango de
  fechas, paginación y accesos a cada operación según rol.
- `templates/movimientos/detalle.html`: datos completos, estado anterior/nuevo, ubicaciones,
  relación origen/cierre y botones para devolver o cerrar la reparación si están pendientes.
- `templates/movimientos/formulario.html`: formulario común con ayudas por campo y aviso cuando no hay
  registros disponibles para la operación.
- `templates/movimientos/prestamos.html`: pestañas Pendientes / Vencidos / Devueltos con búsqueda.
- Artículos: el detalle enlaza al historial y a las operaciones; el listado muestra el tipo y un botón
  "Historial"; el formulario de edición muestra cantidad/estado/ubicación/tipo deshabilitados.
- Navegación: `templates/articulos/_nav.html` es el parcial central (Inicio, Artículos, Categorías,
  Ubicaciones, Movimientos, Préstamos y Usuarios sólo para Administrador). Lo incluyen
  `templates/auth/layout.html`, la portada y las plantillas que redefinen `nav_modulos`
  (CA-016). No hay enlaces duplicados.

## 10. Pruebas

`tests/test_movimientos.py` (53 pruebas) cubre:

- Cada operación: caso exitoso, transiciones de estado/cantidad y errores (stock, tipo, estado,
  duplicados, fechas, ubicaciones, artículo dado de baja).
- Alta con entrada inicial, entrada duplicada de equipo, rollback si falla el movimiento inicial.
- Relación préstamo→devolución y reparación→retorno, cierres duplicados y orígenes inexistentes.
- Traslado total/parcial de consumibles, lote generado y código único en observaciones.
- Inmutabilidad por ORM y por SQL directo (UPDATE y DELETE).
- Guardas condicionales de concurrencia (estado y cantidad desactualizados).
- Permisos por rol en las 8 operaciones y consultas abiertas a los 4 roles.
- Flujos HTTP de préstamo/devolución y traslado parcial, filtros del historial y préstamos
  pendientes/vencidos/devueltos.
- Migración desde un esquema viejo: preserva filas, agrega columnas, clasifica el lote y acepta
  `retorno_reparacion`.

Resultado de la suite completa en esta entrega:

```
250 passed, 23 warnings in 294.27s (0:04:54)
```

(214 previas + 36 nuevas de navegación, configuración y calidad; las advertencias son de
WTForms por `choices` como tuplas.)

## 11. Prueba manual sugerida

1. `flask --app app migrate-db` sobre una copia de la base real; confirmar el respaldo y que
   `usuarios`, `roles` y el resto de conteos no cambian.
2. Iniciar sesión como Administrador y crear un equipo con cantidad inicial 1. Verificar que el
   detalle muestra el tipo y que el historial tiene una `entrada` inicial.
3. Crear un consumible con cantidad 10; registrar salida de 3; comprobar 7 y estado `disponible`.
4. Prestar el equipo con fecha esperada; comprobar que aparece en `/movimientos/prestamos` como
   pendiente. Registrar la devolución y verificar que el préstamo queda "Devuelto" y el equipo
   `disponible`.
5. Trasladar 4 unidades del consumible a otra ubicación; comprobar que el origen queda con 6 y que
   aparece un lote nuevo con 4 en el destino.
6. Enviar el equipo a reparación y registrar el retorno con resultado "Disponible". Repetir el retorno:
   debe rechazarse.
7. Intentar editar cantidad/estado desde el CRUD de artículos: los campos están deshabilitados y el
   servicio ignora cualquier valor enviado.
8. Dar de baja parcialmente el consumible (2 unidades): sigue disponible con 8. Dar de baja el resto:
   queda `dado_de_baja` con 0.
9. Intentar `UPDATE`/`DELETE` de un movimiento por SQL directo: SQLite lo aborta.
10. Entrar con Técnico: puede reparación/retorno y consultar historial; entrada/salida/baja dan 403.
    Entrar con Consulta/Docente: sólo consulta.

## 12. Limitaciones conocidas

- **Concurrencia SQLite:** no hay bloqueo por filas; las guardas condicionales cubren las carreras
  lógicas, pero no sustituyen un aislamiento serializable en un motor multiusuario. Documentado en
  CA-010.
- **Traslado parcial:** crea un artículo nuevo. El listado muestra dos registros (origen y lote
  creado); no existe una vista agregada por ubicación porque el contrato no contempla una tabla de
  existencias. El código del lote se genera con sufijo `-T<n>`; si se agotan 999 intentos, la
  operación falla pidiendo renombrar el lote de origen.
- **Fechas:** se almacenan en UTC; la UI no convierte a zona local. La comparación de vencimiento usa
  el día UTC.
- **Edición de artículos:** sólo datos descriptivos (código, nombre, descripción, marca, modelo, serie,
  categoría, stock mínimo, observaciones). Cambiar tipo, cantidad, estado o ubicación requiere un
  movimiento; no hay operación de "corrección" o "ajuste" porque el contrato no la define.
- **Sin dashboard ni reportes estadísticos:** fuera del alcance de esta entrega.
- **Migración:** sólo SQLite con archivo. Requiere que los cierres históricos puedan vincularse a un
  origen coherente; si no, aborta sin modificar la base (el respaldo queda disponible).
- **Equipo en `en_uso`:** el estado existe en el catálogo, pero ninguna operación de este módulo lo
  produce; se conserva por compatibilidad con datos previos (CA-018). En la interfaz se marca como
  «sólo registros históricos».
- **Salida vs. baja:** `salida` retira existencias y deja el registro `fuera_de_servicio` (puede
  reingresar con una `entrada`); `baja` es definitiva y deja el registro `dado_de_baja`. La interfaz
  de cada operación lo aclara; no son intercambiables (CA-018).
