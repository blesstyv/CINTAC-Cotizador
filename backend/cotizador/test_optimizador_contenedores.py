from decimal import Decimal
from random import Random
from unittest import TestCase

from .services.optimizar_contenedores import optimizar_combinacion_mixta


class OptimizadorContenedoresTests(TestCase):
    def test_combinacion_economica(self):
        r = optimizar_combinacion_mixta('47', '23', '25', '900', '900', '970', '970')
        self.assertEqual((r.cantidad_20, r.cantidad_40), (1, 1))
        self.assertEqual(r.capacidad_total_tn, Decimal('48'))
        self.assertEqual(r.total_min, Decimal('1870'))
        self.assertEqual(r.cantidad_total, 2)

    def test_rangos_y_centavos(self):
        r = optimizar_combinacion_mixta('47.5', '22.50', '25', '900.11', '1000.11', '970.22', '1100.22')
        self.assertEqual(r.capacidad_total_tn, Decimal('47.50'))
        self.assertEqual(r.total_min, Decimal('1870.33'))
        self.assertEqual(r.total_max, Decimal('2100.33'))
        self.assertEqual(r.costo_promedio, Decimal('1985.33'))

    def test_capacidad_exacta_y_fraccion(self):
        for peso, cantidad in [('48', 2), ('48.000001', 3)]:
            with self.subTest(peso=peso):
                r = optimizar_combinacion_mixta(peso, 23, 25, 900, 900, 970, 970)
                self.assertEqual(r.cantidad_total, cantidad)
                self.assertGreaterEqual(r.capacidad_total_tn, Decimal(peso))

    def test_desempate_determinista(self):
        r = optimizar_combinacion_mixta(30, 10, 10, 100, 100, 100, 100)
        self.assertEqual((r.cantidad_20, r.cantidad_40), (1, 2))

    def test_carga_menor_a_ambos(self):
        r = optimizar_combinacion_mixta(1, 23, 25, 900, 900, 970, 970)
        self.assertEqual((r.cantidad_20, r.cantidad_40), (1, 1))

    def test_invalidos(self):
        base = [47, 23, 25, 900, 900, 970, 970]
        casos = [(0, 0), (0, '-1'), (0, 'NaN'), (0, 'Infinity'),
                 (0, '1.0000001'), (0, '1.' + '0' * 60 + '1'), (0, '1e1000000'), (1, 0), (2, '25.001'),
                 (3, '900.001'), (3, 1000), (5, -1)]
        for indice, valor in casos:
            with self.subTest(indice=indice, valor=valor):
                argumentos = base.copy()
                argumentos[indice] = valor
                with self.assertRaises(ValueError):
                    optimizar_combinacion_mixta(*argumentos)

    def test_carga_extrema(self):
        r = optimizar_combinacion_mixta('1000000000000', 23, 25, 900, 900, 970, 970)
        self.assertGreaterEqual(r.capacidad_total_tn, Decimal('1000000000000'))
        self.assertGreater(r.cantidad_20, 0)
        self.assertGreater(r.cantidad_40, 0)

    def test_contra_busqueda_exhaustiva(self):
        azar = Random(260405)
        for _ in range(1000):
            peso, c20, c40 = azar.randint(1, 80), azar.randint(1, 20), azar.randint(1, 20)
            a20, a40 = azar.randint(1, 50), azar.randint(1, 50)
            b20, b40 = a20 + azar.randint(0, 30), a40 + azar.randint(0, 30)
            def clave(n20, n40):
                return (n20 * (a20 + b20) + n40 * (a40 + b40),
                        n20 * b20 + n40 * b40, n20 + n40, n20)
            esperado = min(
                ((x, y) for x in range(1, (peso + c20 - 1) // c20 + 1)
                 for y in range(1, (peso + c40 - 1) // c40 + 1)
                 if x * c20 + y * c40 >= peso), key=lambda par: clave(*par)
            )
            r = optimizar_combinacion_mixta(peso, c20, c40, a20, b20, a40, b40)
            self.assertEqual((r.cantidad_20, r.cantidad_40), esperado)
