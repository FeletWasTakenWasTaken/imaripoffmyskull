"""Pruebas del módulo de artículos: CRUD, baja lógica, filtros y permisos."""
import pytest

from extensions import db
from helpers_auth import crear_usuario_prueba, iniciar_sesion, texto
from models import Articulo, Categoria, EstadoArticulo, RolCodigo, Ubicacion


@pytest.fixture
def admin(client):
    usuario = crear_usuario_prueba("admin")
    iniciar_sesion(client, "admin")
    return usuario


def _categoria(nombre="Notebooks", activo=True):
    categoria = Categoria(nombre=nombre, activo=activo)
    db.session.add(categoria)
    db.session.commit()
    return categoria


def _ubicacion(nombre="Laboratorio 1", activo=True):
    ubicacion = Ubicacion(nombre=nombre, activo=activo)
    db.session.add(ubicacion)
    db.session.commit()
    return ubicacion


def _articulo(
    categoria,
    ubicacion,
    codigo="LAB-0001",
    nombre="Notebook Lenovo",
    estado=EstadoArticulo.DISPONIBLE,
    cantidad=1,
    stock_minimo=0,
    numero_serie=None,
):
    articulo = Articulo(
        codigo_inventario=codigo,
        nombre=nombre,
        categoria_id=categoria.id,
        ubicacion_id=ubicacion.id,
        estado=estado,
        cantidad=cantidad,
        stock_minimo=stock_minimo,
        numero_serie=numero_serie,
    )
    db.session.add(articulo)
    db.session.commit()
    return articulo


def _datos(categoria, ubicacion, **extra):
    datos = {
        "codigo_inventario": "LAB-0001",
        "nombre": "Notebook Lenovo",
        "descripcion": "Equipo de prueba",
        "marca": "Lenovo",
        "modelo": "T14",
        "numero_serie": "SN-001",
        "categoria_id": categoria.id,
        "ubicacion_id": ubicacion.id,
        "estado": EstadoArticulo.DISPONIBLE,
        "cantidad": "1",
        "stock_minimo": "0",
        "observaciones": "",
    }
    datos.update(extra)
    return datos


def _recargar(modelo, id_):
    db.session.expire_all()
    return db.session.get(modelo, id_)


def _por_codigo(codigo):
    db.session.expire_all()
    return db.session.scalar(db.select(Articulo).filter_by(codigo_inventario=codigo))


# ------------------------------------------------------------------ acceso
def test_articulos_requieren_sesion(client):
    assert client.get("/articulos/").status_code == 302
    assert client.get("/articulos/1").status_code == 302


@pytest.mark.parametrize("rol", RolCodigo.TODOS)
def test_todos_los_roles_pueden_consultar_articulos(client, rol):
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")
    assert client.get("/articulos/").status_code == 200


@pytest.mark.parametrize(
    "rol, permitido",
    [
        (RolCodigo.ADMINISTRADOR, True),
        (RolCodigo.ENCARGADO, True),
        (RolCodigo.TECNICO, False),
        (RolCodigo.CONSULTA, False),
    ],
)
def test_solo_gestion_crea_articulos(client, rol, permitido):
    categoria = _categoria()
    ubicacion = _ubicacion()
    crear_usuario_prueba("usuario", rol)
    iniciar_sesion(client, "usuario")

    respuesta = client.post("/articulos/nuevo", data=_datos(categoria, ubicacion))
    assert respuesta.status_code == (302 if permitido else 403)
    assert (_por_codigo("LAB-0001") is not None) is permitido


# --------------------------------------------------------------- creación
def test_crear_articulo(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()

    respuesta = client.post(
        "/articulos/nuevo", data=_datos(categoria, ubicacion), follow_redirects=True
    )
    assert respuesta.status_code == 200
    assert "creado correctamente" in texto(respuesta)

    articulo = _por_codigo("LAB-0001")
    assert articulo is not None
    assert articulo.nombre == "Notebook Lenovo"
    assert articulo.categoria_id == categoria.id
    assert articulo.ubicacion_id == ubicacion.id
    assert articulo.estado == EstadoArticulo.DISPONIBLE
    assert articulo.cantidad == 1 and articulo.stock_minimo == 0
    assert articulo.fecha_alta is not None


def test_campos_obligatorios(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    datos = _datos(categoria, ubicacion)
    for campo in ("codigo_inventario", "nombre", "categoria_id", "ubicacion_id"):
        datos.pop(campo)

    respuesta = client.post("/articulos/nuevo", data=datos)
    assert respuesta.status_code == 200
    assert "Ingrese el código de inventario" in texto(respuesta)
    assert "Ingrese el nombre del artículo" in texto(respuesta)
    assert db.session.query(Articulo).count() == 0


def test_codigo_duplicado_sin_distinguir_mayusculas(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    _articulo(categoria, ubicacion, codigo="LAB-0001")

    respuesta = client.post(
        "/articulos/nuevo",
        data=_datos(categoria, ubicacion, codigo_inventario=" lab-0001 "),
    )
    assert respuesta.status_code == 200
    assert "código de inventario" in texto(respuesta).lower()
    db.session.expire_all()
    assert db.session.query(Articulo).count() == 1


def test_numero_serie_duplicado(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    _articulo(categoria, ubicacion, codigo="LAB-0001", numero_serie="SN-001")

    respuesta = client.post(
        "/articulos/nuevo",
        data=_datos(categoria, ubicacion, codigo_inventario="LAB-0002", numero_serie="sn-001"),
    )
    assert respuesta.status_code == 200
    assert "número de serie" in texto(respuesta).lower()
    db.session.expire_all()
    assert db.session.query(Articulo).count() == 1


@pytest.mark.parametrize("campo", ["cantidad", "stock_minimo"])
def test_cantidades_negativas(client, admin, campo):
    categoria = _categoria()
    ubicacion = _ubicacion()

    respuesta = client.post(
        "/articulos/nuevo",
        data=_datos(categoria, ubicacion, **{campo: "-1"}),
    )
    assert respuesta.status_code == 200
    assert "mayor o igual a 0" in texto(respuesta)
    db.session.expire_all()
    assert db.session.query(Articulo).count() == 0


def test_cantidad_cero_es_valida(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()

    respuesta = client.post(
        "/articulos/nuevo",
        data=_datos(categoria, ubicacion, cantidad="0"),
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "creado correctamente" in texto(respuesta)
    assert _por_codigo("LAB-0001").cantidad == 0


@pytest.mark.parametrize("campo, valor", [("categoria_id", 9999), ("ubicacion_id", 9999)])
def test_referencias_inexistentes(client, admin, campo, valor):
    categoria = _categoria()
    ubicacion = _ubicacion()

    respuesta = client.post(
        "/articulos/nuevo", data=_datos(categoria, ubicacion, **{campo: valor})
    )
    assert respuesta.status_code == 200
    assert db.session.query(Articulo).count() == 0


@pytest.mark.parametrize("campo", ["categoria_id", "ubicacion_id"])
def test_referencias_inactivas(client, admin, campo):
    categoria = _categoria()
    ubicacion = _ubicacion()
    inactiva = _categoria("Inactiva", activo=False) if campo == "categoria_id" else _ubicacion("Inactiva", activo=False)

    respuesta = client.post(
        "/articulos/nuevo", data=_datos(categoria, ubicacion, **{campo: inactiva.id})
    )
    assert respuesta.status_code == 200
    assert db.session.query(Articulo).count() == 0


# --------------------------------------------------------------- edición
def test_editar_articulo(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion)

    respuesta = client.post(
        f"/articulos/{articulo.id}/editar",
        data=_datos(
            categoria,
            ubicacion,
            nombre="Notebook actualizada",
            cantidad="3",
            stock_minimo="2",
            estado=EstadoArticulo.EN_USO,
        ),
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "actualizado correctamente" in texto(respuesta)

    articulo = _recargar(Articulo, articulo.id)
    assert articulo.nombre == "Notebook actualizada"
    assert articulo.stock_minimo == 2
    # CA-015: cantidad, estado y ubicación no se editan desde el CRUD.
    assert articulo.cantidad == 1
    assert articulo.estado == EstadoArticulo.DISPONIBLE
    assert articulo.ubicacion_id == ubicacion.id


def test_no_editar_articulo_dado_de_baja(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion, estado=EstadoArticulo.DADO_DE_BAJA)

    respuesta = client.post(
        f"/articulos/{articulo.id}/editar",
        data=_datos(categoria, ubicacion, nombre="No debe cambiar"),
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    assert "dado de baja" in texto(respuesta)
    assert _recargar(Articulo, articulo.id).nombre == "Notebook Lenovo"


# --------------------------------------------------------------- baja lógica
def test_eliminar_articulo_es_logico(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion)

    respuesta = client.post(
        f"/articulos/{articulo.id}/eliminar", follow_redirects=True
    )
    assert respuesta.status_code == 200
    assert "dado de baja" in texto(respuesta)

    articulo = _recargar(Articulo, articulo.id)
    assert articulo is not None
    assert articulo.estado == EstadoArticulo.DADO_DE_BAJA

    listado_normal = texto(client.get("/articulos/"))
    assert "LAB-0001" not in listado_normal
    listado_bajas = texto(client.get("/articulos/?estado=dado_de_baja"))
    assert "LAB-0001" in listado_bajas


def test_eliminar_dos_veces_es_idempotente_a_nivel_de_mensaje(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion, estado=EstadoArticulo.DADO_DE_BAJA)

    respuesta = client.post(
        f"/articulos/{articulo.id}/eliminar", follow_redirects=True
    )
    assert respuesta.status_code == 200
    assert "ya está dado de baja" in texto(respuesta)


# --------------------------------------------------------------- detalle
def test_detalle_articulo(client, admin):
    categoria = _categoria()
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion)

    respuesta = client.get(f"/articulos/{articulo.id}")
    assert respuesta.status_code == 200
    cuerpo = texto(respuesta)
    assert "Notebook Lenovo" in cuerpo and "LAB-0001" in cuerpo
    assert "Notebooks" in cuerpo and "Laboratorio 1" in cuerpo


def test_detalle_inexistente_da_404(client, admin):
    assert client.get("/articulos/9999").status_code == 404


# --------------------------------------------------------------- filtros
def test_filtros_combinados_y_bajas_excluidas(client, admin):
    notebooks = _categoria("Notebooks")
    insumos = _categoria("Insumos")
    lab1 = _ubicacion("Laboratorio 1")
    deposito = _ubicacion("Depósito")

    _articulo(notebooks, lab1, codigo="LAB-001", nombre="Notebook Lenovo")
    _articulo(
        insumos, deposito, codigo="LAB-002", nombre="Mouse óptico",
        estado=EstadoArticulo.EN_USO,
    )
    _articulo(
        notebooks, deposito, codigo="LAB-003", nombre="Teclado",
        estado=EstadoArticulo.PRESTADO,
    )
    _articulo(
        notebooks, lab1, codigo="LAB-004", nombre="Notebook vieja",
        estado=EstadoArticulo.DADO_DE_BAJA,
    )

    consulta = (
        "/articulos/?nombre=Notebook&codigo=LAB-001"
        f"&categoria={notebooks.id}&ubicacion={lab1.id}&estado=disponible"
    )
    cuerpo = texto(client.get(consulta))
    assert "LAB-001" in cuerpo
    assert "LAB-002" not in cuerpo
    assert "LAB-003" not in cuerpo
    assert "LAB-004" not in cuerpo

    normal = texto(client.get("/articulos/"))
    assert "LAB-004" not in normal
    bajas = texto(client.get("/articulos/?estado=dado_de_baja"))
    assert "LAB-004" in bajas and "LAB-001" not in bajas


def test_filtro_por_categoria_y_ubicacion(client, admin):
    notebooks = _categoria("Notebooks")
    insumos = _categoria("Insumos")
    lab1 = _ubicacion("Laboratorio 1")
    deposito = _ubicacion("Depósito")
    _articulo(notebooks, lab1, codigo="LAB-001")
    _articulo(insumos, deposito, codigo="LAB-002", nombre="Mouse")

    cuerpo = texto(client.get(f"/articulos/?categoria={notebooks.id}"))
    assert "LAB-001" in cuerpo and "LAB-002" not in cuerpo

    cuerpo = texto(client.get(f"/articulos/?ubicacion={deposito.id}"))
    assert "LAB-002" in cuerpo and "LAB-001" not in cuerpo


# --------------------------------------------------------------- permisos de escritura
@pytest.mark.parametrize("rol", [RolCodigo.TECNICO, RolCodigo.CONSULTA])
def test_roles_de_lectura_no_editan_ni_eliminan(client, rol):
    categoria = _categoria()
    ubicacion = _ubicacion()
    articulo = _articulo(categoria, ubicacion)
    crear_usuario_prueba("lector", rol)
    iniciar_sesion(client, "lector")

    assert client.get(f"/articulos/{articulo.id}/editar").status_code == 403
    assert client.post(f"/articulos/{articulo.id}/editar", data=_datos(categoria, ubicacion)).status_code == 403
    assert client.post(f"/articulos/{articulo.id}/eliminar").status_code == 403
    assert _recargar(Articulo, articulo.id).estado == EstadoArticulo.DISPONIBLE
