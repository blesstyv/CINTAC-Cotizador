from unicodedata import normalize

from cotizador.models import Puerto


class PuertoAmbiguo(ValueError):
    @property
    def errores(self):
        return [str(self)]


def clave_puerto(nombre, pais):
    nombre = normalize("NFC", nombre.strip()).casefold()
    pais = normalize("NFC", pais.strip()).casefold()

    if pais in {"peru", "perú"}:
        pais = "perú"

    if pais == "chile" and nombre in {"valparaiso", "valparaíso"}:
        nombre = "valparaíso"

    return nombre, pais


def buscar_puerto(nombre, pais, catalogo=None):
    clave = clave_puerto(nombre, pais)
    if catalogo is None:
        catalogo = Puerto.objects.all()
    coincidencias = [
        puerto for puerto in catalogo
        if clave_puerto(puerto.nombre, puerto.pais) == clave
    ]
    if len(coincidencias) > 1:
        raise PuertoAmbiguo(
            f"Existen varias coincidencias para {nombre}, {pais}. "
            "Revise el catálogo antes de modificar rutas o tarifas."
        )
    return coincidencias[0] if coincidencias else None


def obtener_o_crear_puerto(nombre, pais):
    puerto = buscar_puerto(nombre, pais)
    if puerto is not None:
        return puerto, False
    return Puerto.objects.get_or_create(nombre=nombre, pais=pais)
