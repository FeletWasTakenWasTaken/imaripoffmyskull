"""Constantes oficiales del dominio. Se guardan en BD como texto sin tildes
(códigos estables); las etiquetas son solo para mostrar en pantalla."""


class RolCodigo:
    ADMINISTRADOR = "administrador"
    ENCARGADO = "encargado_laboratorio"
    TECNICO = "tecnico"
    CONSULTA = "consulta_docente"
    TODOS = (ADMINISTRADOR, ENCARGADO, TECNICO, CONSULTA)


# (codigo, nombre visible, descripción) -> usado por comandos.sembrar_roles()
ROLES_INICIALES = (
    (RolCodigo.ADMINISTRADOR, "Administrador",
     "Acceso completo y gestión de usuarios."),
    (RolCodigo.ENCARGADO, "Encargado de laboratorio",
     "Gestión del inventario y de los movimientos."),
    (RolCodigo.TECNICO, "Técnico",
     "Diagnósticos y reparaciones."),
    (RolCodigo.CONSULTA, "Consulta / Docente",
     "Solo lectura."),
)


class EstadoArticulo:
    DISPONIBLE = "disponible"
    EN_USO = "en_uso"
    PRESTADO = "prestado"
    EN_REPARACION = "en_reparacion"
    FUERA_DE_SERVICIO = "fuera_de_servicio"
    DADO_DE_BAJA = "dado_de_baja"

    ETIQUETAS = {
        DISPONIBLE: "Disponible",
        EN_USO: "En uso",
        PRESTADO: "Prestado",
        EN_REPARACION: "En reparación",
        FUERA_DE_SERVICIO: "Fuera de servicio",
        DADO_DE_BAJA: "Dado de baja",
    }
    VALORES = tuple(ETIQUETAS)
    CHOICES = tuple(ETIQUETAS.items())  # directo para SelectField de WTForms


class TipoMovimiento:
    ENTRADA = "entrada"
    SALIDA = "salida"
    PRESTAMO = "prestamo"
    DEVOLUCION = "devolucion"
    TRASLADO = "traslado"
    REPARACION = "reparacion"
    BAJA = "baja"

    ETIQUETAS = {
        ENTRADA: "Entrada",
        SALIDA: "Salida",
        PRESTAMO: "Préstamo",
        DEVOLUCION: "Devolución",
        TRASLADO: "Traslado",
        REPARACION: "Reparación",
        BAJA: "Baja",
    }
    VALORES = tuple(ETIQUETAS)
    CHOICES = tuple(ETIQUETAS.items())


def sql_en(columna, valores):
    """Genera `columna IN ('a', 'b')` para CheckConstraint."""
    return f"{columna} IN ({', '.join(repr(v) for v in valores)})"
