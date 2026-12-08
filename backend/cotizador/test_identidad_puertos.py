from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Puerto, Ruta, Tarifa
from .services.datos_maestros import comparar_con_estado_actual
from .services.identidad_puertos import PuertoAmbiguo, buscar_puerto
from .services.importador_datos import FilaTarifa, aplicar_importacion


class IdentidadPuertosTests(TestCase):
    def setUp(self):
        self.san_antonio = Puerto.objects.create(nombre="San Antonio", pais="Chile")
        self.valparaiso = Puerto.objects.create(nombre="Valparaiso", pais="Chile")
        self.callao = Puerto.objects.create(nombre="Callao", pais="Peru")
        usuario = get_user_model().objects.create_user(username="admin_identidad")
        perfil = usuario.perfil_cintac
        perfil.rol = "ADMINISTRADOR"
        perfil.autorizado = True
        perfil.puede_gestionar_datos = True
        perfil.save()
        self.client = APIClient()
        self.client.force_authenticate(user=usuario)

    def fila(self, pais="Perú", tarifa="900"):
        return FilaTarifa(
            numero_fila=2, clave="Valparaíso|Callao", origen="Valparaíso",
            pais_origen="Chile", destino="Callao", pais_destino=pais,
            tipo_ruta="Directo", tarifa20_min=Decimal(tarifa),
            tarifa20_max=Decimal(tarifa), tarifa40_min=Decimal("970"),
            tarifa40_max=Decimal("970"), transito_min=3, transito_max=5,
            fuente="Prueba sintetica",
        )

    def payload(self):
        return {
            "origen": "Valparaíso", "pais_origen": "Chile",
            "destino": "Callao", "pais_destino": "Perú", "tipo_ruta": "Directo",
            "tarifa20_min": "900", "tarifa20_max": "900",
            "tarifa40_min": "970", "tarifa40_max": "970",
            "transito_min": 3, "transito_max": 5,
        }

    def test_manual_reutiliza_alias_y_rechaza_ruta_repetida(self):
        respuesta = self.client.post("/api/administracion/rutas/", self.payload(), format="json")
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(Puerto.objects.count(), 3)
        ruta = Ruta.objects.get()
        self.assertEqual(ruta.puerto_origen_id, self.valparaiso.pk)
        self.assertEqual(ruta.puerto_destino_id, self.callao.pk)
        datos = dict(self.payload(), origen="Valparaiso", pais_destino="Peru")
        respuesta = self.client.post("/api/administracion/rutas/", datos, format="json")
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(Ruta.objects.count(), 1)

    def test_excel_y_vista_previa_reutilizan_alias(self):
        aplicar_importacion([self.fila("Peru")])
        fila = self.fila("Perú", "910")
        _, resumen = comparar_con_estado_actual([fila])
        self.assertEqual(resumen["modificadas"], 1)
        self.assertEqual(resumen["nuevas"], 0)
        aplicar_importacion([fila])
        self.assertEqual(Puerto.objects.count(), 3)
        self.assertEqual(Ruta.objects.count(), 1)
        self.assertEqual(Tarifa.objects.get(tipo_contenedor="20").valor_minimo, Decimal("910"))

    def test_puertos_homonimos_en_paises_distintos_no_se_fusionan(self):
        otro = Puerto.objects.create(nombre="Callao", pais="Chile")
        self.assertEqual(buscar_puerto("Callao", "Chile"), otro)
        self.assertEqual(buscar_puerto("Callao", "Perú"), self.callao)

    def test_ambiguedad_preexistente_no_modifica_catalogo(self):
        Puerto.objects.create(nombre="Callao", pais="Perú")
        with self.assertRaises(PuertoAmbiguo):
            comparar_con_estado_actual([self.fila()])
        with self.assertRaises(PuertoAmbiguo):
            aplicar_importacion([self.fila()])
        respuesta = self.client.post("/api/administracion/rutas/", self.payload(), format="json")
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(Puerto.objects.count(), 4)
        self.assertFalse(Ruta.objects.exists())

    def test_bootstrap_reutiliza_callao_sin_tilde(self):
        call_command("incorporar_rutas_callao", verbosity=0)
        call_command("incorporar_rutas_callao", verbosity=0)
        self.assertEqual(Puerto.objects.count(), 3)
        self.assertEqual(Ruta.objects.filter(puerto_destino=self.callao).count(), 2)

    def test_bootstrap_ambiguo_no_escribe(self):
        Puerto.objects.create(nombre="Callao", pais="Perú")
        with self.assertRaises(CommandError):
            call_command("incorporar_rutas_callao", verbosity=0)
        self.assertFalse(Ruta.objects.exists())
