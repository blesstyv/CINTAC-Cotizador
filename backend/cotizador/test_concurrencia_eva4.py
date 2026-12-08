from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import Cotizacion, DetalleCotizacionContenedor, Puerto, Ruta, Tarifa, TipoContenedor


class ConcurrenciaEVA4Tests(TransactionTestCase):
    def test_tres_usuarios_cotizan_simultaneamente(self):
        if connection.vendor != "postgresql":
            self.skipTest("La prueba de concurrencia requiere PostgreSQL.")

        origen = Puerto.objects.create(nombre="Puerto concurrente Chile", pais="Chile")
        destino = Puerto.objects.create(nombre="Puerto concurrente Peru", pais="Peru")
        ruta = Ruta.objects.create(puerto_origen=origen, puerto_destino=destino, tipo_ruta="Directo")
        for codigo, capacidad, tarifa in (("20", "23", "900"), ("40", "25", "970")):
            TipoContenedor.objects.create(codigo=codigo, nombre=f"Contenedor {codigo}", capacidad_tn=Decimal(capacidad))
            Tarifa.objects.create(
                ruta=ruta, tipo_contenedor=codigo,
                valor_minimo=Decimal(tarifa), valor_maximo=Decimal(tarifa),
                fuente="Prueba sintetica de concurrencia",
            )

        credenciales = []
        for indice in range(3):
            usuario = get_user_model().objects.create_user(username=f"concurrente_{indice}")
            perfil = usuario.perfil_cintac
            perfil.autorizado = True
            perfil.save()
            credenciales.append((usuario.pk, Token.objects.create(user=usuario).key))

        barrera = Barrier(3, timeout=20)
        ruta_id = ruta.pk

        def cotizar(credencial):
            usuario_id, token = credencial
            close_old_connections()
            try:
                cliente = APIClient()
                cliente.credentials(HTTP_AUTHORIZATION=f"Token {token}")
                barrera.wait()
                respuesta = cliente.post("/api/cotizar/", {
                    "ruta_id": ruta_id,
                    "peso_carga": "47",
                    "unidad_peso": "tn",
                    "tipo_contenedor": "MX",
                    "incluir_mixta": True,
                }, format="json")
                return usuario_id, respuesta.status_code, respuesta.data
            finally:
                connections.close_all()

        with patch("cotizador.views.obtener_tipo_cambio", return_value={
            "valor": Decimal("950"), "fecha": timezone.localdate(),
            "fuente": "Prueba sintetica", "modo": "en_linea",
        }):
            with ThreadPoolExecutor(max_workers=3) as ejecutor:
                resultados = list(ejecutor.map(cotizar, credenciales))

        referencias = set()
        for usuario_id, codigo, datos in resultados:
            self.assertEqual(codigo, 200, datos)
            referencia = datos["historialId"]
            referencias.add(referencia)
            cotizacion = Cotizacion.objects.get(pk=referencia)
            self.assertEqual(cotizacion.usuario_id, usuario_id)
            self.assertEqual(cotizacion.total_min, Decimal("1870"))
            self.assertEqual(cotizacion.tipo_operacion, "EXPORTACION")
            self.assertEqual(
                list(cotizacion.detalle_contenedores.values_list("tipo_contenedor", "cantidad")),
                [("20", 1), ("40", 1)],
            )

        self.assertEqual(len(referencias), 3)
        self.assertEqual(Cotizacion.objects.count(), 3)
        self.assertEqual(DetalleCotizacionContenedor.objects.count(), 6)
