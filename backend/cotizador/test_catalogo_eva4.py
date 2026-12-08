from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase

from .models import Puerto, Ruta, Tarifa, TiempoTransito, TipoContenedor
from .services.identidad_puertos import buscar_puerto


class CatalogoEVA4Tests(TestCase):
    def test_completar_catalogo_conserva_configuracion_y_es_idempotente(self):
        origen = Puerto.objects.create(nombre="Shanghai", pais="China")
        destino = Puerto.objects.create(nombre="Valparaíso", pais="Chile")
        ruta = Ruta.objects.create(
            puerto_origen=origen, puerto_destino=destino, tipo_ruta="Directo",
        )
        tarifa = Tarifa.objects.create(
            ruta=ruta, tipo_contenedor="20", valor_minimo=Decimal("1200"),
            valor_maximo=Decimal("1300"), fuente="Prueba sintetica",
        )
        transito = TiempoTransito.objects.create(ruta=ruta, dias_minimos=20, dias_maximos=22)
        contenedor = TipoContenedor.objects.create(
            codigo="20", nombre="Prueba capacidad", capacidad_tn=Decimal("22"), activo=False,
        )

        for _ in range(2):
            call_command("cargar_datos", solo_faltantes=True, verbosity=0)
            self.assertEqual(Ruta.objects.count(), 16)
            self.assertEqual(Puerto.objects.count(), 10)
            self.assertEqual(Tarifa.objects.count(), 32)
            self.assertEqual(TiempoTransito.objects.count(), 16)

        tarifa.refresh_from_db()
        transito.refresh_from_db()
        contenedor.refresh_from_db()
        ruta.refresh_from_db()
        self.assertEqual(tarifa.valor_minimo, Decimal("1200"))
        self.assertEqual(tarifa.valor_maximo, Decimal("1300"))
        self.assertEqual(transito.dias_minimos, 20)
        self.assertEqual(contenedor.capacidad_tn, Decimal("22"))
        self.assertFalse(contenedor.activo)
        self.assertEqual(contenedor.nombre, "Prueba capacidad")
        self.assertEqual(ruta.tipo_ruta, "Directo")
        self.assertEqual(buscar_puerto("Valparaiso", "Chile").pk, destino.pk)

        call_command("incorporar_rutas_callao", verbosity=0)
        self.assertEqual(Ruta.objects.count(), 18)
        self.assertEqual(Puerto.objects.count(), 11)
        self.assertEqual(Tarifa.objects.count(), 36)
