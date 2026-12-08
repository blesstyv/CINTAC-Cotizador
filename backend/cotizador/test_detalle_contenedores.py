from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from .models import Cotizacion, DetalleCotizacionContenedor


DATOS = {
    "origen": "Puerto prueba Chile",
    "pais_origen": "Chile",
    "destino": "Puerto prueba exterior",
    "pais_destino": "Peru",
    "tipo_operacion": "EXPORTACION",
    "tipo_ruta": "Directo",
    "peso_kg": Decimal("24000"),
    "peso_tn": Decimal("24"),
    "tipo_contenedor": "40",
    "nombre_contenedor": "Contenedor 40 pies",
    "capacidad_tn": Decimal("25"),
    "cantidad": 1,
    "tarifa_min": Decimal("970"),
    "tarifa_max": Decimal("1000"),
    "total_min": Decimal("970"),
    "total_max": Decimal("1000"),
    "total_final_min": Decimal("970"),
    "total_final_max": Decimal("1000"),
    "fuente_tarifa": "Prueba sintetica",
}

CAMPOS_DETALLE = (
    "tipo_contenedor", "nombre_contenedor", "capacidad_tn", "cantidad",
    "tarifa_min", "tarifa_max", "total_min", "total_max", "fuente_tarifa",
)


def datos_detalle():
    return {campo: DATOS[campo] for campo in CAMPOS_DETALLE}


class DetalleContenedoresTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuario = get_user_model().objects.create_user(username="detalle_prueba")
        cls.cotizacion = Cotizacion.objects.create(usuario=usuario, **DATOS)

    def test_detalle_conserva_instantanea(self):
        DetalleCotizacionContenedor.objects.create(cotizacion=self.cotizacion, **datos_detalle())
        self.cotizacion.refresh_from_db()
        self.assertEqual(
            self.cotizacion.detalle_contenedores.values(*CAMPOS_DETALLE).get(),
            datos_detalle(),
        )

    def test_admite_dos_tipos_distintos(self):
        DetalleCotizacionContenedor.objects.create(cotizacion=self.cotizacion, **datos_detalle())
        otro = {**datos_detalle(), "tipo_contenedor": "20", "nombre_contenedor": "Contenedor 20 pies"}
        DetalleCotizacionContenedor.objects.create(cotizacion=self.cotizacion, **otro)
        self.assertEqual(
            list(self.cotizacion.detalle_contenedores.values_list("tipo_contenedor", flat=True)),
            ["20", "40"],
        )

    def test_rechaza_tipo_duplicado(self):
        DetalleCotizacionContenedor.objects.create(cotizacion=self.cotizacion, **datos_detalle())
        with self.assertRaises(IntegrityError), transaction.atomic():
            DetalleCotizacionContenedor.objects.create(cotizacion=self.cotizacion, **datos_detalle())

    def test_rechaza_cantidad_cero_y_rangos_invalidos(self):
        for cambios in (
            {"cantidad": 0},
            {"tarifa_min": Decimal("1001")},
            {"total_min": Decimal("1001")},
        ):
            with self.subTest(cambios=cambios):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    DetalleCotizacionContenedor.objects.create(
                        cotizacion=self.cotizacion, **{**datos_detalle(), **cambios}
                    )


class MigracionDetalleContenedoresTests(TransactionTestCase):
    anterior = ("cotizador", "0016_costos_opcionales")
    siguiente = ("cotizador", "0017_detalle_contenedores")

    def test_migracion_conserva_todos_los_campos_originales(self):
        executor = MigrationExecutor(connection)
        objetivos = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate([self.anterior])
            executor = MigrationExecutor(connection)
            apps = executor.loader.project_state([
                self.anterior, ("auth", "0012_alter_user_first_name_max_length"),
            ]).apps
            Usuario = apps.get_model("auth", "User")
            CotizacionAnterior = apps.get_model("cotizador", "Cotizacion")
            usuario = Usuario.objects.create(username="historial_migracion_detalle")
            cotizacion = CotizacionAnterior.objects.create(usuario_id=usuario.pk, **DATOS)
            antes = CotizacionAnterior.objects.values().get(pk=cotizacion.pk)

            MigrationExecutor(connection).migrate(objetivos)

            despues = Cotizacion.objects.values(*antes.keys()).get(pk=cotizacion.pk)
            self.assertEqual(antes, despues)
            self.assertEqual(
                DetalleCotizacionContenedor.objects.filter(cotizacion_id=cotizacion.pk)
                .values(*CAMPOS_DETALLE).get(),
                datos_detalle(),
            )
        finally:
            MigrationExecutor(connection).migrate(objetivos)
