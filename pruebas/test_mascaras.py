import unittest

import numpy as np
from PIL import Image

from entrenamiento.datos_imagen import comprobar_alineacion, extraer_anotacion


class Mascaras(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(542)
        self.rgb = rng.integers(70, 240, (32, 32, 3), dtype=np.uint8)
        self.region = np.zeros((32, 32), dtype=bool)
        self.region[12:22, 3:28] = True
        self.original = Image.fromarray(self.rgb)
        self.mascara = Image.fromarray(self.region.astype(np.uint8) * 255)

    def test_fondo_blanco_rgba_opaco(self):
        imagen = np.full((32, 32, 4), 255, dtype=np.uint8)
        imagen[self.region, :3] = self.rgb[self.region]
        resultado = np.asarray(extraer_anotacion(Image.fromarray(imagen)))
        np.testing.assert_array_equal(resultado, np.asarray(self.mascara))

    def test_alfa_opaco_con_borde_semicubierto(self):
        imagen = np.full((32, 32, 4), 255, dtype=np.uint8)
        imagen[self.region, :3] = self.rgb[self.region]
        imagen[13, 4, 3] = 222
        resultado = np.asarray(extraer_anotacion(Image.fromarray(imagen)))
        np.testing.assert_array_equal(resultado, np.asarray(self.mascara))

    def test_tinte_distinto_con_la_misma_textura(self):
        recorte = Image.fromarray((self.rgb.astype(float) * [0.7, 0.55, 0.8]).astype(np.uint8))
        self.assertGreater(comprobar_alineacion(self.original, recorte, self.mascara)["mae_rgb"], 10)

    def test_rechaza_tejido_desplazado(self):
        recorte = Image.fromarray(np.roll(self.rgb, shift=3, axis=1))
        with self.assertRaises(ValueError):
            comprobar_alineacion(self.original, recorte, self.mascara)
