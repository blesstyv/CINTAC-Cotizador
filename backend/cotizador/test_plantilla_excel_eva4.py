from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook
from rest_framework.test import APIClient

from .models import Puerto, Ruta, Tarifa
from .services.importador_datos import COLUMNAS_INTERNACIONALES, NOMBRE_HOJA, validar_archivo_excel
from .test_eva3_seguridad_datos import BaseEva3, _cliente


class PlantillaExcelEVA4Tests(BaseEva3):
    url = "/api/administracion/plantilla-excel/"

    def test_permisos_de_descarga(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        self.assertEqual(_cliente(self.usuario).get(self.url).status_code, 403)
        self.assertEqual(_cliente(self.encargado).get(self.url).status_code, 200)
        self.assertEqual(_cliente(self.administrador).get(self.url).status_code, 200)

    def test_plantilla_vacia_compatible_con_importador(self):
        antes = (Puerto.objects.count(), Ruta.objects.count(), Tarifa.objects.count())
        respuesta = _cliente(self.administrador).get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Cache-Control"], "no-store")
        self.assertIn("CINTAC_Plantilla_Rutas.xlsx", respuesta["Content-Disposition"])
        libro = load_workbook(BytesIO(respuesta.content))
        hoja = libro[NOMBRE_HOJA]
        self.assertEqual([celda.value for celda in hoja[1]], COLUMNAS_INTERNACIONALES)
        self.assertEqual(hoja.max_row, 1)
        self.assertIn("Instrucciones", libro.sheetnames)
        hoja.append([
            "San Antonio|Callao", "San Antonio", "Chile", "Callao", "Perú",
            "Directo", 900, 900, 970, 970, 3, 5, "Prueba sintetica",
        ])
        with TemporaryDirectory() as temporal:
            archivo = Path(temporal) / "plantilla.xlsx"
            libro.save(archivo)
            libro.close()
            filas = validar_archivo_excel(archivo)
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0].pais_destino, "Perú")
        self.assertEqual((Puerto.objects.count(), Ruta.objects.count(), Tarifa.objects.count()), antes)
