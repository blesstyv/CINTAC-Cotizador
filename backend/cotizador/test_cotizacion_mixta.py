import csv
import io
import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Cotizacion, DetalleCotizacionContenedor
from .tests import BaseCotizadorTestCase


class CotizacionMixtaAPITests(BaseCotizadorTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for tarifa, monto in ((cls.tarifa_20, "900"), (cls.tarifa_40, "970")):
            tarifa.valor_minimo = Decimal(monto)
            tarifa.valor_maximo = Decimal(monto)
            tarifa.save()

    def payload(self, **extra):
        return {
            "ruta_id": self.ruta.pk, "peso_carga": "47", "unidad_peso": "tn",
            **extra,
        }

    def cotizar(self, **extra):
        with patch("cotizador.views.obtener_tipo_cambio", return_value={
            "valor": Decimal("950"), "fecha": timezone.localdate(),
            "fuente": "Prueba sintetica", "modo": "en_linea",
        }):
            return self.client.post("/api/cotizar/", self.payload(**extra), format="json")

    def test_opcion_mixta_y_compatibilidad(self):
        antigua = self.client.post("/api/opciones-contenedores/", self.payload(), format="json")
        self.assertEqual(antigua.status_code, 200)
        self.assertEqual({o["codigo"] for o in antigua.data["opciones"]}, {"20", "40"})
        respuesta = self.client.post(
            "/api/opciones-contenedores/", self.payload(incluir_mixta=True), format="json"
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["sugerida"], "MX")
        mixta = next(o for o in respuesta.data["opciones"] if o["codigo"] == "MX")
        self.assertEqual(mixta["cantidad"], 2)
        self.assertEqual(Decimal(mixta["totalMin"]), Decimal("1870"))
        self.assertEqual(Decimal(mixta["capacidadTotalTN"]), Decimal("48"))

    def test_cotizacion_mixta_guarda_detalles_y_costos(self):
        respuesta = self.cotizar(tipo_contenedor="MX", flete_local="150", gastos_puerto="80",
                                  valor_carga="1000")
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        cot = Cotizacion.objects.get(pk=respuesta.data["historialId"])
        self.assertEqual(cot.tipo_contenedor, "MX")
        self.assertEqual(cot.total_min, Decimal("1870"))
        self.assertEqual(cot.total_final_min, Decimal("3100"))
        self.assertEqual(cot.total_final_min_clp, Decimal("2945000"))
        self.assertEqual(list(cot.detalle_contenedores.values_list("tipo_contenedor", "cantidad")),
                         [("20", 1), ("40", 1)])
        self.assertIsNone(respuesta.data["tarifaMin"])

    def test_individual_guarda_un_detalle(self):
        respuesta = self.cotizar(tipo_contenedor="40")
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        cot = Cotizacion.objects.get(pk=respuesta.data["historialId"])
        self.assertEqual(cot.detalle_contenedores.get().cantidad, 2)

    def test_sin_tarifa_o_tipo_activo_no_hay_mixta(self):
        self.tarifa_40.delete()
        respuesta = self.client.post("/api/opciones-contenedores/",
                                     self.payload(incluir_mixta=True), format="json")
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn("MX", {o["codigo"] for o in respuesta.data["opciones"]})
        self.assertEqual(self.cotizar(tipo_contenedor="MX").status_code, 400)
        self.assertFalse(Cotizacion.objects.exists())

    def test_historial_csv_y_snapshot(self):
        respuesta = self.cotizar(tipo_contenedor="MX")
        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        pk = respuesta.data["historialId"]
        self.tarifa_20.valor_minimo = self.tarifa_20.valor_maximo = Decimal("1100")
        self.tarifa_20.save()
        historial = self.client.get(f"/api/historial/{pk}/")
        self.assertEqual(historial.status_code, 200)
        cot = historial.data["cotizacion"]
        self.assertEqual(Decimal(cot["detalleContenedores"][0]["tarifaMin"]), Decimal("900"))
        self.assertEqual(Decimal(cot["capacidadTotalTN"]), Decimal("48"))
        exportacion = self.client.get("/api/historial/exportar/?contenedor=MX")
        self.assertEqual(exportacion.status_code, 200)
        filas = list(csv.DictReader(io.StringIO(exportacion.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["ID"], str(pk))
        self.assertEqual(len(json.loads(filas[0]["Detalle contenedores mixtos"])), 2)

    def test_fallo_detalle_revierte_cotizacion(self):
        with patch.object(DetalleCotizacionContenedor.objects, "bulk_create",
                          side_effect=RuntimeError("fallo sintetico")) as guardar:
            respuesta = self.cotizar(tipo_contenedor="MX")

        guardar.assert_called_once()
        self.assertEqual(respuesta.status_code, 500)
        self.assertEqual(respuesta.data, {
            "detail": "Ocurrió un error interno. La operación no se completó.",
        })
        self.assertFalse(Cotizacion.objects.exists())
        self.assertFalse(DetalleCotizacionContenedor.objects.exists())

    def test_usuario_ajeno_no_ve_detalle(self):
        respuesta = self.cotizar(tipo_contenedor="MX")
        self.assertEqual(respuesta.status_code, 200)
        otro = get_user_model().objects.create_user(username="usuario_ajeno_mixta")
        perfil = otro.perfil_cintac
        perfil.autorizado = True
        perfil.save()
        cliente = APIClient()
        cliente.force_authenticate(user=otro)
        self.assertEqual(cliente.get(f"/api/historial/{respuesta.data['historialId']}/").status_code, 404)
