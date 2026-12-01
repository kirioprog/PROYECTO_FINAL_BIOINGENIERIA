import math
import unittest

try:
    from entrenamiento.clinica import etiqueta_oms, particion, wilson
except ImportError:
    etiqueta_oms = particion = wilson = None


class Referencia(unittest.TestCase):
    def test_cortes_y_contexto(self):
        self.assertIsNotNone(etiqueta_oms, "Falta la definición reproducible de referencia")
        self.assertEqual(etiqueta_oms(13, "M", 43, None, 50), 0)
        self.assertEqual(etiqueta_oms(12, "F", 28, False, 0), 0)
        self.assertEqual(etiqueta_oms(12.39, "F", 28, False, 600), 1)
        for values in [(11, "F", 30, None, 0), (8, "F", 25, True, 0),
                       (13, "M", 66, None, 0), (13, "M", 30, None, None),
                       (math.nan, "M", 30, None, 0)]:
            self.assertIsNone(etiqueta_oms(*values))

    def test_bloqueo_por_persona(self):
        self.assertIsNotNone(particion)
        ids = [f"{site}-{i}" for site in ("India", "Italy") for i in range(20)]
        a = particion(ids + ids)
        self.assertEqual(a, particion(list(reversed(ids))))
        self.assertEqual(len([v for v in a.values() if v == "prueba"]), 8)

    def test_intervalos_wilson(self):
        self.assertIsNotNone(wilson)
        lo, hi = wilson(0, 10)
        self.assertAlmostEqual(lo, 0)
        self.assertGreater(hi, .27)
        self.assertLess(hi, .29)
